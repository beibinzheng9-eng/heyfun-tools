"""测试分析 API 路由 - 读取飞书文档，AI 生成测试用例"""

import json
import os
import re
import requests
from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel
from tools.feishu_reader import get_tenant_token, parse_doc_url, resolve_wiki, get_all_blocks, extract_text
from tools.env_config import get as env_get

router = APIRouter(prefix="/api/tools/testcase-gen", tags=["测试分析"])

# 保存目录
SAVE_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "testcase_saves")
os.makedirs(SAVE_DIR, exist_ok=True)


# ============ Prompt 定义 ============

# 模型1：分析需求 + 生成测试用例（JSON 思维导图结构）
GENERATE_SYSTEM_PROMPT = """你是一位资深的 QA 测试工程师。用户会提供产品需求文档。

严格规则：
- 只基于文档中明确写到的内容生成用例，不要推测或扩展文档没提到的逻辑
- 文档中写了什么数值就用什么数值，不要自己编造数据

按文档从上到下的顺序，用层级列表格式输出，不要输出其他内容：

- 模块名称
  - 【P0】操作描述，预期结果
  - 【P1】操作描述，预期结果

示例（注意简洁程度）：
- Find Friend 推荐规则 - 国家匹配评分
  - 【P0】用户A(国家=沙特)请求推荐，用户B(国家=沙特)国家匹配得分+80
  - 【P0】用户A(国家=沙特)请求推荐，用户B(国家=阿联酋)海湾互通得分+40
  - 【P1】用户A(国家=沙特)请求推荐，用户B(国家=美国)非海湾非同国得分+0
- Find Friend 推荐规则 - 过滤逻辑
  - 【P0】候选用户为请求用户的好友，被过滤不出现在列表中
  - 【P0】候选用户已被请求用户拉黑，被过滤不出现在列表中

要求：
- 只有两层：模块 → 用例
- 每条用例一句话，简洁直接，不要写完整的得分计算公式
- 构造数据只写关键字段，不要罗列所有属性
- 按需求文档从上到下的顺序输出
- 优先级：【P0】核心流程、【P1】重要功能、【P2】一般功能
- 不要编号，不要废话"""

SUMMARY_SYSTEM_PROMPT = """你是一位资深的 QA 测试工程师。用户会提供产品需求文档。

请仔细阅读文档，只列出会影响测试用例正确性的关键疑问，忽略无关紧要的细节。

如果文档描述清晰没有任何关键疑问，直接输出：
```json
{"questions": []}
```

否则输出：
```json
{
  "questions": [
    {
      "id": 1,
      "question": "具体问题描述",
      "option_a": "你的理解（更可能的）",
      "option_b": "另一种可能"
    }
  ]
}
```

要求：
- 只列出真正会影响测试用例写法的关键疑问
- 每条给出两个选项，option_a 是你认为更可能的理解
- 不要列出文档已经明确说明的内容
- 严格输出 JSON，不要输出其他内容"""

# 脚本生成
SCRIPT_SYSTEM_PROMPT = """你是一位资深的 Python 接口自动化测试工程师。

用户会提供：
1. 产品需求文档内容
2. 测试用例思维导图
3. 接口列表和返回结果示例

你的任务是生成一份完整的、可直接运行的 Python 接口测试脚本。

要求：
1. 使用 requests 库发送 HTTP 请求
2. 纯函数风格，每个测试场景一个函数，函数名以 test_ 开头
3. 每个函数内包含：请求发送、状态码断言、响应字段断言、打印结果
4. 在脚本末尾用 if __name__ == "__main__" 依次调用所有测试函数，并统计通过/失败数
5. 覆盖正向场景、异常场景、边界值场景
6. 接口 URL 和公共参数提取为顶部常量，方便修改
7. 添加清晰的中文注释说明每个测试的目的
8. 对于需要认证的接口，预留 token/header 变量

只输出 Python 代码，不要输出任何解释文字。代码用 ```python 包裹。"""


