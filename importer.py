"""CSV 导入：兼容中文/英文表头、UTF-8/GB18030 编码。"""
from __future__ import annotations

import base64
import csv
import io
from typing import Any, Dict, List, Tuple

from collectors import normalize_domain, parse_date
from storage import normalize_currency

ALIASES: Dict[str, str] = {
    "域名": "domain", "domain": "domain", "网站": "domain",
    "注册商": "registrar", "registrar": "registrar", "注册平台": "registrar", "购买平台": "registrar",
    "托管平台": "hosting_platform", "平台": "hosting_platform", "hosting": "hosting_platform",
    "cdn": "hosting_platform", "解析平台": "hosting_platform",
    "注册日期": "register_date", "register_date": "register_date", "购买日期": "register_date",
    "到期日期": "expire_date", "expire_date": "expire_date", "到期时间": "expire_date",
    "过期时间": "expire_date", "expires": "expire_date", "expiration": "expire_date",
    "ssl到期": "ssl_expire_date", "ssl_expire_date": "ssl_expire_date",
    "续费价格": "renewal_cost", "renewal_cost": "renewal_cost", "价格": "renewal_cost", "费用": "renewal_cost",
    "币种": "currency", "currency": "currency",
    "状态": "status", "status": "status",
    "监控范围": "monitor_mode", "monitor_mode": "monitor_mode", "监控模式": "monitor_mode",
    "提醒天数": "remind_days", "remind_days": "remind_days", "自定义提醒": "remind_days",
    "标签": "tags", "tags": "tags",
    "分组": "group_name", "group": "group_name", "group_name": "group_name", "类别": "group_name",
    "价格未知": "cost_unknown", "cost_unknown": "cost_unknown",
    "备注": "notes", "notes": "notes", "说明": "notes",
    "续费链接": "renew_url", "renew_url": "renew_url",
}


def decode_csv(payload: str, content_b64: str = "") -> str:
    if content_b64:
        raw = base64.b64decode(content_b64)
    else:
        raw = payload.encode("utf-8")
    for encoding in ("utf-8-sig", "gb18030", "utf-16"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def parse_csv(text: str) -> Tuple[List[Dict[str, Any]], List[str]]:
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return [], ["CSV 没有表头"]
    mapping: Dict[str, str] = {}
    for header in reader.fieldnames:
        key = (header or "").strip().lstrip("\ufeff")
        mapping[header] = ALIASES.get(key, "")
    rows: List[Dict[str, Any]] = []
    errors: List[str] = []
    for index, raw_row in enumerate(reader, start=2):
        item: Dict[str, Any] = {}
        for header, value in raw_row.items():
            field = mapping.get(header, "")
            if field and value is not None:
                item[field] = str(value).strip()
        name = normalize_domain(item.get("domain", ""))
        if not name or "." not in name:
            errors.append(f"第 {index} 行：域名无效（{item.get('domain', '')}）")
            continue
        item["domain"] = name
        for key in ("expire_date", "register_date", "ssl_expire_date"):
            if item.get(key):
                parsed = parse_date(item[key])
                if parsed:
                    item[key] = parsed
        if item.get("expire_date"):
            item["expire_manual"] = 1
        if item.get("register_date"):
            item["register_manual"] = 1
        if "cost_unknown" in item:
            item["cost_unknown"] = 1 if str(item["cost_unknown"]).strip().lower() in (
                "1", "true", "yes", "是", "未知"
            ) else 0
        if "monitor_mode" in item:
            mode = str(item["monitor_mode"]).strip().lower().replace(" ", "")
            item["monitor_mode"] = "ssl_only" if mode in ("ssl_only", "ssl", "仅ssl", "ssl证书", "仅证书") else "full"
        if item.get("renewal_cost"):
            try:
                text = str(item["renewal_cost"]).strip()
                for token in ("¥", "￥", "元", "RMB", "CNY", "US$", "$", "USD", "€", "EUR", "£", "GBP", "HK$", "HKD"):
                    text = text.replace(token, "")
                item["renewal_cost"] = float(text.strip().replace(",", ""))
            except ValueError:
                errors.append(f"第 {index} 行：价格无法解析（{item['renewal_cost']}）")
                item.pop("renewal_cost", None)
        if "currency" in item:
            item["currency"] = normalize_currency(item["currency"])
        rows.append(item)
    return rows, errors
