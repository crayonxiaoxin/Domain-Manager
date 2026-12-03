"""本地配置读写：无第三方依赖，密钥保存在 data/config.json（权限 600）。"""
from __future__ import annotations

import copy
import datetime as dt
import json
import os
import re
import tempfile
import threading
from typing import Any, Dict, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DB_PATH = os.path.join(DATA_DIR, "domains.db")

os.makedirs(DATA_DIR, exist_ok=True)

DEFAULT_TIMEZONE = "+08:00"

DEFAULT_CONFIG: Dict[str, Any] = {
    "timezone": DEFAULT_TIMEZONE,
    "warning_days": [30, 15, 7, 3, 1],
    "ssl_warning_days": 30,
    "check_interval_hours": 6,
    "notify_on_check": True,
    "change_alerts_enabled": True,
    "email": {
        "enabled": False,
        "smtp_host": "",
        "smtp_port": 587,
        "use_tls": True,
        "username": "",
        "password": "",
        "from_addr": "",
        "to_addrs": "",
    },
    "telegram": {
        "enabled": False,
        "bot_token": "",
        "chat_id": "",
    },
    "webhook": {
        "enabled": False,
        "url": "",
        "method": "POST",
    },
    "registrars": {
        "cloudflare": {"enabled": False, "api_token": ""},
        "dnshe": {"enabled": False, "api_key": "", "api_secret": ""},
    },
    "advanced": {
        "whois_enabled": True,
        "ssl_enabled": True,
        "dns_enabled": True,
    },
    "fx": {
        "base_currency": "CNY",
        "auto_convert": False,
        "manual_rates": {},
    },
}

_lock = threading.RLock()


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config() -> Dict[str, Any]:
    with _lock:
        if not os.path.exists(CONFIG_PATH):
            # data/ 暂时不可写时不要抛 500；用默认配置继续提供只读路由。
            try:
                save_config(DEFAULT_CONFIG)
            except OSError:
                pass
            return copy.deepcopy(DEFAULT_CONFIG)
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            merged = _deep_merge(DEFAULT_CONFIG, data)
            _normalize_cfg(merged)
            return merged
        except Exception:
            return copy.deepcopy(DEFAULT_CONFIG)


def _force_collectors_on(cfg: Dict[str, Any]) -> None:
    """采集开关固定全开，避免误关或手改配置导致“检查”只更新时间戳。"""
    advanced = cfg.setdefault("advanced", {})
    for key in ("whois_enabled", "ssl_enabled", "dns_enabled"):
        advanced[key] = True


def normalize_timezone(value: Any) -> str:
    """把偏移量规范成 +HH:MM，非法值回落到默认 UTC+8。"""
    if isinstance(value, str):
        match = re.fullmatch(r"([+-])(\d{1,2}):(\d{2})", value.strip())
        if match:
            sign = 1 if match.group(1) == "+" else -1
            total = sign * (int(match.group(2)) * 60 + int(match.group(3)))
            if abs(total) <= 14 * 60:
                return f"{'-' if total < 0 else '+'}{abs(total) // 60:02d}:{abs(total) % 60:02d}"
    return DEFAULT_TIMEZONE


def tzinfo(cfg: Optional[Dict[str, Any]] = None) -> dt.timezone:
    value = normalize_timezone((cfg if cfg is not None else load_config()).get("timezone"))
    sign = 1 if value[0] == "+" else -1
    hours, minutes = value[1:].split(":")
    return dt.timezone(sign * dt.timedelta(hours=int(hours), minutes=int(minutes)))


def now_utc_str() -> str:
    """数据库统一使用 UTC 的朴素字符串，与 SQLite CURRENT_TIMESTAMP 一致。"""
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def local_today(cfg: Optional[Dict[str, Any]] = None) -> dt.date:
    """按用户所选时区计算“今天”，用于到期天数判定。"""
    return dt.datetime.now(tzinfo(cfg)).date()


def local_now_str(cfg: Optional[Dict[str, Any]] = None) -> str:
    """带偏移的本地时间，用于健康检查和通知正文。"""
    return dt.datetime.now(tzinfo(cfg)).isoformat(timespec="seconds")


def _normalize_cfg(cfg: Dict[str, Any]) -> None:
    _force_collectors_on(cfg)
    cfg["timezone"] = normalize_timezone(cfg.get("timezone"))
    fx_cfg = cfg.setdefault("fx", {})
    base = "".join(ch for ch in str(fx_cfg.get("base_currency") or "").upper() if ch.isalpha())[:8]
    fx_cfg["base_currency"] = base or "CNY"
    fx_cfg["auto_convert"] = bool(fx_cfg.get("auto_convert"))
    manual = fx_cfg.get("manual_rates")
    clean: Dict[str, float] = {}
    if isinstance(manual, dict):
        for key, value in manual.items():
            pair = str(key or "").strip().upper()
            if not re.fullmatch(r"[A-Z]{3,8}_[A-Z]{3,8}", pair):
                continue
            if not pair.endswith("_" + fx_cfg["base_currency"]):
                continue
            try:
                rate = float(value)
            except (TypeError, ValueError):
                continue
            if rate > 0:
                clean[pair] = rate
    fx_cfg["manual_rates"] = clean


def save_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    merged = _deep_merge(DEFAULT_CONFIG, cfg)
    _normalize_cfg(merged)
    with _lock:
        fd, tmp = tempfile.mkstemp(dir=DATA_DIR, prefix=".config-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(merged, f, ensure_ascii=False, indent=2)
            os.replace(tmp, CONFIG_PATH)
            try:
                os.chmod(CONFIG_PATH, 0o600)
            except OSError:
                pass
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
    return merged


def public_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """返回给前端的配置，密钥用占位符代替。"""
    out = copy.deepcopy(cfg)
    secret_keys = {"password", "api_token", "api_key", "api_secret", "bot_token"}

    def mask(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key in secret_keys and isinstance(value, str) and value:
                    node[key] = "********"
                else:
                    mask(value)
        elif isinstance(node, list):
            for item in node:
                mask(item)

    mask(out)
    return out


def merge_config_update(current: Dict[str, Any], incoming: Dict[str, Any]) -> Dict[str, Any]:
    """前端传回 ******** 时保留原密钥，避免误清空。"""
    merged = _deep_merge(current, incoming)

    def walk(old: Dict[str, Any], new: Dict[str, Any], target: Dict[str, Any]) -> None:
        for key, value in new.items():
            if isinstance(value, dict) and isinstance(old.get(key), dict):
                walk(old[key], value, target[key])
            elif value == "********" and isinstance(old.get(key), str):
                target[key] = old[key]

    walk(current, incoming, merged)
    # 采集开关固定全开：误关会导致“检查”跳过所有查询，只更新时间戳
    advanced = merged.setdefault("advanced", {})
    for key in ("whois_enabled", "ssl_enabled", "dns_enabled"):
        advanced[key] = True
    return merged