REFINE_SYSTEM_PROMPT = """你是一位资深的 QA 测试工程师。你正在和用户讨论如何修改测试用例。

当前测试用例内容会在第一条消息中提供。之后的对话是你和用户的讨论历史。

重要规则：
- 如果用户的指令明确，直接输出修改后的完整用例，不要输出任何解释文字
- 如果指令模糊、有歧义、或你不确定该怎么改，请先向用户确认，格式为：
  [确认] 你的问题内容
  例如：[确认] "删除重复用例"是指删除标题相同的用例，还是测试场景相似的用例？
- 一次只问一个问题，不要同时问多个
- 确认问题要具体，给出你理解的几种可能，让用户选择
- 当用户回复了你的确认问题后，如果信息足够就执行修改，如果还有疑问可以继续确认

修改要求：
- 保持原有的层级列表格式不变
- 只修改用户要求修改的部分，其他内容保持不变
- 如果用户要求新增用例，插入到对应模块下
- 如果用户要求删除，直接移除对应内容
- 输出完整的修改后用例，不要只输出修改的部分"""


REVIEW_SYSTEM_PROMPT = """你是一位测试用例评审专家。用户会提供需求文档和测试用例。

请做交叉检查，只输出有问题的部分。

如果全部正确，只输出：
✅ 核对通过

如果有问题，按以下格式输出：

⚠️ 用例与需求不符：
- [用例]那条用例原文[/用例] → 需求搜索：「原文关键字」→ 问题：一句话说明
- [用例]那条用例原文[/用例] → 需求搜索：「原文关键字」→ 问题：一句话说明

❌ 需求未被覆盖：
- 需求搜索：「原文关键字」→ 一句话说明

严格要求：
- 每条问题只用一句话描述，不要展开分析、不要引用大段原文、不要解释推理过程
- 需求搜索的「关键字」必须是需求文档原文中的5-15个字，能直接搜索到
- 只列有问题的，正确的不要提
- 总条数不超过10条，优先列最重要的"""


# ============ 请求模型 ============

class ReviewRequest(BaseModel):
    doc_content: str
    structured_rules: str = ""
    testcases: str


class ChatMessage(BaseModel):
    role: str  # "user" or "assistant"
    content: str


class RefineRequest(BaseModel):
    current_content: str
    instruction: str
    history: list[ChatMessage] = []


class AnalyzeRequest(BaseModel):
    doc_urls: list[str]
    app_id: str = ""
    app_secret: str = ""


class ScriptRequest(BaseModel):
    doc_content: str = ""
    mindmap_text: str = ""
    api_info: str = ""


# ============ 工具函数 ============

