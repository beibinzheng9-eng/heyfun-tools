"""OSS 资源检查工具"""

import asyncio
import aiohttp
import pandas as pd
from io import BytesIO

BASE_URL = "https://basic-album.heyfun.club/gl_ba/"
MAX_CONCURRENCY = 30
MAX_RETRIES = 2
TIMEOUT = 8


def fuzzy_find_column(columns: list, keyword: str):
    kw = keyword.lower().replace(" ", "")
    for col in columns:
        if kw in col.lower().replace(" ", ""):
            return col
    return None


HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "*/*",
}


async def check_url(session: aiohttp.ClientSession, url: str) -> tuple[bool, int]:
    """GET 请求检查资源是否存在，返回 (是否存在, 状态码)"""
    status_code = -1
    for attempt in range(1 + MAX_RETRIES):
        try:
            async with session.get(
                url,
                timeout=aiohttp.ClientTimeout(total=TIMEOUT),
                allow_redirects=True,
                headers=HEADERS,
            ) as resp:
                status_code = resp.status
                if resp.status < 400:
                    return True, status_code
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            status_code = -1
        if attempt < MAX_RETRIES:
            await asyncio.sleep(0.3)
    return False, status_code


async def check_resources(file_bytes: bytes, filename: str) -> dict:
    """解析 Excel 并检查所有资源"""
    df = pd.read_excel(BytesIO(file_bytes))

    tasks = []
    matched_columns = {}

    for keyword in ["prop_icon", "prop_effect"]:
        col = fuzzy_find_column(df.columns.tolist(), keyword)
        if col:
            matched_columns[keyword] = col
            for val in df[col].dropna().unique():
                val = str(val).strip()
                if val:
                    tasks.append((keyword, val, BASE_URL + val))

    if not tasks:
        return {"error": "未找到 prop_icon 或 prop_effect 列"}

    results = []
    semaphore = asyncio.Semaphore(MAX_CONCURRENCY)

    connector = aiohttp.TCPConnector(limit=MAX_CONCURRENCY, force_close=False, ssl=False)
    async with aiohttp.ClientSession(connector=connector) as session:
        async def _check(field, val, url):
            async with semaphore:
                ok, status = await check_url(session, url)
                results.append({
                    "field": field, "filename": val, "url": url,
                    "uploaded": ok, "status_code": status,
                })

        await asyncio.gather(*[_check(f, v, u) for f, v, u in tasks])

    results.sort(key=lambda x: (x["field"], not x["uploaded"], x["filename"]))

    summary = {}
    for keyword in ["prop_icon", "prop_effect"]:
        items = [r for r in results if r["field"] == keyword]
        summary[keyword] = {
            "total": len(items),
            "uploaded": len([r for r in items if r["uploaded"]]),
            "missing": len([r for r in items if not r["uploaded"]]),
            "matched_column": matched_columns.get(keyword),
        }

    return {"results": results, "summary": summary, "total_checked": len(results)}


async def check_resources_from_list(icons: list[str], effects: list[str]) -> dict:
    """从列表直接检查资源（供飞书文档接口使用）"""
    tasks = []
    for val in set(icons):
        if val:
            tasks.append(("prop_icon", val, BASE_URL + val))
    for val in set(effects):
        if val:
            tasks.append(("prop_effect", val, BASE_URL + val))

    if not tasks:
        return {"error": "没有需要检查的资源"}

    results = []
    semaphore = asyncio.Semaphore(MAX_CONCURRENCY)

    connector = aiohttp.TCPConnector(limit=MAX_CONCURRENCY, force_close=False, ssl=False)
    async with aiohttp.ClientSession(connector=connector) as session:
        async def _check(field, val, url):
            async with semaphore:
                ok, status = await check_url(session, url)
                results.append({
                    "field": field, "filename": val, "url": url,
                    "uploaded": ok, "status_code": status,
                })

        await asyncio.gather(*[_check(f, v, u) for f, v, u in tasks])

    results.sort(key=lambda x: (x["field"], not x["uploaded"], x["filename"]))

    summary = {}
    for keyword in ["prop_icon", "prop_effect"]:
        items = [r for r in results if r["field"] == keyword]
        summary[keyword] = {
            "total": len(items),
            "uploaded": len([r for r in items if r["uploaded"]]),
            "missing": len([r for r in items if not r["uploaded"]]),
        }

    return {"results": results, "summary": summary, "total_checked": len(results)}


async def check_resources_from_fields(items: list[tuple[str, str]]) -> dict:
    """通用检查：接受 (field_name, filename) 列表，支持任意字段"""
    tasks = []
    seen = set()
    for field, val in items:
        if val and val not in seen:
            seen.add(val)
            tasks.append((field, val, BASE_URL + val))

    if not tasks:
        return {"error": "没有需要检查的资源"}

    results = []
    semaphore = asyncio.Semaphore(MAX_CONCURRENCY)

    connector = aiohttp.TCPConnector(limit=MAX_CONCURRENCY, force_close=False, ssl=False)
    async with aiohttp.ClientSession(connector=connector) as session:
        async def _check(field, val, url):
            async with semaphore:
                ok, status = await check_url(session, url)
                results.append({
                    "field": field, "filename": val, "url": url,
                    "uploaded": ok, "status_code": status,
                })

        await asyncio.gather(*[_check(f, v, u) for f, v, u in tasks])

    results.sort(key=lambda x: (x["field"], x["filename"]))

    # 动态生成 summary
    all_fields = list(set(r["field"] for r in results))
    summary = {}
    for field in all_fields:
        items = [r for r in results if r["field"] == field]
        summary[field] = {
            "total": len(items),
            "uploaded": len([r for r in items if r["uploaded"]]),
            "missing": len([r for r in items if not r["uploaded"]]),
        }

    return {"results": results, "summary": summary, "total_checked": len(results)}
