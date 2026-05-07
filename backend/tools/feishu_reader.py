"""飞书云文档读取模块 - 解析内嵌表格数据"""

import re
import requests

TOKEN_URL = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
RESOURCE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".zip", ".lottie", ".pag")


def get_tenant_token(app_id: str, app_secret: str) -> str:
    resp = requests.post(TOKEN_URL, json={"app_id": app_id, "app_secret": app_secret})
    data = resp.json()
    if data.get("code") != 0:
        raise Exception(f"获取 token 失败: {data.get('msg')}")
    return data["tenant_access_token"]


def parse_doc_url(url: str) -> tuple:
    patterns = {
        "sheet": r"/sheets/([a-zA-Z0-9_-]+)",
        "docx": r"/docx/([a-zA-Z0-9_-]+)",
        "wiki": r"/wiki/([a-zA-Z0-9_-]+)",
    }
    for doc_type, pattern in patterns.items():
        m = re.search(pattern, url)
        if m:
            return doc_type, m.group(1)
    raise Exception(f"无法识别文档类型: {url}")


def resolve_wiki(token: str, wiki_token: str) -> tuple:
    headers = {"Authorization": f"Bearer {token}"}
    resp = requests.get(
        "https://open.feishu.cn/open-apis/wiki/v2/spaces/get_node",
        headers=headers, params={"token": wiki_token},
    )
    data = resp.json()
    if data.get("code") != 0:
        raise Exception(f"获取 wiki 节点失败: {data.get('msg')}")
    node = data["data"]["node"]
    return node["obj_type"], node["obj_token"]


def get_all_blocks(token: str, doc_token: str) -> list:
    headers = {"Authorization": f"Bearer {token}"}
    all_blocks = []
    page_token = None
    while True:
        params = {"page_size": 500}
        if page_token:
            params["page_token"] = page_token
        resp = requests.get(
            f"https://open.feishu.cn/open-apis/docx/v1/documents/{doc_token}/blocks",
            headers=headers, params=params,
        )
        data = resp.json()
        if data.get("code") != 0:
            raise Exception(f"读取文档失败: {data.get('msg')}")
        all_blocks.extend(data["data"]["items"])
        if not data["data"].get("has_more"):
            break
        page_token = data["data"].get("page_token")
    return all_blocks


def extract_text(elements: list) -> str:
    """提取文本，过滤掉删除线（strikethrough）内容"""
    parts = []
    for el in elements:
        if "text_run" not in el:
            continue
        style = el["text_run"].get("text_element_style", {})
        if style.get("strikethrough"):
            continue
        parts.append(el["text_run"]["content"])
    return "".join(parts)


def is_resource_file(text: str) -> bool:
    text = text.strip().lower()
    return any(text.endswith(ext) for ext in RESOURCE_EXTENSIONS)


def _match_row(text: str, pattern: str) -> bool:
    """判断文本是否匹配数据行特征。pattern 可以是逗号分隔的多个关键词，任一匹配即可。"""
    keywords = [k.strip() for k in pattern.split(",") if k.strip()]
    for kw in keywords:
        if kw in text:
            return True
    return False


