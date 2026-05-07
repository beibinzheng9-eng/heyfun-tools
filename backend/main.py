"""工具平台后端"""

import uuid
from collections import OrderedDict
from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from tools.oss_checker import check_resources, check_resources_from_list, check_resources_from_fields
from tools.feishu_reader import read_feishu_doc
from tools.feishu_sheet_viewer import read_feishu_sheet
from tools.localization_compare import compare_localization
from tools.translation_api_compare import compare_translation_api_with_feishu
from tools.feishu_notify import notify_l10n_compare, notify_oss_check, notify_testcase_gen
from tools.testcase_generator.router import router as testcase_router
import aiohttp

RESOURCE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".zip", ".lottie", ".pag")

# 结果缓存（最多保留 50 条，通过链接可回看）
_result_store: OrderedDict[str, dict] = OrderedDict()
MAX_RESULTS = 50


def save_result(result: dict, result_type: str = "") -> str:
    """保存结果并返回 record_id，result_type 标记来源（android/ios/oss/testcase）"""
    record_id = uuid.uuid4().hex[:12]
    _result_store[record_id] = {**result, "_type": result_type}
    while len(_result_store) > MAX_RESULTS:
        _result_store.popitem(last=False)
    return record_id

def is_resource_file_name(text: str) -> bool:
    return any(text.strip().lower().endswith(ext) for ext in RESOURCE_EXTENSIONS)

app = FastAPI(title="工具平台", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册用例生成模块路由
app.include_router(testcase_router)


@app.get("/api/tools")
async def list_tools():
    """获取所有可用工具列表"""
    return [
        {
            "id": "oss-checker",
            "name": "OSS 资源检查",
            "description": "检查飞书文档或 Excel 中的资源是否已上传到 OSS",
            "icon": "CloudUploadOutlined",
            "accept": ".xlsx,.xls",
        },
        {
            "id": "l10n-compare",
            "name": "多语言校对",
            "description": "校对飞书云文档与客户端翻译的一致性（支持 Android / iOS）",
            "icon": "DiffOutlined",
        },
        {
            "id": "testcase-gen",
            "name": "AI 用例生成",
            "description": "基于需求文档自动生成高质量测试用例，支持多维度覆盖和导出",
            "icon": "ExperimentOutlined",
        },
        {
            "id": "mermaid-chart",
            "name": "流程图生成",
            "description": "粘贴 Mermaid 代码即时生成流程图、时序图、类图等，支持导出 SVG / PNG",
            "icon": "ApartmentOutlined",
        },
        {
            "id": "req-analysis",
            "name": "需求梳理",
            "description": "输入飞书文档地址，AI 帮你快速梳理需求主流程和核心逻辑",
            "icon": "ReadOutlined",
        },
    ]


@app.post("/api/tools/oss-checker")
async def oss_checker(file: UploadFile = File(...)):
    """检查 OSS 资源"""
    try:
        content = await file.read()
        result = await check_resources(content, file.filename)
        record_id = save_result(result, "oss")
        notify_oss_check(result, f"Excel（{file.filename}）", record_id)
        return result
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"error": f"处理失败: {str(e)}"}


@app.get("/api/debug/check-url")
async def debug_check_url(url: str = "https://basic-album.heyfun.club/gl_ba/avatar_frame_charm_1_10.png"):
    """调试接口：测试单个 URL 是否可访问"""
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=10), allow_redirects=True, ssl=False) as resp:
                return {"url": url, "status": resp.status, "headers": dict(resp.headers), "ok": resp.status < 400}
    except Exception as e:
        return {"url": url, "error": str(e)}


class FeishuRequest(BaseModel):
    app_id: str
    app_secret: str
    doc_url: str
    use_ai: bool = False
    fields: list[str] = ["prop_icon", "prop_effect"]
    row_prefix: str = "v1_"