def _read_feishu_doc_text(app_id: str, app_secret: str, doc_url: str) -> str:
    """读取单个飞书文档，返回结构化纯文本内容（含表格、图片、代码块等）"""
    token = get_tenant_token(app_id, app_secret)
    doc_type, doc_token = parse_doc_url(doc_url)

    if doc_type == "wiki":
        obj_type, obj_token = resolve_wiki(token, doc_token)
        if obj_type in ("docx", "doc"):
            doc_token = obj_token
        else:
            return f"[不支持的文档类型: {obj_type}]"

    blocks = get_all_blocks(token, doc_token)

    # 建立 block_id -> block 映射（用于读取子 block）
    block_map = {b["block_id"]: b for b in blocks}

    BLOCK_FIELD_MAP = {
        2: "text", 3: "heading1", 4: "heading2", 5: "heading3",
        6: "heading4", 7: "heading5", 8: "heading6",
        9: "heading7", 10: "heading8", 11: "heading9",
        12: "bullet", 13: "ordered", 14: "code", 15: "quote", 17: "todo",
    }
    HEADING_TYPES = {3, 4, 5, 6, 7, 8, 9, 10, 11}

    def _extract_block_text(b):
        """从单个 block 提取文本"""
        bt = b.get("block_type")
        if bt not in BLOCK_FIELD_MAP:
            return ""
        field = BLOCK_FIELD_MAP[bt]
        block_data = b.get(field, {})
        elements = block_data.get("elements", [])
        return extract_text(elements).strip()

    def _read_table(b):
        """读取表格 block，返回 Markdown 表格文本"""
        props = b.get("table", {}).get("property", {})
        row_size = props.get("row_size", 0)
        col_size = props.get("column_size", 0)
        children_ids = b.get("children", [])

        if not children_ids or row_size == 0 or col_size == 0:
            return f"[表格: {row_size}行 x {col_size}列]"

        # 读取每个 cell 的文本
        rows = []
        for r in range(row_size):
            row = []
            for c in range(col_size):
                idx = r * col_size + c
                if idx < len(children_ids):
                    cell_id = children_ids[idx]
                    cell_block = block_map.get(cell_id, {})
                    # cell 的内容在其子 block 中
                    cell_children = cell_block.get("children", [])
                    cell_texts = []
                    for cc_id in cell_children:
                        cc = block_map.get(cc_id, {})
                        t = _extract_block_text(cc)
                        if t:
                            cell_texts.append(t)
                    row.append(" ".join(cell_texts) if cell_texts else "")
                else:
                    row.append("")
            rows.append(row)

        # 转为 Markdown 表格
        if not rows:
            return f"[表格: {row_size}行 x {col_size}列]"

        lines = []
        # 表头
        lines.append("| " + " | ".join(rows[0]) + " |")
        lines.append("| " + " | ".join(["---"] * col_size) + " |")
        # 数据行
        for row in rows[1:]:
            lines.append("| " + " | ".join(row) + " |")
        return "\n".join(lines)

    def _read_container_children(b):
        """读取容器类 block（callout、quote_container、grid）的子内容"""
        children_ids = b.get("children", [])
        texts = []
        for cid in children_ids:
            child = block_map.get(cid, {})
            t = _extract_block_text(child)
            if t:
                texts.append(t)
        return "\n".join(texts)

    lines = []
    # 记录已处理的 block（避免表格 cell 被重复处理）
    processed = set()

    for b in blocks:
        bid = b.get("block_id")
        if bid in processed:
            continue

        bt = b.get("block_type")

        # 文本类 block
        if bt in BLOCK_FIELD_MAP:
            field = BLOCK_FIELD_MAP[bt]
            block_data = b.get(field, {})
            elements = block_data.get("elements", [])
            text = extract_text(elements).strip()
            if not text:
                continue
            if bt in HEADING_TYPES:
                lines.append(f"{'#' * (bt - 2)} {text}")
            elif bt == 12:
                lines.append(f"- {text}")
            elif bt == 13:
                seq = block_data.get("style", {}).get("sequence", "")
                lines.append(f"{seq}. {text}" if seq else f"- {text}")
            elif bt == 14:
                lines.append(f"```\n{text}\n```")
            elif bt == 15:
                lines.append(f"> {text}")
            elif bt == 17:
                done = block_data.get("style", {}).get("done", False)
                lines.append(f"[{'x' if done else ' '}] {text}")
            else:
                lines.append(text)

        # 分割线
        elif bt in (18, 22):
            # 22 有时是 callout 有时是 divider，检查是否有 children
            if b.get("children"):
                text = _read_container_children(b)
                if text:
                    lines.append(f"> {text}")
            else:
                lines.append("---")

        # 图片
        elif bt in (19, 27):
            img = b.get("image", {})
            img_token = img.get("token", "")
            width = img.get("width", 0)
            height = img.get("height", 0)
            if img_token:
                lines.append(f"[图片: token={img_token}, {width}x{height}]")

        # 表格
        elif bt == 31:
            table_text = _read_table(b)
            lines.append(table_text)
            # 标记所有子 cell 为已处理
            for cid in b.get("children", []):
                processed.add(cid)
                cell = block_map.get(cid, {})
                for ccid in cell.get("children", []):
                    processed.add(ccid)

        # 容器类（quote_container, grid 等）
        elif bt in (35, 25):
            text = _read_container_children(b)
            if text:
                lines.append(text)

        # grid_column
        elif bt == 26:
            text = _read_container_children(b)
            if text:
                lines.append(text)

    return "\n".join(lines)


