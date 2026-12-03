"""本地 HTTP 服务：静态页面 + JSON API。仅监听 127.0.0.1。"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import mimetypes
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

import auth
import collectors
import config
import fx
import importer
import notifiers
import registrars
import scheduler
import storage

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")

# 静态资源版本化：用文件内容 hash 作为 URL 查询参数（?v=xxx）。
# 文件改动 → hash 变 → URL 变 → 浏览器必然重新下载；URL 不变时可长缓存。
_VERSIONED_ASSETS = ("style.css", "i18n.js", "app.js")


def _asset_versions() -> Dict[str, str]:
    versions: Dict[str, str] = {}
    for name in _VERSIONED_ASSETS:
        full = os.path.join(STATIC_DIR, name)
        try:
            with open(full, "rb") as fh:
                versions[name] = hashlib.sha256(fh.read()).hexdigest()[:10]
        except OSError:
            versions[name] = "0"
    return versions


def dashboard_data() -> Dict[str, Any]:
    domains = storage.list_domains()
    cfg = config.load_config()
    fx.ensure_fresh(cfg)
    fx_state = fx.status(cfg)
    fx_base = fx_state["base"]
    fx_effective = fx_state["effective"]
    today = config.local_today(cfg)
    warning_days = [int(x) for x in cfg.get("warning_days") or [] if str(x).isdigit()]
    window = max(warning_days) if warning_days else 30
    ssl_window = int(cfg.get("ssl_warning_days") or 30)

    def effective_window(domain: Dict[str, Any]) -> int:
        custom = storage.normalize_remind_days(domain.get("remind_days"))
        if custom:
            return max(int(x) for x in custom.split(",") if x.isdigit())
        return window

    def is_abandoned(domain: Dict[str, Any]) -> bool:
        return str(domain.get("status") or "").strip().lower() == "abandoned"

    upcoming: list[Dict[str, Any]] = []
    expired_count = 0
    for domain in domains:
        if str(domain.get("monitor_mode") or "").lower() == "ssl_only" or is_abandoned(domain):
            continue
        expire_raw = collectors.parse_date(domain.get("expire_date"))
        expire = dt.date.fromisoformat(expire_raw) if expire_raw else None
        if expire:
            left = (expire - today).days
            item = dict(domain)
            item["days_left"] = left
            upcoming.append(item)
            if left < 0:
                expired_count += 1
        else:
            item = dict(domain)
            item["days_left"] = None
            upcoming.append(item)
    upcoming.sort(key=lambda d: (d.get("days_left") is None, d.get("days_left") or 0))

    ssl_warning = 0
    for domain in domains:
        if is_abandoned(domain):
            continue
        ssl_raw = collectors.parse_date(domain.get("ssl_expire_date"))
        ssl_date = dt.date.fromisoformat(ssl_raw) if ssl_raw else None
        if ssl_date and (ssl_date - today).days <= ssl_window:
            ssl_warning += 1

    by_registrar: Dict[str, Dict[str, Any]] = {}
    by_group: Dict[str, Dict[str, Any]] = {}
    cost_by_currency: Dict[str, float] = {}
    converted_total = 0.0
    converted_any = False
    for domain in domains:
        name = domain.get("registrar") or "未填写"
        slot = by_registrar.setdefault(name, {
            "name": name, "count": 0, "cost": 0.0,
            "cost_converted": 0.0, "cost_by_currency": {},
        })
        slot["count"] += 1
        group_name = domain.get("group_name") or "未分组"
        by_group.setdefault(group_name, {"name": group_name, "count": 0})
        by_group[group_name]["count"] += 1
        try:
            amount = float(domain.get("renewal_cost") or 0)
        except (TypeError, ValueError):
            continue
        if not amount:
            continue
        currency = storage.normalize_currency(domain.get("currency"))
        cost_by_currency[currency] = cost_by_currency.get(currency, 0.0) + amount
        slot["cost_by_currency"][currency] = slot["cost_by_currency"].get(currency, 0.0) + amount
        if currency == "CNY":
            slot["cost"] += amount
        converted = fx.convert_amount(amount, currency, fx_base, fx_effective)
        if converted is not None:
            converted_total += converted
            slot["cost_converted"] += converted
            if currency != fx_base:
                converted_any = True

    return {
        "total": len(domains),
        "expiring_soon": sum(1 for d in upcoming if d.get("days_left") is not None and 0 <= d["days_left"] <= effective_window(d)),
        "expired": expired_count,
        "ssl_warning": ssl_warning,
        "annual_cost": round(converted_total if converted_total else cost_by_currency.get("CNY", 0.0), 2),
        "cost_base": fx_base,
        "cost_estimated": converted_any,
        "fx": fx_state,
        "cost_by_currency": {k: round(v, 2) for k, v in sorted(cost_by_currency.items())},
        "unknown_dates": sum(1 for d in domains
                             if str(d.get("monitor_mode") or "").lower() != "ssl_only"
                             and not is_abandoned(d)
                             and not d.get("expire_date")),
        "by_registrar": sorted(by_registrar.values(), key=lambda x: -x["count"]),
        "by_group": sorted(by_group.values(), key=lambda x: -x["count"]),
        "upcoming": upcoming[:10],
        "recent_notifications": storage.list_notifications(8),
        "recent_changes": storage.list_changes(8),
        "change_count": len(storage.list_changes(500)),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "DomainManager/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"[{self.address_string()}] {fmt % args}", flush=True)

    def _send_bytes(self, body: bytes, content_type: str, status: int = 200,
                    extra_headers: Optional[Dict[str, str]] = None,
                    cache_control: str = "no-store") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache_control)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; script-src 'self'; style-src 'self' "
                         "https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; "
                         "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")
        is_https = (os.environ.get("COOKIE_SECURE") == "1" or
                    (os.environ.get("TRUST_PROXY") == "1" and
                     self.headers.get("X-Forwarded-Proto", "").lower() == "https"))
        if is_https:
            self.send_header("Strict-Transport-Security",
                             "max-age=31536000; includeSubDomains")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, payload: Any, status: int = 200,
                   extra_headers: Optional[Dict[str, str]] = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(body, "application/json; charset=utf-8", status, extra_headers)

    # ---------- 认证 ----------
    def _client_ip(self) -> str:
        # 默认用直连 IP；只有显式信任反代时才读取 X-Forwarded-For
        if os.environ.get("TRUST_PROXY") == "1":
            forwarded = self.headers.get("X-Forwarded-For", "")
            if forwarded:
                return forwarded.split(",")[0].strip()
        return self.client_address[0] if self.client_address else "unknown"

    def _public_host(self) -> str:
        """对外可见的 Host：反代场景优先信任 X-Forwarded-Host。

        只有在 TRUST_PROXY=1（明确信任反代）时才读取该头；直接暴露服务时
        仍使用原始 Host，避免攻击者伪造公网域名绕过 CSRF 校验。
        """
        host = self.headers.get("Host", "").strip()
        if os.environ.get("TRUST_PROXY") == "1":
            forwarded = self.headers.get("X-Forwarded-Host", "").split(",")[0].strip()
            if forwarded:
                host = forwarded
        return host

    def _session_token(self) -> Optional[str]:
        return auth.parse_cookie(self.headers.get("Cookie")).get(auth.COOKIE_NAME)

    def _authenticated(self) -> bool:
        return auth.valid_session(self._session_token())

    def _cookie(self, token: str, max_age: int = auth.SESSION_TTL) -> str:
        secure = "; Secure" if os.environ.get("COOKIE_SECURE") == "1" else ""
        return (f"{auth.COOKIE_NAME}={token}; Path=/; HttpOnly; SameSite=Lax"
                f"{secure}; Max-Age={max_age}")

    def _require_auth(self) -> bool:
        if self._authenticated():
            return True
        self._send_json({"error": "未登录或会话已过期", "code": "unauthorized"}, 401)
        return False

    def _webauthn_context(self) -> Tuple[str, str]:
        """按当前请求计算 (rp_id, origin)，不接受客户端传值。

        默认使用 Host；TRUST_PROXY=1 时优先使用 X-Forwarded-Host，
        否则反代后的 RP ID 会变成 127.0.0.1:8765 导致 Passkey 失效。
        ALLOWED_ORIGINS 不参与 RP ID（那是 CSRF 白名单，不是 WebAuthn 身份）。
        """
        host = self._public_host()
        if not host or ":" not in host:
            # 无端口时也要能工作
            pass
        rp_id = host.split(":")[0].strip().lower()
        if not rp_id:
            raise ValueError("无法确定 RP ID，请检查 Host 头")
        if os.environ.get("COOKIE_SECURE") == "1" or (
            os.environ.get("TRUST_PROXY") == "1"
            and self.headers.get("X-Forwarded-Proto", "").lower() == "https"
        ):
            scheme = "https"
        else:
            scheme = "http"
        origin = f"{scheme}://{host}"
        return rp_id, origin

    def _check_origin(self) -> bool:
        """CSRF 纵深防御：浏览器发起的写请求 Origin 必须与 Host 同源。

        无 Origin 头（curl/脚本/同源 GET）放行；有则严格校验。
        可通过 ALLOWED_ORIGINS 环境变量补充白名单（逗号分隔）。
        """
        origin = self.headers.get("Origin")
        if not origin:
            return True
        host = self._public_host()
        expected = {f"http://{host}", f"https://{host}"}
        for extra in os.environ.get("ALLOWED_ORIGINS", "").split(","):
            if extra.strip():
                expected.add(extra.strip())
        if origin.rstrip("/") in expected:
            return True
        # 只打印来源与对外 Host，便于排查反代未透传 Host / X-Forwarded-Host 的情况。
        print(f"[CSRF 拒绝] Origin={origin}, 对外 Host={host}, 允许={sorted(expected)}", flush=True)
        self._send_json({"error": "请求来源不被允许（CSRF 校验失败）"}, 403)
        return False

    def _read_json(self) -> Dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > 30 * 1024 * 1024:
                return {}
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _serve_static(self, path: str, query: str = "") -> None:
        if path == "/":
            filename = "index.html"
        elif path.startswith("/static/"):
            filename = os.path.basename(path[len("/static/"):])
        else:
            self._send_json({"error": "not found"}, 404)
            return
        safe = os.path.basename(filename)
        full = os.path.join(STATIC_DIR, safe)
        if not os.path.isfile(full):
            self._send_json({"error": "not found"}, 404)
            return
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            body = f.read()
        if path == "/":
            # 注入内容 hash：文件改动后 URL 变化，绕过浏览器/反代缓存
            versions = _asset_versions()
            html = body.decode("utf-8")
            for name, version in versions.items():
                html = html.replace(f"/static/{name}\"", f"/static/{name}?v={version}\"")
            body = html.encode("utf-8")
            self._send_bytes(body, "text/html; charset=utf-8")
            return
        # 带 v 查询参数的是内容寻址资源，可安全长缓存；裸 URL 仍不缓存
        has_version = "v" in parse_qs(query)
        cache = "public, max-age=31536000, immutable" if has_version else "no-store"
        self._send_bytes(body, ctype, cache_control=cache)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if path.startswith("/api/"):
                if path == "/api/auth/status":
                    configured = auth.is_configured()
                    self._send_json({
                        "configured": configured,
                        "authenticated": self._authenticated(),
                        "needs_setup_token": not configured,
                        "totp_enabled": auth.totp_status()["enabled"],
                        "passkey": auth.passkey_public_status(),
                        "data_error": bool(auth.load_error()),
                    })
                    return
                if path == "/api/health":
                    # 健康检查不依赖 data/config.json，避免权限异常时容器被误判为不健康。
                    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(timespec="seconds")
                    self._send_json({"ok": True, "time": now})
                    return
                if path == "/api/auth/totp/status":
                    if not self._require_auth():
                        return
                    self._send_json(auth.totp_status())
                    return
                if not self._require_auth():
                    return
                self._handle_get_api(path, parse_qs(parsed.query))
            else:
                self._serve_static(path, parsed.query)
        except Exception as exc:
            print(f"[内部错误] GET {path}: {exc!r}", flush=True)
            self._send_json({"error": "服务器内部错误"}, 500)

    def _handle_get_api(self, path: str, query: Dict[str, list]) -> None:
        if path == "/api/dashboard":
            self._send_json(dashboard_data())
        elif path == "/api/domains":
            self._send_json({"domains": storage.list_domains()})
        elif path == "/api/config":
            self._send_json({"config": config.public_config(config.load_config())})
        elif path == "/api/fx":
            self._send_json(fx.status(config.load_config()))
        elif path == "/api/notifications":
            self._send_json({"items": storage.list_notifications(200)})
        elif path == "/api/checks":
            self._send_json({"items": storage.list_checks(300)})
        elif path == "/api/changes":
            domain_id = None
            if query.get("domain_id") and query["domain_id"][0].isdigit():
                domain_id = int(query["domain_id"][0])
            self._send_json({"items": storage.list_changes(300, domain_id)})
        elif path == "/api/snapshots":
            domain_id = None
            if query.get("domain_id") and query["domain_id"][0].isdigit():
                domain_id = int(query["domain_id"][0])
            if domain_id is None:
                self._send_json({"items": storage.list_all_snapshots(300)})
            else:
                self._send_json({"items": storage.list_snapshots(domain_id, 100)})
        elif path == "/api/registrars":
            self._send_json({"adapters": registrars.list_adapters()})
        elif path == "/api/audit":
            self._send_json({"items": storage.list_audit(200)})
        elif path == "/api/backup":
            self._send_json({
                "format": "domain-manager-backup",
                "version": 1,
                "exported_at": config.local_now_str(),
                "config": config.load_config(),
                "data": storage.export_all(),
            })
        else:
            self._send_json({"error": "not found"}, 404)

    def do_POST(self) -> None:
        if not self._check_origin():
            return
        parsed = urlparse(self.path)
        path = parsed.path
        body = self._read_json()
        try:
            if path == "/api/auth/setup":
                if auth.load_error():
                    self._send_json({"error": "数据目录权限异常，请先修复 data/ 权限后再初始化（详见容器日志）"}, 500)
                    return
                try:
                    ok = auth.setup(str(body.get("password", "")),
                                    str(body.get("setup_token", "")))
                except PermissionError:
                    self._send_json({"error": "首设令牌无效，请查看容器启动日志"}, 403)
                    return
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, 400)
                    return
                if ok:
                    token = auth.create_session()
                    self._send_json({"ok": True}, 201, {"Set-Cookie": self._cookie(token)})
                else:
                    self._send_json({"error": "密码已设置，请直接登录"}, 409)
                return
            if path == "/api/auth/login":
                result = auth.login_verify(self._client_ip(), str(body.get("password", "")),
                                           str(body.get("code") or ""))
                if result.get("ok"):
                    token = auth.create_session()
                    self._send_json({"ok": True}, 200, {"Set-Cookie": self._cookie(token)})
                elif result.get("locked"):
                    self._send_json({"error": "尝试次数过多，请稍后再试",
                                     "retry_after": result.get("retry_after", 0)}, 429)
                elif result.get("need_code"):
                    self._send_json({"error": "请输入验证器中的 6 位验证码或恢复码",
                                     "need_code": True}, 401)
                else:
                    self._send_json({"error": "密码或验证码错误",
                                     "remaining": result.get("remaining", 0)}, 401)
                return
            if path == "/api/auth/logout":
                auth.destroy_session(self._session_token())
                self._send_json({"ok": True}, 200,
                                {"Set-Cookie": self._cookie("", 0)})
                return
            if path == "/api/auth/change-password":
                if not self._require_auth():
                    return
                try:
                    ok = auth.change_password(
                        str(body.get("old_password", "")), str(body.get("new_password", ""))
                    )
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, 400)
                    return
                if not ok:
                    self._send_json({"error": "原密码错误"}, 401)
                    return
                storage.log_audit("password_change", "setting", 0, "", {})
                token = auth.create_session()
                self._send_json({"ok": True}, 200, {"Set-Cookie": self._cookie(token)})
                return

            if path.startswith("/api/auth/totp/"):
                if not self._require_auth():
                    return
                try:
                    if path == "/api/auth/totp/status":
                        self._send_json(auth.totp_status())
                    elif path == "/api/auth/totp/setup":
                        result = auth.totp_begin_setup()
                        storage.log_audit("totp_setup", "setting", 0, "", {})
                        self._send_json(result)
                    elif path == "/api/auth/totp/cancel":
                        auth.totp_cancel_setup()
                        self._send_json({"ok": True})
                    elif path == "/api/auth/totp/enable":
                        codes = auth.totp_enable(str(body.get("code", "")))
                        storage.log_audit("totp_enable", "setting", 0, "", {})
                        self._send_json({"ok": True, "recovery_codes": codes})
                    elif path == "/api/auth/totp/disable":
                        auth.totp_disable(str(body.get("password", "")),
                                          str(body.get("code", "")))
                        storage.log_audit("totp_disable", "setting", 0, "", {})
                        self._send_json({"ok": True})
                    elif path == "/api/auth/totp/recovery":
                        codes = auth.totp_regenerate_recovery(
                            str(body.get("password", "")), str(body.get("code", "")))
                        storage.log_audit("totp_recovery", "setting", 0,
                                          "", {"count": len(codes)})
                        self._send_json({"ok": True, "recovery_codes": codes})
                    else:
                        self._send_json({"error": "not found"}, 404)
                except PermissionError as exc:
                    self._send_json({"error": str(exc)}, 401)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            # Passkey 登录 begin/finish 无需会话；注册与管理需要已登录
            if path in ("/api/auth/passkey/login/begin", "/api/auth/passkey/login/finish"):
                try:
                    rp_id, origin = self._webauthn_context()
                    if path.endswith("/begin"):
                        result = auth.passkey_begin_login()
                        result["publicKey"]["rpId"] = rp_id
                        self._send_json(result)
                    else:
                        result = auth.passkey_finish_login(
                            body, rp_id, origin, self._client_ip())
                        if result.get("ok"):
                            token = auth.create_session()
                            self._send_json({"ok": True}, 200,
                                            {"Set-Cookie": self._cookie(token)})
                        elif result.get("locked"):
                            self._send_json({"error": "尝试次数过多，请稍后再试",
                                             "retry_after": result.get("retry_after", 0)}, 429)
                        else:
                            self._send_json({"error": result.get("error", "Passkey 验证失败"),
                                             "remaining": result.get("remaining", 0)}, 401)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, 400)
                return
            if path == "/api/auth/passkey/status":
                if not self._require_auth():
                    return
                self._send_json({"credentials": auth.passkey_list()})
                return
            if path in ("/api/auth/passkey/register/begin", "/api/auth/passkey/register/finish",
                        "/api/auth/passkey/delete"):
                if not self._require_auth():
                    return
                try:
                    rp_id, origin = self._webauthn_context()
                    if path.endswith("/begin"):
                        self._send_json(auth.passkey_begin_register(rp_id))
                    elif path.endswith("/finish"):
                        result = auth.passkey_finish_register(
                            body, rp_id, origin,
                            str(body.get("password", "")), str(body.get("name") or ""))
                        storage.log_audit("passkey_register", "setting", 0, "", {})
                        self._send_json(result)
                    else:
                        ok = auth.passkey_delete(str(body.get("id", "")),
                                                 str(body.get("password", "")))
                        if not ok:
                            self._send_json({"error": "未找到该 Passkey"}, 404)
                            return
                        storage.log_audit("passkey_delete", "setting", 0, "", {})
                        self._send_json({"ok": True})
                except PermissionError as exc:
                    self._send_json({"error": str(exc)}, 401)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if not self._require_auth():
                return
            if path == "/api/domains":
                item = storage.create_domain(body)
                storage.log_audit("domain_create", "domain", int(item.get("id") or 0),
                                  item.get("domain", ""), {
                                      "registrar": item.get("registrar", ""),
                                      "group_name": item.get("group_name", ""),
                                  })
                self._send_json({"item": item}, 201)
            elif path == "/api/domains/import":
                text = importer.decode_csv(str(body.get("content", "")), str(body.get("content_b64", "")))
                rows, errors = importer.parse_csv(text)
                created = 0
                new_ids: List[int] = []
                for row in rows:
                    existed = storage.get_domain_by_name(row["domain"])
                    item = storage.upsert_domain(row)
                    created += 1
                    if not existed and item.get("id"):
                        new_ids.append(int(item["id"]))
                auto_checked = 0
                for domain_id in new_ids[:10]:
                    try:
                        scheduler.run_checks(config.load_config(), domain_id)
                        auto_checked += 1
                    except Exception:
                        pass
                storage.log_audit("import", "domain", 0, "", {
                    "parsed": len(rows), "imported": created,
                    "auto_checked": auto_checked, "errors": len(errors),
                })
                self._send_json({
                    "parsed": len(rows), "imported": created,
                    "auto_checked": auto_checked, "errors": errors,
                })
            elif path == "/api/config":
                current = config.load_config()
                merged = config.merge_config_update(current, body)
                storage.log_audit("config_update", "setting", 0, "", {
                    "keys": sorted(str(k) for k in body.keys()),
                })
                self._send_json({"config": config.public_config(config.save_config(merged))})
            elif path == "/api/fx/refresh":
                cfg = config.load_config()
                result = fx.refresh(cfg)
                storage.log_audit("fx_refresh", "setting", 0, "", {
                    "ok": result["ok"], "source": (result.get("cache") or {}).get("source", ""),
                })
                self._send_json({**result, "status": fx.status(cfg)}, 200 if result["ok"] else 502)
            elif path == "/api/check":
                domain_id = body.get("id")
                result = scheduler.run_checks(
                    config.load_config(), int(domain_id) if domain_id not in (None, "", 0) else None
                )
                self._send_json(result)
            elif path == "/api/registrars/sync":
                result = registrars.sync_all(config.load_config())
                imported = 0
                for row in result["imported"]:
                    try:
                        storage.upsert_domain(row)
                        imported += 1
                    except Exception as exc:
                        result["errors"].append({"adapter": "import", "error": str(exc)})
                storage.log_audit("registrar_sync", "setting", 0, "", {
                    "imported": imported, "errors": len(result["errors"]),
                })
                self._send_json({"imported": imported, "errors": result["errors"]})
            elif path == "/api/notify/test":
                results = notifiers.dispatch(
                    config.load_config(),
                    "【测试通知】域名管理系统",
                    "这是一条来自本地域名管理系统的测试消息。\n" + config.local_now_str(),
                    reason="test", domain="", domain_id=None,
                )
                self._send_json({"results": results})
            elif path == "/api/domains/batch":
                ids = body.get("ids")
                patch = body.get("patch")
                if not isinstance(ids, list) or not isinstance(patch, dict):
                    self._send_json({"error": "批量参数无效"}, 400)
                    return
                count = storage.batch_update_domains(ids, patch)
                storage.log_audit("batch_update", "domain", 0, "", {
                    "count": count, "ids": ids[:50],
                    "fields": sorted(str(k) for k in patch.keys()),
                })
                self._send_json({"updated": count})
            elif path == "/api/domains/batch-delete":
                ids = body.get("ids")
                if not isinstance(ids, list):
                    self._send_json({"error": "批量参数无效"}, 400)
                    return
                names = storage.batch_delete_domains(ids)
                storage.log_audit("batch_delete", "domain", 0, "", {
                    "count": len(names), "domains": names[:50],
                })
                self._send_json({"deleted": len(names), "domains": names})
            elif path == "/api/backup/restore":
                payload = body.get("data")
                saved_config = body.get("config")
                if not isinstance(payload, dict) or not isinstance(saved_config, dict):
                    self._send_json({"error": "备份文件缺少 data 或 config"}, 400)
                    return
                counts = storage.restore_all(payload)
                config.save_config(saved_config)
                storage.log_audit("backup_restore", "system", 0, "", {"counts": counts})
                self._send_json({"ok": True, "counts": counts})
            else:
                self._send_json({"error": "not found"}, 404)
        except Exception as exc:
            print(f"[内部错误] POST {path}: {exc!r}", flush=True)
            self._send_json({"error": "操作失败，请稍后重试"}, 400)

    def do_PUT(self) -> None:
        if not self._check_origin() or not self._require_auth():
            return
        parsed = urlparse(self.path)
        match = re.match(r"^/api/domains/(\d+)$", parsed.path)
        if not match:
            self._send_json({"error": "not found"}, 404)
            return
        try:
            domain_id = int(match.group(1))
            payload = self._read_json()
            old = storage.get_domain(domain_id) or {}
            item = storage.update_domain(domain_id, payload)
            if not item:
                self._send_json({"error": "域名不存在"}, 404)
                return
            changed = {}
            for key, value in payload.items():
                if key in old and str(old.get(key)) != str(item.get(key)):
                    changed[str(key)] = {"old": old.get(key), "new": item.get(key)}
            storage.log_audit("domain_update", "domain", domain_id, item.get("domain", ""), changed)
            self._send_json({"item": item})
        except Exception as exc:
            print(f"[内部错误] PUT {parsed.path}: {exc!r}", flush=True)
            self._send_json({"error": "操作失败，请稍后重试"}, 400)

    def do_DELETE(self) -> None:
        if not self._check_origin() or not self._require_auth():
            return
        match = re.match(r"^/api/domains/(\d+)$", urlparse(self.path).path)
        if not match:
            self._send_json({"error": "not found"}, 404)
            return
        domain_id = int(match.group(1))
        existing = storage.get_domain(domain_id)
        ok = storage.delete_domain(domain_id)
        if ok:
            storage.delete_changes_for_domain(domain_id)
            storage.log_audit("domain_delete", "domain", domain_id,
                              existing.get("domain", "") if existing else "")
        self._send_json({"deleted": ok})


def main() -> None:
    storage.init_db()
    config.load_config()
    scheduler.start_scheduler()
    port = int(os.environ.get("PORT", "8765"))
    host = os.environ.get("HOST", "127.0.0.1")
    server = ThreadingHTTPServer((host, port), Handler)
    shown_host = "127.0.0.1" if host == "0.0.0.0" else host
    print(f"域名管理系统已启动：http://{shown_host}:{port}", flush=True)
    if not auth.is_configured():
        token = auth.ensure_setup_token()
        print("=" * 56, flush=True)
        print(f"首次设置密码需要令牌：{token}", flush=True)
        print("（docker logs domain-manager 可查看；请勿泄露给他人）", flush=True)
        print("=" * 56, flush=True)
    else:
        print("后台检查线程已启动。按 Ctrl+C 停止。", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        scheduler.get_scheduler().stop() if scheduler.get_scheduler() else None
        server.server_close()


if __name__ == "__main__":
    main()
