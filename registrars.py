"""可插拔注册商适配器。新增平台时在此注册一个 sync_ 函数即可。"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, List

REGISTRY: Dict[str, Dict[str, Any]] = {}


def registrar(name: str, label: str, fields: List[str]):
    def decorator(func: Callable[[Dict[str, Any]], List[Dict[str, Any]]]):
        REGISTRY[name] = {"name": name, "label": label, "fields": fields, "func": func}
        return func
    return decorator


def list_adapters() -> List[Dict[str, Any]]:
    return [
        {"name": item["name"], "label": item["label"], "fields": item["fields"]}
        for item in REGISTRY.values()
    ]


@registrar("cloudflare", "Cloudflare", ["api_token"])
def sync_cloudflare(settings: Dict[str, Any]) -> List[Dict[str, Any]]:
    """用 API Token 读取 Cloudflare Zones，把域名纳入台账。"""
    token = str(settings.get("api_token", "")).strip()
    if not token:
        raise ValueError("未配置 Cloudflare API Token")
    rows: List[Dict[str, Any]] = []
    page = 1
    while True:
        url = "https://api.cloudflare.com/client/v4/zones?" + urllib.parse.urlencode(
            {"per_page": 50, "page": page}
        )
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "DomainManager/1.0",
        })
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        if not data.get("success"):
            raise RuntimeError(f"Cloudflare API: {data.get('errors')}")
        result = data.get("result") or []
        for zone in result:
            rows.append({
                "domain": zone.get("name", ""),
                "registrar": "Cloudflare",
                "hosting_platform": "Cloudflare",
                "expire_date": zone.get("expires_on", "") or "",
                "status": "active",
                "auto_check": True,
            })
        info = data.get("result_info") or {}
        if page >= int(info.get("total_pages", 1) or 1):
            break
        page += 1
        if page > 20:
            break
    return rows


@registrar("dnshe", "DNSHE 免费域名", ["api_key", "api_secret"])
def sync_dnshe(settings: Dict[str, Any]) -> List[Dict[str, Any]]:
    """用 API Key/Secret 读取 DNSHE 账户下的免费子域，同步注册/到期日期进台账。

    API 文档：https://my.dnshe.com/knowledgebase/13/... 或 GitHub DNSHE-FreeDomains/docs/api.md
    列表接口：GET https://api005.dnshe.com/index.php?m=domain_hub
              &endpoint=subdomains&action=list&per_page=200
    请求头：X-API-Key / X-API-Secret
    """
    from collectors import parse_date

    api_key = str(settings.get("api_key", "")).strip()
    api_secret = str(settings.get("api_secret", "")).strip()
    if not api_key or not api_secret:
        raise ValueError("未配置 DNSHE API Key / Secret（在 DNSHE 后台『API 管理』页生成）")

    base = "https://api005.dnshe.com/index.php?m=domain_hub"
    rows: List[Dict[str, Any]] = []
    cursor = 0
    seen = set()
    for _ in range(20):  # 最多 20 页，防止无限循环
        params = {"endpoint": "subdomains", "action": "list", "per_page": 200, "fields": "id,subdomain,rootdomain,full_domain,status,created_at,expires_at,never_expires"}
        if cursor:
            params["cursor_id"] = cursor
        url = base + "&" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={
            "X-API-Key": api_key,
            "X-API-Secret": api_secret,
            "Accept": "application/json",
            "User-Agent": "DomainManager/1.0",
        })
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        if not data.get("success"):
            raise RuntimeError(f"DNSHE API: {data.get('error_code')} {data.get('message')}")
        for sub in data.get("subdomains") or []:
            name = str(sub.get("full_domain") or "").strip().lower()
            if not name or name in seen:
                continue
            seen.add(name)
            # never_expires 或永久域名返回 2999-12-31，视为无到期日（不写入未来假日期）。
            expires = parse_date(sub.get("expires_at"))
            if sub.get("never_expires") or (expires and expires.startswith("2999")):
                expires = ""
            status = str(sub.get("status") or "active").lower()
            rows.append({
                "domain": name,
                "registrar": "DNSHE",
                "hosting_platform": "",
                "register_date": parse_date(sub.get("created_at")) or "",
                "expire_date": expires or "",
                "expire_manual": 1 if expires else 0,   # API 值为权威，锁定不被 WHOIS 覆盖
                "register_manual": 1 if sub.get("created_at") else 0,
                "status": "active" if status == "active" else "abandoned",
                "cost_unknown": 0,
                "renewal_cost": 0,
                "auto_check": True,
            })
        pagination = data.get("pagination") or {}
        if not pagination.get("has_more"):
            break
        cursor = int(pagination.get("next_cursor_id") or 0)
        if not cursor:
            break
    return rows


def sync_all(config: Dict[str, Any]) -> Dict[str, Any]:
    """按配置执行所有已启用适配器，返回导入候选与错误。"""
    imported: List[Dict[str, Any]] = []
    errors: List[Dict[str, str]] = []
    registrar_cfg = config.get("registrars") or {}
    for name, item in REGISTRY.items():
        settings = registrar_cfg.get(name) or {}
        if not settings.get("enabled"):
            continue
        try:
            rows = item["func"](settings)
            imported.extend(rows)
        except Exception as exc:
            errors.append({"adapter": name, "error": str(exc)})
    return {"imported": imported, "errors": errors}
