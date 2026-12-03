"""登录认证：PBKDF2 加盐哈希 + HttpOnly cookie session + TOTP + Passkey。无第三方依赖。

凭证保存在 data/auth.json（权限 600），首次访问引导设置密码；
session 用随机 token，存于内存并落盘（重启后仍有效，过期自动清理）。
TOTP 按 RFC 6238 实现（HMAC-SHA1 / 30 秒 / 6 位），恢复码只存哈希。
Passkey 按 WebAuthn 实现（ES256/RS256），只存公钥不存私钥；
挑战值内存态、一次性、限时，注册需密码复核，登录校验签名与来源。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import struct
import tempfile
import threading
import time
from typing import Any, Dict, Optional, Tuple
from urllib.parse import quote

import qrcode
import webauthn

from config import DATA_DIR

AUTH_PATH = os.path.join(DATA_DIR, "auth.json")
SETUP_TOKEN_PATH = os.path.join(DATA_DIR, "setup_token")
COOKIE_NAME = "dm_session"
ITERATIONS = 180_000
SESSION_TTL = 7 * 24 * 3600  # 7 天

# 登录限流：同一 IP 连续失败达到阈值后锁定一段时间（内存态，重启清零）
MAX_LOGIN_ATTEMPTS = 5
LOGIN_LOCK_SECONDS = 15 * 60
_lock = threading.RLock()
_last_load_error = ""
_login_attempts: Dict[str, Dict[str, float]] = {}
# Passkey 挑战值：token -> {value, kind, expires, user_verified}
_passkey_challenges: Dict[str, Dict[str, Any]] = {}

# TOTP：30 秒时间窗、6 位动态码，校验时容忍前后各一个时间窗
TOTP_PERIOD = 30
TOTP_DIGITS = 6
TOTP_WINDOW = 1
TOTP_SECRET_BYTES = 20
RECOVERY_CODE_COUNT = 8
_B32_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"

# Passkey：挑战值一次性、5 分钟有效、最多保留少量待处理项
PASSKEY_CHALLENGE_TTL = 300
_MAX_PASSKEY_CHALLENGES = 32

_DEFAULT: Dict[str, Any] = {
    "password_hash": "", "salt": "", "sessions": {},
    "totp_enabled": False, "totp_secret": "", "totp_pending_secret": "",
    "totp_recovery": [], "passkey_credentials": [],
}


def _load() -> Dict[str, Any]:
    global _last_load_error
    if not os.path.exists(AUTH_PATH):
        _last_load_error = ""
        return dict(_DEFAULT, sessions={})
    try:
        with open(AUTH_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        out = dict(_DEFAULT)
        out.update(data if isinstance(data, dict) else {})
        out["sessions"] = data.get("sessions") or {}
        recovery = out.get("totp_recovery")
        out["totp_recovery"] = list(recovery) if isinstance(recovery, list) else []
        out["totp_enabled"] = bool(out.get("totp_enabled"))
        creds = out.get("passkey_credentials")
        out["passkey_credentials"] = [c for c in creds if isinstance(c, dict)] if isinstance(creds, list) else []
        _last_load_error = ""
        return out
    except Exception as exc:
        # 不能静默退化成"未配置"：那会让前端显示首次设置页并可能覆盖原凭证。
        _last_load_error = repr(exc)
        print(f"[认证] 读取 auth.json 失败：{exc!r}；请检查 data/ 目录权限（容器内 UID 10001）", flush=True)
        return dict(_DEFAULT, sessions={}, passkey_credentials=[])


def load_error() -> str:
    """最近一次读取认证数据的错误；空字符串表示正常。"""
    return _last_load_error


def _save(data: Dict[str, Any]) -> None:
    with _lock:
        sessions = data.get("sessions") or {}
        now = time.time()
        data["sessions"] = {k: v for k, v in sessions.items() if v > now}
        fd, tmp = tempfile.mkstemp(dir=DATA_DIR, prefix=".auth-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, AUTH_PATH)
            try:
                os.chmod(AUTH_PATH, 0o600)
            except OSError:
                pass
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass


def _digest(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), ITERATIONS
    ).hex()


# ---------- TOTP（RFC 6238，纯标准库） ----------

def _b32encode(raw: bytes) -> str:
    return base64.b32encode(raw).decode("ascii").rstrip("=")


def _b32decode(text: str) -> bytes:
    cleaned = "".join(ch for ch in str(text).upper() if ch in _B32_ALPHABET)
    if not cleaned:
        raise ValueError("密钥为空")
    return base64.b32decode(cleaned + "=" * ((8 - len(cleaned) % 8) % 8))


def _totp_at(secret: bytes, counter: int) -> str:
    mac = hmac.new(secret, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    binary = struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10 ** TOTP_DIGITS)).zfill(TOTP_DIGITS)


def _normalize_otp(code: Any) -> str:
    return re.sub(r"\D", "", str(code or ""))


def _verify_totp(secret_b32: str, code: Any) -> bool:
    value = _normalize_otp(code)
    if len(value) != TOTP_DIGITS:
        return False
    try:
        secret = _b32decode(secret_b32)
    except Exception:
        return False
    counter = int(time.time() // TOTP_PERIOD)
    for delta in range(-TOTP_WINDOW, TOTP_WINDOW + 1):
        if hmac.compare_digest(_totp_at(secret, counter + delta), value):
            return True
    return False


def _new_recovery_codes() -> list[str]:
    codes = []
    for _ in range(RECOVERY_CODE_COUNT):
        raw = _b32encode(secrets.token_bytes(6))[:10]
        codes.append(f"{raw[:5]}-{raw[5:]}")
    return codes


def _recovery_key(code: Any) -> str:
    normalized = re.sub(r"[^A-Za-z0-9]", "", str(code or "")).upper()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _check_second_factor(data: Dict[str, Any], code: Any) -> Tuple[bool, bool]:
    """校验 TOTP 或恢复码。返回 (是否通过, 是否用掉恢复码)。调用方需持有 _lock。"""
    raw = str(code or "").strip()
    if not raw:
        return False, False
    if data.get("totp_enabled") and data.get("totp_secret"):
        if _verify_totp(data["totp_secret"], raw):
            return True, False
    normalized = re.sub(r"[^A-Za-z0-9]", "", raw).upper()
    if normalized and data.get("totp_recovery"):
        key = _recovery_key(normalized)
        for index, stored in enumerate(data["totp_recovery"]):
            if isinstance(stored, str) and hmac.compare_digest(key, stored):
                data["totp_recovery"].pop(index)
                _save(data)
                return True, True
    return False, False


def is_configured() -> bool:
    data = _load()
    return bool(data.get("password_hash"))


def ensure_setup_token() -> str:
    """生成并持久化首设令牌（仅在未设置密码时）。返回令牌明文。

    令牌写入 data/setup_token（权限 600）；设置密码成功后删除。
    环境变量 SETUP_TOKEN 可自定义，便于自动化部署。
    """
    with _lock:
        env_token = os.environ.get("SETUP_TOKEN", "").strip()
        if env_token:
            token = env_token
        elif os.path.exists(SETUP_TOKEN_PATH):
            with open(SETUP_TOKEN_PATH, "r", encoding="utf-8") as f:
                token = f.read().strip()
            if token:
                return token
            token = secrets.token_urlsafe(18)
        else:
            token = secrets.token_urlsafe(18)
        fd, tmp = tempfile.mkstemp(dir=DATA_DIR, prefix=".setup-", suffix=".token")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(token)
            os.replace(tmp, SETUP_TOKEN_PATH)
            try:
                os.chmod(SETUP_TOKEN_PATH, 0o600)
            except OSError:
                pass
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
        return token


def setup(password: str, token: str = "") -> bool:
    """首次设置密码；已设置或令牌错误则拒绝。"""
    with _lock:
        data = _load()
        if data.get("password_hash"):
            return False
        expected = os.environ.get("SETUP_TOKEN", "").strip()
        if not expected and os.path.exists(SETUP_TOKEN_PATH):
            with open(SETUP_TOKEN_PATH, "r", encoding="utf-8") as f:
                expected = f.read().strip()
        if not expected or not hmac.compare_digest(token, expected):
            raise PermissionError("需要有效的首设令牌")
        if len(password) < 8:
            raise ValueError("密码至少需要 8 位")
        salt = secrets.token_hex(16)
        data["salt"] = salt
        data["password_hash"] = _digest(password, salt)
        data["sessions"] = {}
        data["totp_enabled"] = False
        data["totp_secret"] = ""
        data["totp_pending_secret"] = ""
        data["totp_recovery"] = []
        _save(data)
        try:
            os.unlink(SETUP_TOKEN_PATH)
        except OSError:
            pass
        return True


def verify(password: str) -> bool:
    data = _load()
    stored = data.get("password_hash") or ""
    salt = data.get("salt") or ""
    if not stored or not salt:
        return False
    return hmac.compare_digest(_digest(password, salt), stored)


def login_status(ip: str) -> Dict[str, Any]:
    """返回该 IP 的锁定状态。"""
    with _lock:
        rec = _login_attempts.get(ip)
        if not rec:
            return {"locked": False, "remaining": MAX_LOGIN_ATTEMPTS}
        locked_until = rec.get("locked_until", 0)
        now = time.time()
        if locked_until > now:
            return {"locked": True, "retry_after": int(locked_until - now)}
        if locked_until and locked_until <= now:
            _login_attempts.pop(ip, None)
            return {"locked": False, "remaining": MAX_LOGIN_ATTEMPTS}
        return {"locked": False, "remaining": max(0, MAX_LOGIN_ATTEMPTS - int(rec.get("failures", 0)))}


def _record_failure(ip: str) -> Dict[str, Any]:
    rec = _login_attempts.setdefault(ip, {"failures": 0, "locked_until": 0})
    rec["failures"] = int(rec.get("failures", 0)) + 1
    if rec["failures"] >= MAX_LOGIN_ATTEMPTS:
        rec["locked_until"] = time.time() + LOGIN_LOCK_SECONDS
        return {"ok": False, "locked": True, "retry_after": LOGIN_LOCK_SECONDS,
                "remaining": 0}
    return {"ok": False, "remaining": max(0, MAX_LOGIN_ATTEMPTS - rec["failures"])}


def login_verify(ip: str, password: str, code: str = "") -> Dict[str, Any]:
    """带限流的登录校验；启用 TOTP 时密码正确后仍需第二因子。

    返回 ok / locked / need_code / remaining / retry_after / used_recovery。
    验证码留空不算一次失败（只提示补填）；填错则计入限流。
    """
    with _lock:
        status = login_status(ip)
        if status["locked"]:
            return {"ok": False, "locked": True, "retry_after": status["retry_after"]}
        if not verify(password):
            return _record_failure(ip)
        used_recovery = False
        data = _load()
        if data.get("totp_enabled"):
            if not str(code or "").strip():
                return {"ok": False, "need_code": True}
            factor_ok, used_recovery = _check_second_factor(data, code)
            if not factor_ok:
                return _record_failure(ip)
        _login_attempts.pop(ip, None)
        return {"ok": True, "used_recovery": used_recovery}


# ---------- TOTP 管理（均需已登录会话） ----------

def totp_status() -> Dict[str, Any]:
    data = _load()
    pending = data.get("totp_pending_secret") or ""
    active = pending and not data.get("totp_enabled")
    label = quote("Domain Manager:admin", safe="")
    uri = ""
    if active:
        uri = (f"otpauth://totp/{label}?secret={pending}"
               f"&issuer={quote('Domain Manager', safe='')}"
               f"&algorithm=SHA1&digits=6&period=30")
    return {
        "enabled": bool(data.get("totp_enabled")),
        "has_pending": bool(pending),
        "pending_secret": pending if active else "",
        "pending_uri": uri,
        "pending_qr": qrcode.to_svg(uri, box_size=5, border=3) if active else "",
        "recovery_left": len(data.get("totp_recovery") or []),
    }


def totp_begin_setup() -> Dict[str, Any]:
    with _lock:
        data = _load()
        if data.get("totp_enabled"):
            raise ValueError("两步验证已启用")
        secret = _b32encode(secrets.token_bytes(TOTP_SECRET_BYTES))
        data["totp_pending_secret"] = secret
        _save(data)
        label = quote("Domain Manager:admin", safe="")
        uri = (f"otpauth://totp/{label}?secret={secret}"
               f"&issuer={quote('Domain Manager', safe='')}"
               f"&algorithm=SHA1&digits=6&period=30")
        return {"secret": secret, "uri": uri,
                "qr": qrcode.to_svg(uri, box_size=5, border=3)}


def totp_cancel_setup() -> None:
    with _lock:
        data = _load()
        data["totp_pending_secret"] = ""
        _save(data)


def totp_enable(code: str) -> list[str]:
    with _lock:
        data = _load()
        if data.get("totp_enabled"):
            raise ValueError("两步验证已启用")
        pending = data.get("totp_pending_secret") or ""
        if not pending:
            raise ValueError("请先开始设置")
        if not _verify_totp(pending, code):
            raise ValueError("验证码不正确，请核对设备时间后重试")
        codes = _new_recovery_codes()
        data["totp_secret"] = pending
        data["totp_pending_secret"] = ""
        data["totp_enabled"] = True
        data["totp_recovery"] = [_recovery_key(c) for c in codes]
        _save(data)
        return codes


def _require_owner(data: Dict[str, Any], password: str, code: str) -> None:
    if not verify(password):
        raise PermissionError("访问密码错误")
    ok, _ = _check_second_factor(data, code)
    if not ok:
        raise ValueError("验证码或恢复码不正确")


def totp_disable(password: str, code: str) -> None:
    with _lock:
        data = _load()
        if not data.get("totp_enabled"):
            raise ValueError("两步验证未启用")
        _require_owner(data, password, code)
        data["totp_enabled"] = False
        data["totp_secret"] = ""
        data["totp_pending_secret"] = ""
        data["totp_recovery"] = []
        _save(data)


def totp_regenerate_recovery(password: str, code: str) -> list[str]:
    with _lock:
        data = _load()
        if not data.get("totp_enabled"):
            raise ValueError("两步验证未启用")
        _require_owner(data, password, code)
        codes = _new_recovery_codes()
        data["totp_recovery"] = [_recovery_key(c) for c in codes]
        _save(data)
        return codes


def change_password(old: str, new: str) -> bool:
    with _lock:
        if not verify(old):
            return False
        if len(new) < 8:
            raise ValueError("新密码至少需要 8 位")
        data = _load()
        salt = secrets.token_hex(16)
        data["salt"] = salt
        data["password_hash"] = _digest(new, salt)
        data["sessions"] = {}  # 改密后让所有会话失效
        _save(data)
        return True


def create_session() -> str:
    with _lock:
        data = _load()
        token = secrets.token_urlsafe(32)
        data.setdefault("sessions", {})[token] = time.time() + SESSION_TTL
        _save(data)
        return token


def valid_session(token: Optional[str]) -> bool:
    if not token:
        return False
    with _lock:
        data = _load()
        expiry = (data.get("sessions") or {}).get(token)
        if not expiry:
            return False
        if expiry <= time.time():
            data["sessions"].pop(token, None)
            _save(data)
            return False
        return True


def destroy_session(token: Optional[str]) -> None:
    if not token:
        return
    with _lock:
        data = _load()
        data.get("sessions", {}).pop(token, None)
        _save(data)


def parse_cookie(header: Optional[str]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    if not header:
        return out
    for part in header.split(";"):
        if "=" in part:
            key, value = part.strip().split("=", 1)
            out[key] = value
    return out


# ---------- Passkey / WebAuthn（纯标准库） ----------

def _cleanup_challenges() -> None:
    now = time.time()
    expired = [k for k, rec in _passkey_challenges.items() if rec.get("expires", 0) <= now]
    for key in expired:
        _passkey_challenges.pop(key, None)
    while len(_passkey_challenges) > _MAX_PASSKEY_CHALLENGES:
        oldest = min(_passkey_challenges, key=lambda k: _passkey_challenges[k].get("expires", 0))
        _passkey_challenges.pop(oldest, None)


def _new_challenge(kind: str) -> Tuple[str, str]:
    """返回 (challenge_token, challenge_value_b64url)。"""
    with _lock:
        _cleanup_challenges()
        token = secrets.token_urlsafe(24)
        value = webauthn.b64url_encode(secrets.token_bytes(32))
        _passkey_challenges[token] = {
            "value": value, "kind": kind,
            "expires": time.time() + PASSKEY_CHALLENGE_TTL,
        }
        return token, value


def _consume_challenge(token: str, kind: str) -> str:
    with _lock:
        _cleanup_challenges()
        rec = _passkey_challenges.pop(token, None)
        if not rec or rec.get("kind") != kind or rec.get("expires", 0) <= time.time():
            raise ValueError("Passkey 挑战值已失效，请重试")
        return str(rec["value"])


def passkey_public_status() -> Dict[str, Any]:
    """登录页用：是否有可用凭据（不暴露公钥与凭据 ID）。"""
    data = _load()
    creds = data.get("passkey_credentials") or []
    return {"available": bool(creds), "count": len(creds)}


def passkey_begin_register(rp_id: str) -> Dict[str, Any]:
    """开始注册：返回 WebAuthn create() 的 publicKey 选项。需已登录（由服务端保证）。"""
    token, challenge = _new_challenge("register")
    return {
        "challenge_token": token,
        "publicKey": {
            "challenge": challenge,
            "rp": {"name": "Domain Manager", "id": rp_id},
            "user": {
                "id": webauthn.b64url_encode(secrets.token_bytes(16)),
                "name": "admin",
                "displayName": "Domain Manager",
            },
            "pubKeyCredParams": [
                {"type": "public-key", "alg": webauthn.COSE_ALG_ES256},
                {"type": "public-key", "alg": webauthn.COSE_ALG_RS256},
            ],
            "authenticatorSelection": {
                "authenticatorAttachment": "platform",
                "residentKey": "preferred",
                "userVerification": "preferred",
            },
            "timeout": 60000,
            "attestation": "none",
        },
    }


def passkey_finish_register(payload: Dict[str, Any], rp_id: str, origin: str,
                            password: str, name: str = "") -> Dict[str, Any]:
    """完成注册：校验并保存公钥。密码复核防止已登录会话被劫持后私加凭据。"""
    with _lock:
        if not verify(password):
            raise PermissionError("访问密码错误，无法注册 Passkey")
        token = str(payload.get("challenge_token") or "")
        expected = _consume_challenge(token, "register")
        client_b64 = str(payload.get("clientDataJSON") or "")
        att_b64 = str(payload.get("attestationObject") or "")
        if not client_b64 or not att_b64:
            raise ValueError("缺少 WebAuthn 响应数据")
        client = webauthn.decode_client_data(client_b64)
        webauthn.check_client_data(client, "webauthn.create", expected, origin)
        _obj, auth_data, cose, att_stmt = webauthn.decode_attestation_object(att_b64)
        if not webauthn.verify_rp_id(auth_data, rp_id):
            raise ValueError("RP ID 校验失败")
        if not (auth_data[32] & webauthn.FLAG_UP):
            raise ValueError("需要用户确认（User Presence）")
        if cose is None:
            raise ValueError("未找到可用的公钥，请换一个认证器重试")
        if not webauthn.verify_attestation(
            att_stmt, str(_obj.get("fmt") or "none"),
            webauthn.signature_base(auth_data, client_b64), cose
        ):
            raise ValueError("Attestation 校验失败")
        raw_id = str(payload.get("id") or "")
        if not raw_id:
            raise ValueError("凭据 ID 缺失")
        data = _load()
        creds = data.setdefault("passkey_credentials", [])
        if any(c.get("id") == raw_id for c in creds):
            raise ValueError("该 Passkey 已注册过")
        sign_count = int.from_bytes(auth_data[33:37], "big") if len(auth_data) >= 37 else 0
        creds.append({
            "id": raw_id,
            "public_key": cose,
            "name": (name or "我的 Passkey").strip()[:60],
            "created_at": time.time(),
            "last_used_at": 0,
            "sign_count": sign_count,
        })
        _save(data)
        return {"ok": True, "credentials": _passkey_public(creds)}


def passkey_begin_login() -> Dict[str, Any]:
    """开始登录：返回 WebAuthn get() 选项，带上已注册凭据 ID 作为允许列表。"""
    token, challenge = _new_challenge("login")
    data = _load()
    creds = data.get("passkey_credentials") or []
    return {
        "challenge_token": token,
        "publicKey": {
            "challenge": challenge,
            "rpId": "",  # 由服务端注入，前端不得覆盖
            "allowCredentials": [
                {"type": "public-key", "id": c["id"],
                 "transports": c.get("transports", ["internal", "usb", "nfc", "ble"])}
                for c in creds
            ],
            "userVerification": "preferred",
            "timeout": 60000,
        },
    }


def passkey_finish_login(payload: Dict[str, Any], rp_id: str, origin: str,
                         ip: str = "unknown") -> Dict[str, Any]:
    """完成登录：验签通过后建立会话。成功才消费挑战值，失败也不放行重放。"""
    ip = ip or "unknown"
    with _lock:
        status = login_status(ip)
        if status.get("locked"):
            return {"ok": False, "locked": True, "retry_after": status.get("retry_after", 0)}
        token = str(payload.get("challenge_token") or "")
        expected = _consume_challenge(token, "login")
        try:
            client_b64 = str(payload.get("clientDataJSON") or "")
            auth_b64 = str(payload.get("authenticatorData") or "")
            sig_b64 = str(payload.get("signature") or "")
            raw_id = str(payload.get("id") or "")
            if not all([client_b64, auth_b64, sig_b64, raw_id]):
                raise ValueError("缺少 WebAuthn 响应数据")
            client = webauthn.decode_client_data(client_b64)
            webauthn.check_client_data(client, "webauthn.get", expected, origin)
            auth_data, sign_count, flags, _ = webauthn.parse_authenticator_data(auth_b64)
            if not webauthn.verify_rp_id(auth_data, rp_id):
                raise ValueError("RP ID 校验失败")
            if not (flags & webauthn.FLAG_UP):
                raise ValueError("需要用户确认（User Presence）")
            data = _load()
            creds = data.get("passkey_credentials") or []
            cred = next((c for c in creds if c.get("id") == raw_id), None)
            if not cred:
                raise ValueError("未知 Passkey 凭据")
            message = webauthn.signature_base(auth_data, client_b64)
            signature = webauthn._b64url_decode(sig_b64)
            if not webauthn.verify_signature(cred.get("public_key") or {}, signature, message):
                raise ValueError("Passkey 签名验证失败")
            # 签名计数：认证器返回且大于已存值时更新；倒退视为可疑克隆
            stored = int(cred.get("sign_count") or 0)
            if sign_count and stored and sign_count <= stored:
                raise ValueError("Passkey 签名计数异常，可能已被克隆")
            if sign_count > stored:
                cred["sign_count"] = sign_count
            cred["last_used_at"] = time.time()
            _save(data)
            _login_attempts.pop(ip, None)
            return {"ok": True}
        except Exception as exc:
            _record_failure(ip)
            return {"ok": False, "error": str(exc),
                    "remaining": login_status(ip).get("remaining", 0)}


def _passkey_public(creds: list) -> list:
    return [{
        "id": c.get("id", ""),
        "name": c.get("name", ""),
        "created_at": c.get("created_at", 0),
        "last_used_at": c.get("last_used_at", 0),
    } for c in creds]


def passkey_list() -> list:
    return _passkey_public(_load().get("passkey_credentials") or [])


def passkey_delete(cred_id: str, password: str) -> bool:
    with _lock:
        if not verify(password):
            raise PermissionError("访问密码错误，无法删除 Passkey")
        data = _load()
        creds = data.get("passkey_credentials") or []
        remaining = [c for c in creds if c.get("id") != cred_id]
        if len(remaining) == len(creds):
            return False
        data["passkey_credentials"] = remaining
        _save(data)
        return True