@app.post("/api/tools/oss-checker/feishu")
async def oss_checker_feishu(req: FeishuRequest):
    """从飞书文档读取并检查 OSS 资源"""
    try:
        # 根据 AI 开关选择解析模式
        doc_result = await read_feishu_doc(req.app_id, req.app_secret, req.doc_url, req.use_ai, req.fields, req.row_prefix)
        if "error" in doc_result:
            return doc_result

        # 调试：打印 AI 返回的字段
        print(f"[DEBUG] 请求字段: {req.fields}")
        print(f"[DEBUG] AI 返回字段: {list(doc_result.get('fields_data', {}).keys())}")
        print(f"[DEBUG] AI 返回总数: {doc_result.get('total', 0)}")
        for k, v in doc_result.get("fields_data", {}).items():
            print(f"[DEBUG]   {k}: {len(v)} 条")

        detail_map = doc_result.get("detail_map", {})
        modules = doc_result.get("modules_found", [])

        # 分离：资源文件需要检查 OSS，非资源文件直接展示
        check_items = []  # (field, filename) 需要检查 OSS 的
        display_items = []  # 不需要检查的，直接展示

        for field_name, files in doc_result.get("fields_data", {}).items():
            for f in files:
                if is_resource_file_name(f):
                    check_items.append((field_name, f))
                else:
                    display_items.append({
                        "field": field_name, "filename": f, "url": "-",
                        "uploaded": None, "status_code": 0,
                    })

        # 构建映射
        module_map = {}
        field_map = {}
        for field_name, details in detail_map.items():
            for d in details:
                module_map[d["value"]] = d["module"]
                field_map[d["value"]] = field_name

        # 检查资源文件
        if check_items:
            result = await check_resources_from_fields(check_items)
            for r in result.get("results", []):
                r["module"] = module_map.get(r["filename"], "")
                r["field"] = field_map.get(r["filename"], r["field"])
        else:
            result = {"results": [], "summary": {}, "total_checked": 0}

        # 合并展示项
        for d in display_items:
            d["module"] = module_map.get(d["filename"], "")
        result["results"] = result.get("results", []) + display_items
        result["total_checked"] = len(result["results"])
        # 按文件名自然排序（数字部分按数值排）
        import re as _re
        def _natural_key(r):
            parts = _re.split(r'(\d+)', r.get("filename", ""))
            return [int(p) if p.isdigit() else p.lower() for p in parts]

        # 先按字段分组，再按文件名前缀分组，最后自然排序
        def _sort_key(r):
            fn = r.get("filename", "")
            field = r.get("field", "")
            # 提取前缀：去掉最后的数字和扩展名部分，如 avatar_frame_charm
            prefix = _re.sub(r'_?\d+[-_]\d+\..*$', '', fn)
            prefix = _re.sub(r'_?\d+\..*$', '', prefix)
            return (field, prefix, _natural_key(r))

        result["results"] = sorted(result.get("results", []), key=_sort_key)
        result["modules"] = modules
        record_id = save_result(result, "oss")
        notify_oss_check(result, "飞书文档", record_id)
        return result
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"error": f"处理失败: {str(e)}"}


@app.post("/api/debug/feishu-raw")
async def debug_feishu_raw(req: FeishuRequest):
    """调试接口：查看飞书文档原始解析结果"""
    try:
        from tools.feishu_reader import get_tenant_token, parse_doc_url, resolve_wiki, get_all_blocks, extract_text
        token = get_tenant_token(req.app_id, req.app_secret)
        doc_type, doc_token = parse_doc_url(req.doc_url)
        if doc_type == "wiki":
            obj_type, obj_token = resolve_wiki(token, doc_token)
            doc_token = obj_token

        blocks = get_all_blocks(token, doc_token)

        # 提取所有文本
        all_texts = []
        for b in blocks:
            if b.get("block_type") == 2:
                elements = b.get("text", {}).get("elements", [])
                text = extract_text(elements).strip()
                if text:
                    all_texts.append(text)

        # 找 prop_icon 和 prop_effect 的位置
        header_info = {}
        for i, t in enumerate(all_texts):
            t_lower = t.lower().replace(" ", "")
            if "prop_icon" in t_lower:
                header_info["prop_icon"] = {"index": i, "text": t}
            if "prop_effect" in t_lower:
                header_info["prop_effect"] = {"index": i, "text": t}

        # block 类型分布
        type_count = {}
        for b in blocks:
            bt = b.get("block_type")
            type_count[bt] = type_count.get(bt, 0) + 1

        return {
            "total_blocks": len(blocks),
            "total_texts": len(all_texts),
            "type_distribution": type_count,
            "header_info": header_info,
            "texts_sample": all_texts[:100],
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"error": str(e)}


