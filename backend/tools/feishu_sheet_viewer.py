"""飞书电子表格读取模块 - 获取表格数据用于展示"""

import re
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed

TOKEN_URL = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
BASE = "https://open.feishu.cn/open-apis"


def get_tenant_token(app_id: str, app_secret: str) -> str:
    resp = requests.post(TOKEN_URL, json={"app_id": app_id, "app_secret": app_secret})
    data = resp.json()
    if data.get("code") != 0:
        raise Exception(f"获取 token 失败: {data.get('msg')}")
    return data["tenant_access_token"]


def parse_doc_url(url: str) -> tuple:
    clean_url = url.split("?")[0]
    patterns = {
        "sheet": r"/sheets/([a-zA-Z0-9_-]+)",
        "wiki": r"/wiki/([a-zA-Z0-9_-]+)",
    }
    for doc_type, pattern in patterns.items():
        m = re.search(pattern, clean_url)
        if m:
            return doc_type, m.group(1)
    raise Exception(f"无法识别文档类型，仅支持 sheet 和 wiki 链接: {url}")


def resolve_wiki(token: str, wiki_token: str) -> tuple:
    headers = {"Authorization": f"Bearer {token}"}
    resp = requests.get(f"{BASE}/wiki/v2/spaces/get_node",
                        headers=headers, params={"token": wiki_token})
    data = resp.json()
    if data.get("code") != 0:
        raise Exception(f"获取 wiki 节点失败: {data.get('msg')}")
    node = data["data"]["node"]
    return node["obj_type"], node["obj_token"]


def get_sheet_meta(token: str, sheet_token: str) -> list:
    headers = {"Authorization": f"Bearer {token}"}
    resp = requests.get(f"{BASE}/sheets/v3/spreadsheets/{sheet_token}/sheets/query",
                        headers=headers)
    data = resp.json()
    if data.get("code") != 0:
        raise Exception(f"获取表格元信息失败: {data.get('msg')}")
    return data["data"].get("sheets", [])


def get_sheet_data(token: str, sheet_token: str, sheet_id: str) -> list:
    headers = {"Authorization": f"Bearer {token}"}
    resp = requests.get(
        f"{BASE}/sheets/v2/spreadsheets/{sheet_token}/values/{sheet_id}",
        headers=headers,
        params={"valueRenderOption": "ToString"},
    )
    data = resp.json()
    if data.get("code") != 0:
        raise Exception(f"读取工作表数据失败: {data.get('msg')}")
    return data.get("data", {}).get("valueRange", {}).get("values", [])


def read_feishu_sheet(app_id: str, app_secret: str, doc_url: str) -> dict:
    """读取飞书表格，返回所有工作表的数据"""
    token = get_tenant_token(app_id, app_secret)
    doc_type, doc_token = parse_doc_url(doc_url)

    if doc_type == "wiki":
        obj_type, obj_token = resolve_wiki(token, doc_token)
        if obj_type != "sheet":
            return {"error": f"该 wiki 节点不是电子表格，实际类型: {obj_type}"}
        doc_token = obj_token

    sheets_meta = get_sheet_meta(token, doc_token)
    result = {"sheets": [], "spreadsheet_token": doc_token}

    def _fetch_one(sheet):
        """读取单个工作表数据"""
        sheet_id = sheet["sheet_id"]
        title = sheet.get("title", sheet_id)
        row_count = sheet.get("grid_properties", {}).get("row_count", 0)
        col_count = sheet.get("grid_properties", {}).get("column_count", 0)

        values = get_sheet_data(token, doc_token, sheet_id)

        # 第一行作为表头，其余为数据
        headers = []
        rows = []
        if values:
            headers = [str(v) if v is not None else "" for v in values[0]]
            for row in values[1:]:
                if not any(str(v).strip() for v in row if v is not None):
                    continue
                padded = row + [None] * (len(headers) - len(row)) if len(row) < len(headers) else row
                rows.append([str(v) if v is not None else "" for v in padded[:len(headers)]])

        return {
            "sheet_id": sheet_id,
            "title": title,
            "row_count": row_count,
            "col_count": col_count,
            "headers": headers,
            "rows": rows,
            "data_count": len(rows),
        }

    # 并发读取所有工作表
    with ThreadPoolExecutor(max_workers=min(10, len(sheets_meta))) as pool:
        futures = {pool.submit(_fetch_one, s): s for s in sheets_meta}
        sheet_results = {}
        for future in as_completed(futures):
            sheet = futures[future]
            sheet_results[sheet["sheet_id"]] = future.result()

    # 按原始顺序排列
    for sheet in sheets_meta:
        result["sheets"].append(sheet_results[sheet["sheet_id"]])

    return result
