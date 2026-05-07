"""翻译接口 vs 飞书表格 对比模块"""

import urllib.request
import json
from tools.feishu_sheet_viewer import read_feishu_sheet

TRANSLATION_API_URL = "http://gl-translation.test.ggamelink.com/v1/translationContent/findByLastUpdateTime"

# 翻译接口语言代码 -> 统一短码
LANG_CODE_MAP = {
    "en-US": "en",
    "ar-SA": "ar",
    "zh-CN": "zh",
}


def fetch_translation_api() -> dict:
    """调用翻译接口，返回 {lang_short: {key: value}}，如 {"en": {...}, "ar": {...}, "zh": {...}}"""
    req = urllib.request.Request(TRANSLATION_API_URL, method="POST")
    req.add_header("Content-Type", "application/json")

    with urllib.request.urlopen(req, timeout=30) as resp:
        chunks = []
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            chunks.append(chunk)
        raw = b"".join(chunks).decode("utf-8")
        data = json.loads(raw)

    result = {}
    for lang_code, entries in data.items():
        if isinstance(entries, dict):
            short = LANG_CODE_MAP.get(lang_code, lang_code.split("-")[0].lower())
            result[short] = entries
    return result


def _parse_sheet_columns(rows):
    """从工作表行数据中识别 key/en/ar/zh 列"""
    for i, row in enumerate(rows[:10]):
        row_lower = [str(c).strip().lower() for c in row]
        key_col = None
        en_col = None
        ar_col = None
        zh_col = None
        if "id" in row_lower or "key" in row_lower:
            for j, cell in enumerate(row_lower):
                if cell in ("id", "key"):
                    key_col = j
                if cell in ("en", "english"):
                    en_col = j
                if cell in ("sa", "ar", "arab"):
                    ar_col = j
                if cell == "zh":
                    zh_col = j
            if key_col is not None and (en_col is not None or ar_col is not None or zh_col is not None):
                return i + 1, key_col, en_col, ar_col, zh_col
    return None


def _extract_sheet_data(rows, data_start, key_col, en_col, ar_col, zh_col):
    """从行数据中提取 en/ar/zh 字典，以 key 为基准，空值也记录"""
    feishu_en = {}
    feishu_ar = {}
    feishu_zh = {}
    for row in rows[data_start:]:
        if key_col >= len(row):
            continue
        key = str(row[key_col]).strip()
        if not key:
            continue
        if en_col is not None:
            val = str(row[en_col]).strip() if en_col < len(row) and row[en_col] is not None else ""
            feishu_en[key] = val
        if ar_col is not None:
            val = str(row[ar_col]).strip() if ar_col < len(row) and row[ar_col] is not None else ""
            feishu_ar[key] = val
        if zh_col is not None:
            val = str(row[zh_col]).strip() if zh_col < len(row) and row[zh_col] is not None else ""
            feishu_zh[key] = val
    return feishu_en, feishu_ar, feishu_zh


def _compare_lang_api(api_dict, feishu_dict, lang):
    """对比单语言：以飞书 key 为基准，对比翻译接口是否一致"""
    feishu_keys = sorted(feishu_dict.keys())
    results = []
    stats = {"match": 0, "mismatch": 0, "feishu_only": 0, "both_empty": 0, "total": len(feishu_keys)}

    for key in feishu_keys:
        f_val = feishu_dict[key]
        a_val = api_dict.get(key, "")

        if not f_val and not a_val:
            status = "both_empty"
            stats["both_empty"] += 1
        elif f_val == a_val or (f_val and a_val and f_val.strip() == a_val.strip()):
            status = "match"
            stats["match"] += 1
        elif a_val:
            status = "mismatch"
            stats["mismatch"] += 1
        else:
            status = "feishu_only"
            stats["feishu_only"] += 1

        results.append({
            "key": key,
            "api": a_val,
            "feishu": f_val,
            "status": status,
            "lang": lang,
        })
    return results, stats


def _compare_lang_api_scoped(api_dict, feishu_dict, lang):
    """对比单语言：仅对比飞书中存在的 key（用于单个 Tab 视图，逻辑同全量）"""
    return _compare_lang_api(api_dict, feishu_dict, lang)


def compare_translation_api_with_feishu(
    app_id: str, app_secret: str, doc_url: str,
) -> dict:
    """对比翻译接口数据 vs 飞书表格数据"""

    # 1. 调用翻译接口
    try:
        api_data = fetch_translation_api()
    except Exception as e:
        return {"error": f"翻译接口调用失败: {str(e)}"}

    api_en = api_data.get("en", {})
    api_ar = api_data.get("ar", {})

    # 2. 读取飞书表格
    sheet_result = read_feishu_sheet(app_id, app_secret, doc_url)
    if "error" in sheet_result:
        return sheet_result

    if not sheet_result["sheets"]:
        return {"error": "未找到工作表"}

    # 3. 遍历飞书所有 tab 页，合并 + 按 tab 分别保存
    feishu_en = {}
    feishu_ar = {}
    parsed_sheets = []
    skipped_sheets = []
    per_sheet_data = []  # [{title, en: {key: val}, ar: {key: val}}]

    for s in sheet_result["sheets"]:
        rows = s.get("rows", [])
        # 需要把 headers 加回第一行来做列识别
        full_rows = [s.get("headers", [])] + rows
        cols = _parse_sheet_columns(full_rows)
        if cols is None:
            skipped_sheets.append(s["title"])
            continue
        data_start, key_col, en_col, ar_col, zh_col = cols
        en_data, ar_data, zh_data = _extract_sheet_data(full_rows, data_start, key_col, en_col, ar_col, zh_col)
        feishu_en.update(en_data)
        feishu_ar.update(ar_data)
        parsed_sheets.append(s["title"])
        per_sheet_data.append({"title": s["title"], "en": en_data, "ar": ar_data})

    if not parsed_sheets:
        return {"error": "所有工作表均未找到有效列标识（id/key + en/ar/zh）"}

    # 4. 全量对比（合并所有 tab）
    en_results, en_stats = _compare_lang_api(api_en, feishu_en, "en")
    ar_results, ar_stats = _compare_lang_api(api_ar, feishu_ar, "ar")

    # 5. 按 tab 分别对比（只对比该 tab 中飞书存在的 key）
    by_sheet = []
    for sd in per_sheet_data:
        s_en_results, s_en_stats = _compare_lang_api_scoped(api_en, sd["en"], "en")
        s_ar_results, s_ar_stats = _compare_lang_api_scoped(api_ar, sd["ar"], "ar")
        by_sheet.append({
            "title": sd["title"],
            "en": {"results": s_en_results, "stats": s_en_stats},
            "ar": {"results": s_ar_results, "stats": s_ar_stats},
        })

    return {
        "sheet_title": ", ".join(parsed_sheets),
        "skipped_sheets": skipped_sheets,
        "total_sheets": len(sheet_result["sheets"]),
        "parsed_sheets": len(parsed_sheets),
        "parsed_sheet_names": parsed_sheets,
        "api_en_keys": len(api_en),
        "api_ar_keys": len(api_ar),
        "feishu_en_keys": len(feishu_en),
        "feishu_ar_keys": len(feishu_ar),
        "en": {"results": en_results, "stats": en_stats},
        "ar": {"results": ar_results, "stats": ar_stats},
        "by_sheet": by_sheet,
    }
