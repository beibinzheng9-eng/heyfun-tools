"""多语言对比模块 - 飞书表格 vs 本地 Language.xlsx"""

import os
import openpyxl
from tools.feishu_sheet_viewer import read_feishu_sheet


def parse_local_excel(file_path: str) -> dict:
    """解析本地 Language.xlsx，返回 {lang: {key: value}}，遍历所有 sheet 合并数据。
    
    支持的列标识：id/key -> key列, en/english -> 英语, sa/ar/arab -> 阿语, zh -> 中文
    """
    result = {"en": {}, "ar": {}, "zh": {}}
    if not os.path.exists(file_path):
        return result

    wb = openpyxl.load_workbook(file_path, data_only=True)
    for ws in wb.worksheets:
        # 在前 10 行中找到表头行（包含 id/key 和 en/sa 等列标识）
        header_row_idx = None
        key_col = None
        en_col = None
        ar_col = None
        zh_col = None

        for i, row in enumerate(ws.iter_rows(max_row=10, values_only=True)):
            cells = [str(c).strip().lower() if c is not None else "" for c in row]
            # 查找包含 id/key 标识的行
            has_key = any(c in ("id", "key") for c in cells)
            has_lang = any(c in ("en", "english", "sa", "ar", "arab", "zh") for c in cells)
            if has_key and has_lang:
                header_row_idx = i
                for j, c in enumerate(cells):
                    if c in ("id", "key"):
                        key_col = j
                    elif c in ("en", "english"):
                        en_col = j
                    elif c in ("sa", "ar", "arab"):
                        ar_col = j
                    elif c == "zh":
                        zh_col = j
                break

        if header_row_idx is None or key_col is None:
            continue

        # 读取数据行（表头行之后）
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i <= header_row_idx:
                continue
            cells = list(row)
            if key_col >= len(cells) or cells[key_col] is None:
                continue
            key = str(cells[key_col]).strip()
            if not key:
                continue

            if en_col is not None and en_col < len(cells) and cells[en_col] is not None:
                val = str(cells[en_col]).strip()
                if val:
                    result["en"][key] = val
            if ar_col is not None and ar_col < len(cells) and cells[ar_col] is not None:
                val = str(cells[ar_col]).strip()
                if val:
                    result["ar"][key] = val
            if zh_col is not None and zh_col < len(cells) and cells[zh_col] is not None:
                val = str(cells[zh_col]).strip()
                if val:
                    result["zh"][key] = val

    wb.close()
    return result


def _parse_sheet_columns(rows):
    """从工作表行数据中识别 key/en/ar 列，返回 (data_start, key_col, en_col, ar_col) 或 None"""
    for i, row in enumerate(rows[:10]):
        row_lower = [str(c).strip().lower() for c in row]
        key_col = 0
        en_col = None
        ar_col = None
        if "id" in row_lower or "key" in row_lower:
            for j, cell in enumerate(row_lower):
                if cell in ("id", "key"):
                    key_col = j
                if cell in ("en", "english"):
                    en_col = j
                if cell in ("sa", "ar", "arab"):
                    ar_col = j
            if en_col is not None or ar_col is not None:
                return i + 1, key_col, en_col, ar_col
    return None


def _extract_sheet_data(rows, data_start, key_col, en_col, ar_col):
    """从行数据中提取 en/ar 字典，以 key 为基准，空值也记录"""
    feishu_en = {}
    feishu_ar = {}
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
    return feishu_en, feishu_ar


def _compare_lang_local(feishu_data, local_data, lang):
    """对比单语言：以飞书 key 为基准，对比本地是否一致"""
    feishu_keys = sorted(feishu_data.keys())
    results = []
    stats = {"match": 0, "mismatch": 0, "feishu_only": 0, "both_empty": 0, "total": len(feishu_keys)}

    for key in feishu_keys:
        f_val = feishu_data[key]
        l_val = local_data.get(key, "")

        if not f_val and not l_val:
            status = "both_empty"
            stats["both_empty"] += 1
        elif f_val == l_val:
            status = "match"
            stats["match"] += 1
        elif l_val:
            status = "mismatch"
            stats["mismatch"] += 1
        else:
            status = "feishu_only"
            stats["feishu_only"] += 1

        results.append({
            "key": key,
            "feishu": f_val,
            "local": l_val,
            "status": status,
            "lang": lang,
        })
    return results, stats


def _compare_lang_local_scoped(feishu_data, local_data, lang):
    """对比单语言：仅对比飞书中存在的 key（用于单个 Tab 视图，逻辑同全量）"""
    return _compare_lang_local(feishu_data, local_data, lang)


def compare_localization(
    app_id: str, app_secret: str, doc_url: str,
    local_excel_path: str,
) -> dict:
    """对比飞书表格和本地 Language.xlsx"""
    # 1. 读取飞书表格
    sheet_result = read_feishu_sheet(app_id, app_secret, doc_url)
    if "error" in sheet_result:
        return sheet_result

    if not sheet_result["sheets"]:
        return {"error": "未找到工作表"}

    # 2. 遍历飞书所有 tab 页，合并 + 按 tab 分别保存
    feishu_en = {}
    feishu_ar = {}
    parsed_sheets = []
    skipped_sheets = []
    # 按 tab 分别存储数据
    per_sheet_data = []  # [{title, en: {key: val}, ar: {key: val}}]

    for s in sheet_result["sheets"]:
        cols = _parse_sheet_columns(s["rows"])
        if cols is None:
            skipped_sheets.append(s["title"])
            continue
        data_start, key_col, en_col, ar_col = cols
        en_data, ar_data = _extract_sheet_data(s["rows"], data_start, key_col, en_col, ar_col)
        feishu_en.update(en_data)
        feishu_ar.update(ar_data)
        parsed_sheets.append(s["title"])
        per_sheet_data.append({"title": s["title"], "en": en_data, "ar": ar_data})

    if not parsed_sheets:
        return {"error": "所有工作表均未找到英语或阿语列标识（en/ar/sa）"}

    # 3. 解析本地 Language.xlsx
    if not os.path.exists(local_excel_path):
        return {"error": f"本地文件不存在: {local_excel_path}"}

    local_data = parse_local_excel(local_excel_path)
    local_en = local_data["en"]
    local_ar = local_data["ar"]

    # 4. 全量对比（合并所有 tab）
    en_results, en_stats = _compare_lang_local(feishu_en, local_en, "en")
    ar_results, ar_stats = _compare_lang_local(feishu_ar, local_ar, "ar")

    # 5. 按 tab 分别对比（只对比该 tab 中飞书存在的 key）
    by_sheet = []
    for sd in per_sheet_data:
        s_en_results, s_en_stats = _compare_lang_local_scoped(sd["en"], local_en, "en")
        s_ar_results, s_ar_stats = _compare_lang_local_scoped(sd["ar"], local_ar, "ar")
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
        "local_excel": os.path.basename(local_excel_path),
        "local_en_keys": len(local_en),
        "local_ar_keys": len(local_ar),
        "en": {"results": en_results, "stats": en_stats},
        "ar": {"results": ar_results, "stats": ar_stats},
        "by_sheet": by_sheet,
    }