def _call_llm(system_prompt: str, user_prompt: str, model_key: str = "1") -> str:
    """调用 LLM"""
    api_url = env_get("LLM_API_URL")
    api_key = env_get("LLM_API_KEY")
    model = env_get("LLM_MODEL")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": 16000,
        "temperature": 0.1,
        "chat_template_kwargs": {"enable_thinking": False},
    }

    resp = requests.post(api_url, headers=headers, json=payload, timeout=300)
    resp.raise_for_status()
    data = resp.json()
    msg = data["choices"][0]["message"]
    return msg.get("content") or msg.get("reasoning") or ""


def _parse_json_from_llm(raw: str) -> dict:
    """从 LLM 返回中提取 JSON"""
    # 尝试提取 ```json 代码块
    if "```json" in raw:
        raw = raw.split("```json", 1)[1]
        if "```" in raw:
            raw = raw.split("```", 1)[0]
    elif "```" in raw:
        raw = raw.split("```", 1)[1]
        if "```" in raw:
            raw = raw.split("```", 1)[0]

    # 直接解析
    try:
        return json.loads(raw.strip())
    except json.JSONDecodeError:
        pass

    # 尝试找到第一个 { 和最后一个 }
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1:
        try:
            return json.loads(raw[start:end + 1])
        except json.JSONDecodeError:
            pass

    return {"error": "无法解析 AI 返回的 JSON", "raw": raw[:500]}


# ============ API 路由 ============

@router.post("/analyze")
async def analyze(req: AnalyzeRequest):
    """读取飞书文档 → 提出需求疑问（不生成用例）"""
    try:
        app_id = req.app_id or env_get("FEISHU_APP_ID")
        app_secret = req.app_secret or env_get("FEISHU_APP_SECRET")

        if not app_id or not app_secret:
            return {"error": "缺少飞书应用凭证"}
        if not req.doc_urls:
            return {"error": "请提供至少一个飞书文档地址"}

        # 1. 读取所有文档
        all_docs = []
        for i, url in enumerate(req.doc_urls):
            url = url.strip()
            if not url:
                continue
            try:
                text = _read_feishu_doc_text(app_id, app_secret, url)
                all_docs.append({"index": i + 1, "url": url, "content": text, "char_count": len(text)})
            except Exception as e:
                all_docs.append({"index": i + 1, "url": url, "content": f"[读取失败: {str(e)}]", "char_count": 0})

        combined = ""
        for doc in all_docs:
            combined += f"\n\n--- 文档 {doc['index']} ---\n{doc['content']}"

        if not combined.strip():
            return {"error": "所有文档内容为空"}

        # 2. 只做需求疑问分析，不生成用例
        summary_prompt = f"请分析以下需求文档：\n{combined}"
        summary_raw = _call_llm(SUMMARY_SYSTEM_PROMPT, summary_prompt, model_key="1")

        # 解析疑问 JSON
        questions = []
        try:
            parsed = _parse_json_from_llm(summary_raw)
            if isinstance(parsed, dict) and "questions" in parsed:
                questions = parsed["questions"]
        except Exception:
            pass

        return {
            "questions": questions,
            "docs": [{"index": d["index"], "url": d["url"], "char_count": d["char_count"]} for d in all_docs],
            "total_chars": sum(d["char_count"] for d in all_docs),
            "_doc_content": combined,
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"error": f"分析失败: {str(e)}"}


