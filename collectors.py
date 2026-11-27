"""到期信息采集：RDAP / WHOIS、SSL 证书、DNS 与 HTTP 可用性。全部使用标准库。"""
from __future__ import annotations

import datetime as dt
import email.utils
import json
import re
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

UA = {"User-Agent": "DomainManager/1.0 (+local)", "Accept": "application/rdap+json, application/json, text/html;q=0.9"}

# doma.in（cctld）运营的后缀有专用 RDAP 服务器；rdap.org/IANA  bootstrap 查不到这些后缀。
CCTLD_RDAP_BASE = "https://rdap.cctld.com/domain/"
CCTLD_SUFFIXES = ("wz.io", "co.fo", "com.fo", "wz.org")

# FurryBox 注册的各种后缀（如 xwx.me / site.tv / owo.name）在注册局 WHOIS 里
# 往往查不到到期时间，需走其官方 WHOIS 服务；没有注册的域名返回 “Domain not found.”
FURRYBOX_WHOIS_BASE = "https://whois.furry.box/"


def _special_rdap_base(domain: str) -> Optional[str]:
    """返回该域名应优先使用的专用 RDAP 服务地址，没有则返回 None。"""
    for suffix in CCTLD_SUFFIXES:
        if domain == suffix or domain.endswith("." + suffix):
            return CCTLD_RDAP_BASE
    return None


def normalize_domain(value: str) -> str:
    """把 https://www.Example.com/path 归一化为 example.com。"""
    name = str(value or "").strip().lower()
    name = re.sub(r"^[a-z][a-z0-9+.-]*://", "", name)
    name = name.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    name = name.split("@")[-1].split(":")[0].strip().strip(".")
    if name.startswith("www."):
        name = name[4:]
    try:
        name = name.encode("idna").decode("ascii")
    except Exception:
        pass
    return name