@app.get("/api/config/feishu")
async def get_feishu_config():
    """返回默认飞书配置（从 .env 读取）"""
    from tools.env_config import get as env_get
    return {
        "app_id": env_get("FEISHU_APP_ID"),
        "app_secret": env_get("FEISHU_APP_SECRET"),
        "doc_url": env_get("FEISHU_DOC_URL"),
    }


@app.get("/api/records/{record_id}")
async def get_record(record_id: str):
    """获取历史结果记录"""
    if record_id in _result_store:
        return _result_store[record_id]
    return {"error": "记录不存在或已过期"}


# ============ Mermaid 笔记保存 ============

import os as _os
from datetime import datetime as _dt

MERMAID_NOTES_DIR = _os.path.join(_os.path.dirname(__file__), "mermaid_notes")
_os.makedirs(MERMAID_NOTES_DIR, exist_ok=True)


class MermaidNoteRequest(BaseModel):
    name: str
    code: str = ""
    notes: str = ""


@app.post("/api/mermaid/notes")
async def save_mermaid_note(req: MermaidNoteRequest):
    """保存 Mermaid 笔记"""
    import re as _re, json as _json
    name = req.name.strip() or _dt.now().strftime("%Y%m%d_%H%M%S")
    safe_name = _re.sub(r'[^\w\u4e00-\u9fff\-]', '_', name)
    filepath = _os.path.join(MERMAID_NOTES_DIR, f"{safe_name}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        _json.dump({"name": safe_name, "code": req.code, "notes": req.notes}, f, ensure_ascii=False)
    return {"ok": True, "name": safe_name}


@app.get("/api/mermaid/notes")
async def list_mermaid_notes():
    """列出所有 Mermaid 笔记"""
    import json as _json
    files = []
    for f in sorted(_os.listdir(MERMAID_NOTES_DIR), reverse=True):
        if f.endswith(".json"):
            filepath = _os.path.join(MERMAID_NOTES_DIR, f)
            stat = _os.stat(filepath)
            files.append({
                "name": f[:-5],
                "size": stat.st_size,
                "modified": _dt.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            })
    return {"notes": files}


@app.get("/api/mermaid/notes/{name}")
async def load_mermaid_note(name: str):
    """读取 Mermaid 笔记"""
    import json as _json
    filepath = _os.path.join(MERMAID_NOTES_DIR, f"{name}.json")
    if not _os.path.exists(filepath):
        return {"error": "不存在"}
    with open(filepath, "r", encoding="utf-8") as f:
        return _json.load(f)


@app.delete("/api/mermaid/notes/{name}")
async def delete_mermaid_note(name: str):
    """删除 Mermaid 笔记"""
    filepath = _os.path.join(MERMAID_NOTES_DIR, f"{name}.json")
    if _os.path.exists(filepath):
        _os.remove(filepath)
    return {"ok": True}


class ReqAnalysisRequest(BaseModel):
    doc_urls: list[str]
    app_id: str = ""
    app_secret: str = ""


REQ_ANALYSIS_PROMPT = """你是一位产品经理助手。用户会提供产品需求文档。

请帮用户快速理解这份需求，按以下结构输出：

## 一句话概述
用一句话说清楚这个需求要做什么。

## 主流程
用编号列出核心业务流程，每步一句话：
1. 用户做什么 → 系统做什么 → 结果是什么
2. ...

## 核心规则
列出所有关键的业务规则和计算逻辑，保留原文数值：
- 规则1：具体描述
- 规则2：具体描述

## 关键名词
列出文档中的专业术语或关键概念，简要解释：
- 名词1：解释
- 名词2：解释

## 注意事项
列出容易忽略的细节、边界条件、特殊情况：
- 注意1
- 注意2

要求：
- 只基于文档内容，不要推测
- 数值保留原文
- 简洁直接，帮助快速理解"""


@app.post("/api/tools/req-analysis")
async def req_analysis(req: ReqAnalysisRequest):
    """需求梳理：读取飞书文档，AI 输出结构化需求理解"""
    try:
        from tools.env_config import get as env_get
        from tools.testcase_generator.router import _read_feishu_doc_text, _call_llm

        app_id = req.app_id or env_get("FEISHU_APP_ID")
        app_secret = req.app_secret or env_get("FEISHU_APP_SECRET")

        if not app_id or not app_secret:
            return {"error": "缺少飞书应用凭证"}
        if not req.doc_urls:
            return {"error": "请提供至少一个飞书文档地址"}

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

        result = _call_llm(REQ_ANALYSIS_PROMPT, f"请梳理以下需求文档：\n{combined}")

        return {
            "analysis": result.strip(),
            "docs": [{"index": d["index"], "url": d["url"], "char_count": d["char_count"]} for d in all_docs],
            "total_chars": sum(d["char_count"] for d in all_docs),
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"error": f"梳理失败: {str(e)}"}


class L10nCompareRequest(BaseModel):
    app_id: str
    app_secret: str
    doc_url: str


@app.post("/api/tools/l10n-compare")
async def l10n_compare(req: L10nCompareRequest):
    """多语言对比：飞书表格 vs 本地 Language.xlsx"""
    try:
        import os
        base = os.path.dirname(__file__)
        local_excel = os.path.abspath(os.path.join(base, "..", "Language.xlsx"))

        result = compare_localization(
            req.app_id, req.app_secret, req.doc_url,
            local_excel,
        )
        record_id = save_result(result, "ios")
        notify_l10n_compare(result, "ios", record_id)
        return result
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"error": f"对比失败: {str(e)}"}