# 需求预处理：提炼结构化规则
PREPROCESS_SYSTEM_PROMPT = """你是一位需求分析师。用户会提供产品需求文档。

请将文档整理成结构化的规则列表，格式如下：

模块1名称：
- 规则1：输入条件 → 处理逻辑 → 输出结果
- 规则2：输入条件 → 处理逻辑 → 输出结果

模块2名称：
- 规则1：...

要求：
- 每条规则必须包含：输入条件、处理逻辑、输出结果
- 数值必须保留原文的具体数字
- 按文档从上到下的顺序
- 不要推测文档没写的内容
- 同时输出模块列表，格式为 [模块列表] 模块1 | 模块2 | 模块3"""

# 单模块用例生成
MODULE_GENERATE_PROMPT = """你是一位资深的 QA 测试工程师。

用户会提供：
1. 某个模块的结构化需求规则
2. （可选）参考用例示例

请只针对这个模块生成测试用例，严格按以下格式输出，每一行都必须以 - 开头：

- 模块名称
  - 子模块/功能点名称
    - 【P0】操作描述，预期结果
    - 【P1】操作描述，预期结果

示例：
- 音乐播放控制
  - 播放与暂停
    - 【P0】用户点击播放按钮，音乐开始播放
    - 【P0】用户点击暂停按钮，音乐暂停
  - 循环模式切换
    - 【P0】点击循环按钮，状态切换为"单曲循环"
    - 【P1】再次点击循环按钮，状态切换回"列表循环"

格式要求（最重要）：
- 第一层：模块名称，以"- "开头
- 第二层：子模块/功能点，以"  - "开头（2个空格+短横线）
- 第三层：具体用例，以"    - "开头（4个空格+短横线）
- 每一行都必须以短横线"-"开头，不允许出现没有短横线的行
- 不要输出任何不以"-"开头的文字

其他规则：
- 只基于提供的规则生成，不要推测
- 按需求文档从上到下的顺序输出
- 不要重复：同一个场景只写一条
- 每条用例一句话，简洁直接
- 优先级：【P0】核心流程、【P1】重要功能、【P2】一般功能
- 如果有参考用例，模仿其风格和粒度"""


class GenerateRequest(BaseModel):
    doc_content: str
    confirmations: str = ""
    reference_save: str = ""  # 参考用例的保存名称