def parse_date(value: Any) -> Optional[str]:
    """把常见日期格式统一为 YYYY-MM-DD。"""
    if not value:
        return None
    text = str(value).strip()
    if not text or text.lower() in ("null", "none", "n/a"):
        return None
    text = text.replace("Z", "+00:00")
    try:
        return dt.datetime.fromisoformat(text).date().isoformat()
    except Exception:
        pass
    try:
        d = email.utils.parsedate_to_datetime(text)
        if d:
            return d.date().isoformat()
    except Exception:
        pass
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%d-%b-%Y", "%d/%m/%Y", "%Y年%m月%d日"):
        try:
            return dt.datetime.strptime(text[:30], fmt).date().isoformat()
        except Exception:
            continue
    match = re.search(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", text)
    if match:
        try:
            return dt.date(int(match.group(1)), int(match.group(2)), int(match.group(3))).isoformat()
        except Exception:
            pass
    return None


def _http_get(url: str, timeout: int = 8) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(512_000).decode("utf-8", "replace")


def _parse_rdap(data: Dict[str, Any], source: str) -> Dict[str, Any]:
    """把一份 RDAP JSON 解析成统一字段。"""
    result: Dict[str, Any] = {"source": source}
    for event in data.get("events") or []:
        action = str(event.get("eventAction", "")).lower()
        date = parse_date(event.get("eventDate"))
        if not date:
            continue
        if action in ("expiration", "expiry", "expire", "registry expiry date"):
            result["expire_date"] = date
        elif action in ("registration", "creation", "created"):
            result.setdefault("register_date", date)
    for entity in data.get("entities") or []:
        roles = [str(r).lower() for r in (entity.get("roles") or [])]
        # 解析注册商名称
        if "registrar" in roles and not result.get("registrar"):
            for item in (entity.get("vcardArray") or [None, []])[1] or []:
                if isinstance(item, list) and item and item[0] == "fn" and len(item) > 3:
                    result["registrar"] = str(item[3])
                    break
        # 解析注册人（WHOIS owner / registrant）
        if "registrant" in roles and not result.get("whois_owner"):
            owner = _vcard_field(entity, "fn")
            if not owner:
                owner = _vcard_field(entity, "org")
            if owner:
                result["whois_owner"] = owner
    # RDAP 的 nameservers 是结构化字段
    ns = [str(x.get("ldhName", "")).lower().rstrip(".")
          for x in (data.get("nameservers") or []) if isinstance(x, dict)]
    ns = sorted({n for n in ns if n})
    if ns:
        result["nameservers"] = ns
    return result


def _vcard_field(entity: Dict[str, Any], name: str) -> str:
    """从 RDAP entity 的 vcardArray 中取值。"""
    for item in (entity.get("vcardArray") or [None, []])[1] or []:
        if isinstance(item, list) and item and item[0] == name and len(item) > 3:
            value = item[3]
            if isinstance(value, list):
                value = next((v for v in value if isinstance(v, str)), "")
            return str(value).strip()
    return ""


def rdap_lookup(domain: str) -> Dict[str, Any]:
    """优先走专用 RDAP，再走 rdap.org，结构化程度高且不受 WHOIS 43 端口限制。"""
    # 1) doma.in/cctld 运营的后缀：rdap.org 查不到，必须走其专用服务器。
    special = _special_rdap_base(domain)
    if special:
        try:
            data = json.loads(_http_get(f"{special}{domain}"))
            if data.get("errorCode"):
                raise ValueError(f"RDAP errorCode {data['errorCode']}")
            result = _parse_rdap(data, "rdap.cctld.com")
            if result.get("expire_date"):
                return result
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                raise
        except ValueError:
            pass
    # 2) 通用 RDAP bootstrap。
    data = json.loads(_http_get(f"https://rdap.org/domain/{domain}"))
    return _parse_rdap(data, "rdap")


def _whois_raw(query: str, server: str, port: int = 43, timeout: int = 8) -> str:
    with socket.create_connection((server, port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall((query + "\r\n").encode("ascii", "ignore"))
        chunks: List[bytes] = []
        total = 0
        while total < 200_000:
            try:
                data = sock.recv(4096)
            except socket.timeout:
                break
            if not data:
                break
            chunks.append(data)
            total += len(data)
    return b"".join(chunks).decode("utf-8", "replace")


def furrybox_lookup(domain: str) -> Dict[str, Any]:
    """FurryBox 官方 WHOIS（HTTPS 纯文本），覆盖其注册的各种非标准后缀。"""
    raw = _http_get(FURRYBOX_WHOIS_BASE + urllib.parse.quote(domain, safe="."))
    if re.search(r"^Domain not found\.", raw, re.I | re.M):
        return {}
    result: Dict[str, Any] = {"source": "furrybox", "server": "whois.furry.box"}
    fields: Dict[str, str] = {}
    for line in raw.splitlines():
        match = re.match(r"^([A-Za-z][A-Za-z ]*):[ \t]+(.+)$", line)
        if match:
            fields[match.group(1).strip().lower()] = match.group(2).strip()
    mapping = {
        "expires": "expire_date",
        "created": "register_date",
        "registry": "registrar",
        "registrant": "whois_owner",
    }
    for key, target in mapping.items():
        value = fields.get(key, "")
        if not value:
            continue
        if target.endswith("_date"):
            value = parse_date(value)
        if value:
            result[target] = value
    owner = result.get("whois_owner", "")
    if owner.lower() in ("not disclosed", "n/a", "redacted"):
        result.pop("whois_owner", None)
    ns: List[str] = []
    in_ns = False
    for line in raw.splitlines():
        if re.match(r"^Name Servers:[ \t]*", line, re.I):
            in_ns = True
            value = line.split(":", 1)[1].strip()
        elif in_ns and line[:1] in (" ", "\t"):
            value = line.strip()
        else:
            if in_ns:
                break
            continue
        if value and not value.startswith("("):
            match = re.search(r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}\b", value, re.I)
            if match:
                ns.append(match.group(0).lower().rstrip("."))
    if ns:
        result["nameservers"] = sorted(set(ns))
    return result


def whois_lookup(domain: str) -> Dict[str, Any]:
    """WHOIS 兜底：先问 IANA 该后缀的 whois 服务器，再查具体域名。"""
    tld = domain.rsplit(".", 1)[-1]
    server = "whois.iana.org"
    try:
        hint = _whois_raw(tld, server)
        match = re.search(r"(?:Whois\s+Server|whois)\s*:\s*(\S+)", hint, re.I)
        if match and "." in match.group(1):
            server = match.group(1).strip()
    except Exception:
        pass
    raw = _whois_raw(domain, server)
    result: Dict[str, Any] = {"source": "whois", "server": server}
    # 注意：冒号后只跳过空格/制表符。用 \s* 会跨行，把下一行内容误当成值。
    patterns = {
        "expire_date": r"^(?:Registry Expiry Date|Expiry Date|Expiration Date|Domain Expiration Date|paid-till|expires|expire|Expire Date|到期时间)[ \t]*:[ \t]*(.+)$",
        "register_date": r"^(?:Creation Date|Created Date|registered|Registered on|Registration Time|Domain Registration Date|注册时间)[ \t]*:[ \t]*(.+)$",
    }
    for key, pattern in patterns.items():
        match = re.search(pattern, raw, re.I | re.M)
        if not match:
            continue
        value = match.group(1).strip()
        result[key] = parse_date(value) if key.endswith("date") else value

    # 注册商有两种常见写法：同行 "Registrar: X"，或分节 "Registrar:\nname: X"（如 .ee）。
    match = re.search(r"^(?:Registrar|Sponsoring Registrar|注册商)[ \t]*:[ \t]*(.*)$", raw, re.I | re.M)
    if match:
        registrar = match.group(1).strip()
        if not registrar:
            tail = raw[match.end():match.end() + 300]
            name_match = re.search(r"^name[ \t]*:[ \t]*(.+)$", tail, re.I | re.M)
            if name_match:
                registrar = name_match.group(1).strip()
        if registrar:
            result["registrar"] = registrar
    # 注册人 / 组织
    owner_match = re.search(
        r"^(?:Registrant Name|Registrant Organization|Registrant|org-name|org|Registrant\s+Contact\s+Name)[ \t]*:[ \t]*(.*)$",
        raw, re.I | re.M,
    )
    if owner_match:
        owner = owner_match.group(1).strip()
        if owner and not re.match(r"^(REDACTED|PRIVATE|REDACTED FOR PRIVACY|DATA REDACTED|N/A)$", owner, re.I):
            result["whois_owner"] = owner
    # NS 记录
    ns = sorted({m.group(1).strip().lower().rstrip(".")
                 for m in re.finditer(r"^(?:Name Server|NS|nserver)[ \t]*:[ \t]*(\S+)", raw, re.I | re.M)})
    if ns:
        result["nameservers"] = ns
    return result


def check_domain_info(domain: str) -> Dict[str, Any]:
    domain = normalize_domain(domain)
    merged: Dict[str, Any] = {}
    errors: List[str] = []
    # FurryBox 域名在注册局 WHOIS 中通常没有到期时间，优先走其官方服务。
    try:
        furrybox = furrybox_lookup(domain)
        if furrybox.get("expire_date") or furrybox.get("registrar"):
            return furrybox
    except Exception:
        pass  # 服务不可达时静默回退到通用 RDAP/WHOIS
    try:
        merged.update(rdap_lookup(domain))
    except urllib.error.HTTPError as exc:
        # 很多 ccTLD（如 .ee）没有发布 RDAP 服务，404 属于正常情况，静默走 WHOIS。
        if exc.code != 404:
            errors.append(f"RDAP: HTTP {exc.code}")
    except Exception as exc:
        errors.append(f"RDAP: {exc}")
    if not merged.get("expire_date") or not merged.get("registrar"):
        try:
            whois = whois_lookup(domain)
            for key, value in whois.items():
                if value and (key not in merged or key == "source" or not merged.get(key)):
                    merged[key] = value
        except Exception as exc:
            errors.append(f"WHOIS: {exc}")
    if errors:
        merged["error"] = " | ".join(errors)
    return merged


def check_ssl(domain: str, timeout: int = 8) -> Dict[str, Any]:
    host = normalize_domain(domain)
    context = ssl.create_default_context()
    with socket.create_connection((host, 443), timeout=timeout) as raw_sock:
        with context.wrap_socket(raw_sock, server_hostname=host) as sock:
            cert = sock.getpeercert()
    issuer = {}
    for item in cert.get("issuer", ()):
        if item and len(item) >= 2:
            issuer[item[0]] = item[1]
    return {
        "ssl_expire_date": parse_date(cert.get("notAfter")),
        "ssl_issuer": issuer.get("organizationName") or issuer.get("commonName") or "",
        "ssl_ok": True,
    }


def check_dns(domain: str, timeout: int = 8) -> Dict[str, Any]:
    host = normalize_domain(domain)
    infos = socket.getaddrinfo(host, None)
    ips = sorted({info[4][0] for info in infos if info and info[4]})
    status: Optional[int] = None
    try:
        with urllib.request.urlopen(
            urllib.request.Request(f"https://{host}/", headers={"User-Agent": UA["User-Agent"]}),
            timeout=timeout,
        ) as resp:
            status = resp.status
    except urllib.error.HTTPError as exc:
        status = exc.code
    except Exception:
        status = None
    healthy = bool(ips) and status is not None and status < 500
    return {
        "dns_ok": bool(ips),
        "ips": ips[:5],
        "http_status": status,
        "health_status": "正常" if healthy else "异常",
    }
