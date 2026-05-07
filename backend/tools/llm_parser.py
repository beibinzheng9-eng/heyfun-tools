"""AI 智能解析文档内容，提取资源文件信息"""

import json
import re
import requests
from tools.env_config import get as env_get

SYSTEM_PROMPT = """你是一个数据提取助手。用户会给你一段从飞书云文档中提取的扁平文本列表。

文档中包含多个不同的表格。你需要：
1. 在所有表格中搜索，找到表头中包含用户指定字段名的表格
2. 从这些表格中提取对应字段的所有非空值
3. 一个字段可能出现在多个表格中，都要提取

关键规则：
- 飞书云文档的表格数据是逐个单元格输出的，空单元格可能被跳过
- 表格的表头通常是连续的一组文本，后面紧跟数据行
- 提取所有非空值，不限于文件名（可以是中文、数字、文件名等任何内容）
- 每个值要标注来自哪个模块/表格（用表格前面最近的标题作为模块名）
- 不要遗漏，也不要多提取不属于指定字段的值

请严格按以下 JSON 格式返回，不要输出任何其他内容：
{"resources": [{"filename": "值", "field": "字段名", "module": "模块名"}, ...]}"""


def _call_llm(messages: list, max_tokens: int = 10000) -> str:
    """调用 Qwen 模型"""
    api_url = env_get("LLM_API_URL")
    api_key = env_get("LLM_API_KEY")
    model = env_get("LLM_MODEL")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.05,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    resp = requests.post(api_url, headers=headers, json=payload, timeout=180)
    data = resp.json()
    msg = data["choices"][0]["message"]
    return msg.get("content") or msg.get("reasoning") or ""


def _parse_json(raw: str) -> dict:
    """从 AI 返回的文本中提取 JSON"""
    # 直接解析
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass
    # 从 markdown 代码块提取
    m = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', raw, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            pass
    # 找第一个 { 到最后一个 }
    start = raw.find("{")
    end = raw.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(raw[start:end + 1])
        except json.JSONDecodeError:
            pass
    return {"error": "AI 返回内容无法解析", "raw": raw[:500]}


def ai_extract_resources(texts: list[str], target_fields: list[str] = None) -> dict:
    """
    用 AI 解析文档文本，提取资源文件信息。
    如果文本太长，分批发送给 AI。
    """
    if target_fields is None:
        target_fields = ["prop_icon", "prop_effect"]

    fields_str = "、".join(target_fields)

    # 构建文本内容
    text_lines = [f"[{i}] {t}" for i, t in enumerate(texts)]
    full_text = "\n".join(text_lines)

    # 如果文本太长，分批处理
    MAX_CHARS = 40000
    if len(full_text) <= MAX_CHARS:
        batches = [full_text]
    else:
        # 按行分批
        batches = []
        current = []
        current_len = 0
        for line in text_lines:
            if current_len + len(line) > MAX_CHARS and current:
                batches.append("\n".join(current))
                current = []
                current_len = 0
            current.append(line)
            current_len += len(line) + 1
        if current:
            batches.append("\n".join(current))

    all_resources = []

    for batch_idx, batch_text in enumerate(batches):
        user_msg = f"""请从以下文档文本中提取 {fields_str} 字段对应的所有非空值。

重要：
- 在所有表格中搜索包含这些字段名的表头
- 字段名可能以中文括号包裹，如"图片地址(prop_icon)"，只要包含关键词就算匹配
- 提取该字段列下的所有非空值
- 值可以是文件名（如 xxx.png）、数字、中文等任何内容
- 空值不要提取
- 不要提取不属于指定字段的值

文档内容（第 {batch_idx + 1} 批，共 {len(batches)} 批）：

{batch_text}"""

        raw = _call_llm([
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ])

        result = _parse_json(raw)
        if "error" in result:
            print(f"AI 解析第 {batch_idx + 1} 批失败: {result.get('error')}")
            print(f"原始返回: {result.get('raw', '')[:300]}")
            continue

        resources = result.get("resources", [])
        all_resources.extend(resources)

    if not all_resources:
        return {"error": "AI 未能提取到任何数据"}

    # 去重并分类
    seen = set()
    unique = []
    for r in all_resources:
        fn = r.get("filename", "").strip()
        field = r.get("field", "").strip()
        module = r.get("module", "").strip()
        if not fn:
            continue
        key = f"{fn}_{field}"
        if key not in seen:
            seen.add(key)
            unique.append({"filename": fn, "field": field, "module": module})

    fields_data = {}
    detail_map = {}
    for r in unique:
        fields_data.setdefault(r["field"], []).append(r["filename"])
        detail_map.setdefault(r["field"], []).append({"value": r["filename"], "module": r["module"]})

    modules = list(set(r["module"] for r in unique if r["module"]))

    return {
        "prop_icon": fields_data.get("prop_icon", []),
        "prop_effect": fields_data.get("prop_effect", []),
        "fields_data": fields_data,
        "detail_map": detail_map,
        "modules_found": modules,
        "total": len(unique),
    }