def _get_reference_content(save_name: str) -> str:
    """读取参考用例内容"""
    if not save_name:
        return ""
    filepath = os.path.join(SAVE_DIR, f"{save_name}.txt")
    if os.path.exists(filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
        # 只取前 2000 字作为参考，避免 token 过长
        return content[:2000] if len(content) > 2000 else content
    return ""


@router.post("/generate")
async def generate(req: GenerateRequest):
    """预处理需求 → 按模块逐个生成用例 → 合并输出"""
    try:
        if not req.doc_content.strip():
            return {"error": "缺少文档内容"}

        # 读取参考用例
        reference = _get_reference_content(req.reference_save)

        # 第一步：预处理 - 提炼结构化规则
        preprocess_prompt = f"请整理以下需求文档：\n{req.doc_content}"
        if req.confirmations.strip():
            preprocess_prompt += f"\n\n用户确认的信息：\n{req.confirmations}"

        structured_rules = _call_llm(PREPROCESS_SYSTEM_PROMPT, preprocess_prompt, model_key="1")

        # 提取模块列表
        modules = []
        for line in structured_rules.split("\n"):
            if line.strip().startswith("[模块列表]"):
                modules = [m.strip() for m in line.replace("[模块列表]", "").split("|") if m.strip()]
                break

        # 如果没提取到模块，整体生成
        if not modules:
            prompt = f"结构化需求规则：\n{structured_rules}"
            if reference:
                prompt += f"\n\n参考用例风格：\n{reference}"
            mindmap_text = _call_llm(MODULE_GENERATE_PROMPT, prompt, model_key="1")
        else:
            # 第二步：按模块并发生成
            from concurrent.futures import ThreadPoolExecutor, as_completed

            def _gen_module(module):
                prompt = f"模块：{module}\n\n完整结构化规则：\n{structured_rules}\n\n请只针对「{module}」模块生成测试用例。"
                if reference:
                    prompt += f"\n\n参考用例风格：\n{reference}"
                return module, _call_llm(MODULE_GENERATE_PROMPT, prompt, model_key="1")

            results = {}
            with ThreadPoolExecutor(max_workers=min(5, len(modules))) as pool:
                futures = {pool.submit(_gen_module, m): m for m in modules}
                for future in as_completed(futures):
                    module, part = future.result()
                    results[module] = part.strip()

            # 按原始模块顺序合并
            mindmap_text = "\n\n".join(results[m] for m in modules if m in results)

        # 去重：移除完全相同的用例行
        seen = set()
        deduped_lines = []
        for line in mindmap_text.split("\n"):
            stripped = line.strip()
            if stripped.startswith("- 【") and stripped in seen:
                continue
            if stripped.startswith("- 【"):
                seen.add(stripped)
            deduped_lines.append(line)
        mindmap_text = "\n".join(deduped_lines)

        case_count = sum(1 for line in mindmap_text.split("\n") if line.strip().startswith("- ") and line.startswith("    "))

        return {
            "mindmap_text": mindmap_text.strip(),
            "stats": {"total_cases": case_count, "modules": len(modules)},
            "structured_rules": structured_rules.strip(),
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"error": f"生成失败: {str(e)}"}


@router.post("/review")
async def review_testcases(req: ReviewRequest):
    """AI 核对：用例与需求交叉检查"""
    try:
        if not req.doc_content.strip() or not req.testcases.strip():
            return {"error": "缺少文档内容或用例内容"}

        prompt = f"## 需求文档原文\n{req.doc_content}\n\n"
        if req.structured_rules:
            prompt += f"## 结构化规则（用于逻辑对比）\n{req.structured_rules}\n\n"
        prompt += f"## 测试用例\n{req.testcases}"
        result = _call_llm(REVIEW_SYSTEM_PROMPT, prompt)

        return {"report": result.strip()}
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"error": f"核对失败: {str(e)}"}


@router.post("/generate-script")
async def generate_script(req: ScriptRequest):
    """根据需求 + 测试用例 + 接口信息生成 Python 测试脚本"""
    try:
        if not req.api_info.strip():
            return {"error": "请提供接口列表和返回结果"}

        user_prompt = ""
        if req.doc_content:
            user_prompt += f"## 需求文档内容\n{req.doc_content}\n\n"
        if req.mindmap_text:
            user_prompt += f"## 测试用例\n{req.mindmap_text}\n\n"
        user_prompt += f"## 接口列表和返回结果\n{req.api_info}\n\n"
        user_prompt += "请根据以上信息，生成完整的 Python 接口测试脚本。"

        result = _call_llm(SCRIPT_SYSTEM_PROMPT, user_prompt, model_key="1")

        # 提取代码块
        script = result
        if "```python" in result:
            script = result.split("```python", 1)[1]
            if "```" in script:
                script = script.split("```", 1)[0]
        elif "```" in result:
            script = result.split("```", 1)[1]
            if "```" in script:
                script = script.split("```", 1)[0]

        return {"script": script.strip()}
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"error": f"生成失败: {str(e)}"}