# ============ Mock 数据接口 ============

@app.get("/api/mock/rank-list")
async def mock_rank_list():
    """Mock 排行榜数据"""
    return {
        "info": {
            "data": {
                "list": [
                    {"goldAmount": 14597, "ranking": 1, "userInfo": {"avatar": "https://basic-album.test.ggamelink.com/gl_ba/default_head2.png", "avatarFrame": {"propEffect": "https://basic-album.test.ggamelink.com/gl_ba/avatar_frame_charm_1_10.png", "propEffectType": 0, "propIcon": "https://basic-album.test.ggamelink.com/gl_ba/avatar_frame_charm_1_10.png", "propId": "v1_avatar_frame_cA3mK7pQ"}, "contribution": {"badgeType": 2, "level": 100, "levelBackground": "https://basic-album.test.ggamelink.com/gl_ba/wealth_background_81-100.png", "levelBadge": "https://basic-album.test.ggamelink.com/gl_ba/wealth_badge_81-100.png"}, "nation": "CN", "nationIcon": "https://basic-album.test.ggamelink.com/gl_ba/Other.png", "nickName": "MMMMMMMMMMMMMMMMMMMM", "uuid": "bhhhechjbigbigbe"}},
                    {"goldAmount": 13852, "ranking": 2, "userInfo": {"avatar": "https://basic-album.test.ggamelink.com/gl_ba/default_head7.png", "avatarFrame": {"propEffect": None, "propEffectType": None, "propIcon": None, "propId": None}, "contribution": {"badgeType": 2, "level": 95, "levelBackground": "https://basic-album.test.ggamelink.com/gl_ba/wealth_background_81-100.png", "levelBadge": "https://basic-album.test.ggamelink.com/gl_ba/wealth_badge_81-100.png"}, "nation": "CN", "nationIcon": "https://basic-album.test.ggamelink.com/gl_ba/Other.png", "nickName": "userRank02", "uuid": "uuid_rank_002"}},
                    {"goldAmount": 13206, "ranking": 3, "userInfo": {"avatar": "https://basic-album.test.ggamelink.com/gl_ba/default_head2.png", "avatarFrame": {"propEffect": "https://basic-album.test.ggamelink.com/gl_ba/avatar_frame_charm_1_10.png", "propEffectType": 0, "propIcon": "https://basic-album.test.ggamelink.com/gl_ba/avatar_frame_charm_1_10.png", "propId": "v1_avatar_frame_cA3mK7pQ"}, "contribution": {"badgeType": 2, "level": 90, "levelBackground": "https://basic-album.test.ggamelink.com/gl_ba/wealth_background_81-100.png", "levelBadge": "https://basic-album.test.ggamelink.com/gl_ba/wealth_badge_81-100.png"}, "nation": "CN", "nationIcon": "https://basic-album.test.ggamelink.com/gl_ba/Other.png", "nickName": "MMMMMMMMMMMMMMMMMMMM", "uuid": "bhhhechjbigbigbe"}},
                    {"goldAmount": 12689, "ranking": 4, "userInfo": {"avatar": "https://basic-album.test.ggamelink.com/gl_ba/default_head7.png", "avatarFrame": {"propEffect": None, "propEffectType": None, "propIcon": None, "propId": None}, "contribution": {"badgeType": 2, "level": 88, "levelBackground": "https://basic-album.test.ggamelink.com/gl_ba/wealth_background_81-100.png", "levelBadge": "https://basic-album.test.ggamelink.com/gl_ba/wealth_badge_81-100.png"}, "nation": "CN", "nationIcon": "https://basic-album.test.ggamelink.com/gl_ba/Other.png", "nickName": "abcdef123", "uuid": "uuid_rank_004"}},
                    {"goldAmount": 12154, "ranking": 5, "userInfo": {"avatar": "https://basic-album.test.ggamelink.com/gl_ba/default_head2.png", "avatarFrame": {"propEffect": "https://basic-album.test.ggamelink.com/gl_ba/avatar_frame_charm_1_10.png", "propEffectType": 0, "propIcon": "https://basic-album.test.ggamelink.com/gl_ba/avatar_frame_charm_1_10.png", "propId": "v1_avatar_frame_cA3mK7pQ"}, "contribution": {"badgeType": 2, "level": 85, "levelBackground": "https://basic-album.test.ggamelink.com/gl_ba/wealth_background_81-100.png", "levelBadge": "https://basic-album.test.ggamelink.com/gl_ba/wealth_badge_81-100.png"}, "nation": "CN", "nationIcon": "https://basic-album.test.ggamelink.com/gl_ba/Other.png", "nickName": "gamePlayer05", "uuid": "uuid_rank_005"}},
                    {"goldAmount": 11562, "ranking": 6, "userInfo": {"avatar": "https://basic-album.test.ggamelink.com/gl_ba/default_head7.png", "avatarFrame": {"propEffect": None, "propEffectType": None, "propIcon": None, "propId": None}, "contribution": {"badgeType": 2, "level": 80, "levelBackground": "https://basic-album.test.ggamelink.com/gl_ba/wealth_background_81-100.png", "levelBadge": "https://basic-album.test.ggamelink.com/gl_ba/wealth_badge_81-100.png"}, "nation": "CN", "nationIcon": "https://basic-album.test.ggamelink.com/gl_ba/Other.png", "nickName": "nYnrBw06", "uuid": "uuid_rank_006"}},
                    {"goldAmount": 10987, "ranking": 7, "userInfo": {"avatar": "https://basic-album.test.ggamelink.com/gl_ba/default_head2.png", "avatarFrame": {"propEffect": "https://basic-album.test.ggamelink.com/gl_ba/avatar_frame_charm_1_10.png", "propEffectType": 0, "propIcon": "https://basic-album.test.ggamelink.com/gl_ba/avatar_frame_charm_1_10.png", "propId": "v1_avatar_frame_cA3mK7pQ"}, "contribution": {"badgeType": 2, "level": 75, "levelBackground": "https://basic-album.test.ggamelink.com/gl_ba/wealth_background_51-80.png", "levelBadge": "https://basic-album.test.ggamelink.com/gl_ba/wealth_badge_51-80.png"}, "nation": "CN", "nationIcon": "https://basic-album.test.ggamelink.com/gl_ba/Other.png", "nickName": "topRank07", "uuid": "uuid_rank_007"}},
                    {"goldAmount": 10453, "ranking": 8, "userInfo": {"avatar": "https://basic-album.test.ggamelink.com/gl_ba/default_head7.png", "avatarFrame": {"propEffect": None, "propEffectType": None, "propIcon": None, "propId": None}, "contribution": {"badgeType": 2, "level": 70, "levelBackground": "https://basic-album.test.ggamelink.com/gl_ba/wealth_background_51-80.png", "levelBadge": "https://basic-album.test.ggamelink.com/gl_ba/wealth_badge_51-80.png"}, "nation": "CN", "nationIcon": "https://basic-album.test.ggamelink.com/gl_ba/Other.png", "nickName": "player008", "uuid": "uuid_rank_008"}},
                    {"goldAmount": 9876, "ranking": 9, "userInfo": {"avatar": "https://basic-album.test.ggamelink.com/gl_ba/default_head2.png", "avatarFrame": {"propEffect": "https://basic-album.test.ggamelink.com/gl_ba/avatar_frame_charm_1_10.png", "propEffectType": 0, "propIcon": "https://basic-album.test.ggamelink.com/gl_ba/avatar_frame_charm_1_10.png", "propId": "v1_avatar_frame_cA3mK7pQ"}, "contribution": {"badgeType": 2, "level": 65, "levelBackground": "https://basic-album.test.ggamelink.com/gl_ba/wealth_background_51-80.png", "levelBadge": "https://basic-album.test.ggamelink.com/gl_ba/wealth_badge_51-80.png"}, "nation": "CN", "nationIcon": "https://basic-album.test.ggamelink.com/gl_ba/Other.png", "nickName": "nickName09", "uuid": "uuid_rank_009"}},
                    {"goldAmount": 9321, "ranking": 10, "userInfo": {"avatar": "https://basic-album.test.ggamelink.com/gl_ba/default_head7.png", "avatarFrame": {"propEffect": None, "propEffectType": None, "propIcon": None, "propId": None}, "contribution": {"badgeType": 2, "level": 60, "levelBackground": "https://basic-album.test.ggamelink.com/gl_ba/wealth_background_51-80.png", "levelBadge": "https://basic-album.test.ggamelink.com/gl_ba/wealth_badge_51-80.png"}, "nation": "CN", "nationIcon": "https://basic-album.test.ggamelink.com/gl_ba/Other.png", "nickName": "gameKing10", "uuid": "uuid_rank_010"}},
                ],
                "rankEndMs": 1777496400000,
            },
            "extra": None,
        },
        "response_status": "success",
        "msg": "",
    }


class TranslationApiCompareRequest(BaseModel):
    app_id: str
    app_secret: str
    doc_url: str


@app.post("/api/tools/translation-api-compare")
async def translation_api_compare(req: TranslationApiCompareRequest):
    """翻译接口 vs 飞书表格 对比"""
    try:
        result = compare_translation_api_with_feishu(
            req.app_id, req.app_secret, req.doc_url,
        )
        record_id = save_result(result, "android")
        notify_l10n_compare(result, "android", record_id)
        return result
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"error": f"对比失败: {str(e)}"}