def extract_all_resources(texts: list[str], target_fields: list[str] = None, row_prefix: str = "v1_") -> dict:
    """
    规则解析：
    1. 找到 prop_id 表头，确定目标字段在表头中的位置
    2. 用 v1_ 开头标记每行数据的起始
    3. 在每行数据中，第一个 .png 文件 -> prop_icon，.zip 文件 -> prop_effect
    4. 对于资源文件字段，按扩展名判断归属
    5. 对于非资源文件字段，无法通过规则解析（需要 AI 模式）
    """
    if target_fields is None:
        target_fields = ["prop_icon", "prop_effect"]

    table_starts = []
    for i, t in enumerate(texts):
        if t.strip().lower() == "prop_id":
            table_starts.append(i)

    if not table_starts:
        return {"error": "未找到 prop_id 表头标记"}

    all_resources = []
    modules_found = []

    for table_idx, start in enumerate(table_starts):
        first_data = None
        for j in range(start + 1, min(start + 20, len(texts))):
            if _match_row(texts[j].strip(), row_prefix):
                first_data = j
                break
        if first_data is None:
            continue

        header = [texts[k].strip() for k in range(start, first_data)]

        # 确定哪些目标字段在表头中
        matched_fields = {}
        for hi, h in enumerate(header):
            h_lower = h.lower().replace(" ", "").replace("（", "(").replace("）", ")")
            for field in target_fields:
                if field.lower() in h_lower:
                    matched_fields[field] = hi

        if not matched_fields:
            continue

        # 找模块名
        module = "未知模块"
        for j in range(start - 1, max(start - 10, -1), -1):
            if j >= 0 and any(kw in texts[j] for kw in ["道具", "type="]):
                module = texts[j]
                break
        if module not in modules_found:
            modules_found.append(module)

        # 找数据结束位置
        next_start = table_starts[table_idx + 1] if table_idx + 1 < len(table_starts) else len(texts)
        data_end = next_start
        for j in range(first_data, next_start):
            t = texts[j].strip()
            if ("共" in t and "个道具" in t) or ("总计" in t and "个道具" in t):
                data_end = j
                break

        # 找所有匹配前缀的行
        row_starts = []
        for j in range(first_data, data_end):
            if _match_row(texts[j].strip(), row_prefix):
                row_starts.append(j)

        # 逐行解析
        for ri, rs in enumerate(row_starts):
            row_end = row_starts[ri + 1] if ri + 1 < len(row_starts) else data_end
            row_texts = [texts[k].strip() for k in range(rs, row_end)]

            # 按资源文件扩展名判断字段归属
            resource_index = 0
            for cell in row_texts:
                if is_resource_file(cell):
                    if cell.lower().endswith((".zip", ".lottie", ".pag")):
                        field = "prop_effect"
                    else:
                        if resource_index == 0:
                            field = "prop_icon"
                        else:
                            field = "prop_effect"
                        resource_index += 1

                    if field in matched_fields:
                        all_resources.append({
                            "filename": cell, "field": field, "module": module,
                        })

    # 去重
    seen = set()
    unique = []
    for r in all_resources:
        key = f"{r['filename']}_{r['field']}"
        if key not in seen:
            seen.add(key)
            unique.append(r)

    fields_data = {}
    detail_map = {}
    for r in unique:
        fields_data.setdefault(r["field"], []).append(r["filename"])
        detail_map.setdefault(r["field"], []).append({"value": r["filename"], "module": r["module"]})

    return {
        "prop_icon": fields_data.get("prop_icon", []),
        "prop_effect": fields_data.get("prop_effect", []),
        "fields_data": fields_data,
        "detail_map": detail_map,
        "modules_found": modules_found,
        "total": len(unique),
    }


async def read_feishu_doc(app_id: str, app_secret: str, doc_url: str,
                          use_ai: bool = False, target_fields: list[str] = None,
                          row_prefix: str = "v1_") -> dict:
    if target_fields is None:
        target_fields = ["prop_icon", "prop_effect"]

    token = get_tenant_token(app_id, app_secret)
    doc_type, doc_token = parse_doc_url(doc_url)

    if doc_type == "wiki":
        obj_type, obj_token = resolve_wiki(token, doc_token)
        if obj_type in ("docx", "doc"):
            doc_type = "docx"
            doc_token = obj_token
        elif obj_type == "sheet":
            doc_type = "sheet"
            doc_token = obj_token
        else:
            return {"error": f"不支持的 wiki 节点类型: {obj_type}"}

    if doc_type == "docx":
        blocks = get_all_blocks(token, doc_token)
        all_texts = []
        for b in blocks:
            if b.get("block_type") == 2:
                elements = b.get("text", {}).get("elements", [])
                text = extract_text(elements).strip()
                if text:
                    all_texts.append(text)

        if use_ai:
            from tools.llm_parser import ai_extract_resources
            return ai_extract_resources(all_texts, target_fields)
        else:
            return extract_all_resources(all_texts, target_fields, row_prefix)
    elif doc_type == "sheet":
        return {"error": "电子表格请使用 Excel 上传功能"}
    else:
        return {"error": f"不支持的文档类型: {doc_type}"}