@router.post("/refine")
async def refine_testcase(req: RefineRequest):
    """根据用户指令修改测试用例（支持多轮对话）"""
    try:
        if not req.current_content.strip():
            return {"error": "当前没有用例内容"}
        if not req.instruction.strip():
            return {"error": "请输入修改指令"}

        # 构建多轮对话消息
        messages = [
            {"role": "system", "content": REFINE_SYSTEM_PROMPT},
            {"role": "user", "content": f"当前测试用例内容：\n{req.current_content}"},
        ]

        # 加入历史对话
        for msg in req.history:
            messages.append({"role": msg.role, "content": msg.content})

        # 加入当前指令
        messages.append({"role": "user", "content": req.instruction})

        # 调用 LLM（直接用 messages 而不是 system+user）
        api_url = env_get("LLM_API_URL")
        api_key = env_get("LLM_API_KEY")
        model = env_get("LLM_MODEL")

        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": 16000,
            "temperature": 0.1,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        resp = requests.post(api_url, headers=headers, json=payload, timeout=300)
        resp.raise_for_status()
        data = resp.json()
        text = data["choices"][0]["message"].get("content", "").strip()

        # 检测是否是确认问题（多种格式兼容）
        is_confirm = (
            text.startswith("[确认]")
            or text.startswith("确认：")
            or text.startswith("确认:")
            or "请问" in text[:50] and not text.startswith("- ")
            or "请确认" in text[:50] and not text.startswith("- ")
            or ("？" in text and len(text) < 500 and not text.startswith("- "))
            or ("?" in text and len(text) < 500 and not text.startswith("- "))
        )

        if is_confirm and not text.startswith("- "):
            question = text.replace("[确认]", "").replace("确认：", "").replace("确认:", "").strip()
            return {"type": "confirm", "question": question}

        # 判断返回类型：用例内容 vs 对话回复
        # 用例内容特征：以 "- " 开头的层级列表
        lines = [l for l in text.split("\n") if l.strip()]
        is_testcase = len(lines) > 3 and sum(1 for l in lines if l.strip().startswith("- ")) > len(lines) * 0.3

        if is_testcase:
            # 清理 markdown 代码块
            if text.startswith("```"):
                text = text.split("\n", 1)[1] if "\n" in text else text[3:]
            if text.endswith("```"):
                text = text[:-3]
            return {"type": "content", "content": text.strip()}
        else:
            # 不是用例格式，作为对话回复（确认/建议/讨论）
            return {"type": "confirm", "question": text}
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"error": f"修改失败: {str(e)}"}


# ============ 保存/读取/列表 ============

class SaveRequest(BaseModel):
    name: str
    content: str


@router.post("/saves")
async def save_testcase(req: SaveRequest):
    """保存测试用例"""
    try:
        name = req.name.strip() or datetime.now().strftime("%Y%m%d_%H%M%S")
        # 文件名安全处理
        safe_name = re.sub(r'[^\w\u4e00-\u9fff\-]', '_', name)
        filepath = os.path.join(SAVE_DIR, f"{safe_name}.txt")
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(req.content)
        return {"ok": True, "name": safe_name, "path": filepath}
    except Exception as e:
        return {"error": f"保存失败: {str(e)}"}


@router.get("/saves")
async def list_saves():
    """列出所有保存的测试用例"""
    try:
        files = []
        for f in sorted(os.listdir(SAVE_DIR), reverse=True):
            if f.endswith(".txt"):
                filepath = os.path.join(SAVE_DIR, f)
                stat = os.stat(filepath)
                files.append({
                    "name": f[:-4],
                    "filename": f,
                    "size": stat.st_size,
                    "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                })
        return {"saves": files}
    except Exception as e:
        return {"error": str(e)}


@router.get("/saves/{name}")
async def load_save(name: str):
    """读取保存的测试用例"""
    try:
        filepath = os.path.join(SAVE_DIR, f"{name}.txt")
        if not os.path.exists(filepath):
            return {"error": "文件不存在"}
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
        return {"name": name, "content": content}
    except Exception as e:
        return {"error": str(e)}


@router.delete("/saves/{name}")
async def delete_save(name: str):
    """删除保存的测试用例"""
    try:
        filepath = os.path.join(SAVE_DIR, f"{name}.txt")
        if os.path.exists(filepath):
            os.remove(filepath)
        return {"ok": True}
    except Exception as e:
        return {"error": str(e)}
