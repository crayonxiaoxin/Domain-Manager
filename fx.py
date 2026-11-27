"""汇率换算：可选联网拉取 + 本地缓存 + 手动覆盖。零第三方依赖。

设计边界：
- 原币价格始终是事实来源，这里只做展示层的估算换算；
- 默认关闭，只有用户显式开启后才联网；
- 拉取失败时回退上次缓存，不阻断任何功能；
- 手动汇率按「1 外币 = X 基准币」保存，基准币变化时不会串味。
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import tempfile
import threading
import urllib.request
from typing import Any, Dict, Optional, Tuple

import config

CURRENCIES = [
    "CNY", "USD", "EUR", "GBP", "HKD", "JPY",
    "AUD", "CAD", "CHF", "SGD", "KRW", "INR",
]
DEFAULT_BASE = "CNY"
CACHE_PATH = os.path.join(config.DATA_DIR, "fx.json")
_lock = threading.RLock()

# Frankfurter 基于 ECB，无需 key；open.er-api 作为备用源。
_ENDPOINTS = [
    ("frankfurter.app", "https://api.frankfurter.app/latest?from=USD", "frankfurter"),
    ("open.er-api.com", "https://open.er-api.com/v6/latest/USD", "er-api"),
]


def normalize_base(value: Any) -> str:
    text = "".join(ch for ch in str(value or "").upper() if ch.isalpha())
    return text[:8] or DEFAULT_BASE


def normalize_manual_rates(value: Any, base: str) -> Dict[str, float]:
    """只接受 `USD_CNY` 形式且为正数的手动汇率。"""
    out: Dict[str, float] = {}
    if not isinstance(value, dict):
        return out
    for key, raw in value.items():
        pair = str(key or "").strip().upper()
        if not re.fullmatch(r"[A-Z]{3,8}_[A-Z]{3,8}", pair):
            continue
        if not pair.endswith("_" + base):
            continue
        try:
            rate = float(raw)
        except (TypeError, ValueError):
            continue
        if rate > 0:
            out[pair] = rate
    return out


def load_cache() -> Optional[Dict[str, Any]]:
    with _lock:
        if not os.path.exists(CACHE_PATH):
            return None
        try:
            with open(CACHE_PATH, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            rates = data.get("rates")
            if not isinstance(rates, dict) or not rates.get("USD"):
                return None
            return {
                "base": normalize_base(data.get("base")) or "USD",
                "date": str(data.get("date") or ""),
                "fetched_on": str(data.get("fetched_on") or ""),
                "source": str(data.get("source") or ""),
                "rates": {str(k).upper(): float(v) for k, v in rates.items()
                          if isinstance(v, (int, float)) and float(v) > 0},
            }
        except Exception:
            return None


def save_cache(cache: Dict[str, Any]) -> None:
    payload = {
        "base": "USD",
        "date": str(cache.get("date") or ""),
        "fetched_on": str(cache.get("fetched_on") or config.local_today().isoformat()),
        "source": str(cache.get("source") or ""),
        "rates": cache.get("rates") or {},
    }
    with _lock:
        os.makedirs(config.DATA_DIR, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=config.DATA_DIR, prefix=".fx-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2, sort_keys=True)
            os.replace(tmp, CACHE_PATH)
            try:
                os.chmod(CACHE_PATH, 0o600)
            except OSError:
                pass
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass


def _parse_frankfurter(raw: bytes) -> Tuple[str, Dict[str, float]]:
    data = json.loads(raw.decode("utf-8"))
    rates = data.get("rates") or {}
    out = {"USD": 1.0}
    for code, value in rates.items():
        if isinstance(value, (int, float)) and float(value) > 0:
            out[str(code).upper()] = float(value)
    if not out.get("CNY"):
        raise ValueError("missing CNY rate")
    return str(data.get("date") or ""), out


def _parse_erapi(raw: bytes) -> Tuple[str, Dict[str, float]]:
    data = json.loads(raw.decode("utf-8"))
    if str(data.get("result") or "") != "success":
        raise ValueError("provider result not success")
    rates = data.get("rates") or {}
    out = {"USD": 1.0}
    for code, value in rates.items():
        if isinstance(value, (int, float)) and float(value) > 0:
            out[str(code).upper()] = float(value)
    if not out.get("CNY"):
        raise ValueError("missing CNY rate")
    date = str(data.get("time_last_update_utc") or "")
    try:
        parsed = dt.datetime.strptime(date, "%a, %d %b %Y %H:%M:%S %z")
        date = parsed.date().isoformat()
    except (ValueError, TypeError):
        date = dt.datetime.now(dt.timezone.utc).date().isoformat()
    return date, out


def refresh(cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """强制拉取一次汇率并写缓存；失败时保留旧缓存并返回错误。"""
    cfg = cfg if cfg is not None else config.load_config()
    last_error = ""
    for source, url, parser_name in _ENDPOINTS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "DomainManager/1.0 (+self-hosted)"})
            with urllib.request.urlopen(req, timeout=6) as resp:
                raw = resp.read(1024 * 256)
            date, rates = (_parse_frankfurter(raw) if parser_name == "frankfurter"
                           else _parse_erapi(raw))
            if not date or not rates:
                raise ValueError("empty rate payload")
            cache = {
                "base": "USD", "date": date,
                "fetched_on": config.local_today(cfg).isoformat(),
                "source": source, "rates": rates,
            }
            save_cache(cache)
            return {"ok": True, "cache": cache, "error": ""}
        except Exception as exc:
            last_error = f"{source}: {type(exc).__name__}"
    return {"ok": False, "cache": load_cache(), "error": last_error or "unknown error"}


def ensure_fresh(cfg: Dict[str, Any]) -> None:
    """自动换算开启且当天未更新时才联网，失败静默回退缓存。"""
    fx_cfg = cfg.get("fx") or {}
    if not fx_cfg.get("auto_convert"):
        return
    cache = load_cache()
    today = config.local_today(cfg).isoformat()
    if cache and cache.get("fetched_on") == today:
        return
    refresh(cfg)


def status(cfg: Optional[Dict[str, Any]] = None,
           cache: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    cfg = cfg if cfg is not None else config.load_config()
    fx_cfg = cfg.get("fx") or {}
    base = normalize_base(fx_cfg.get("base_currency"))
    auto = bool(fx_cfg.get("auto_convert"))
    manual = normalize_manual_rates(fx_cfg.get("manual_rates"), base)
    cache = cache if cache is not None else load_cache()

    effective: Dict[str, float] = {base: 1.0}
    if cache:
        rates = cache.get("rates") or {}
        cache_base = normalize_base(cache.get("base")) or "USD"
        base_rate = rates.get(base)
        if base_rate and base_rate > 0:
            for code, rate in rates.items():
                if code != base and rate > 0:
                    # 缓存以 USD 为基准：1 外币 = rate 单位外币/USD 的倒数关系
                    effective[code] = base_rate / rate
    for pair, rate in manual.items():
        code = pair.split("_", 1)[0]
        effective[code] = rate

    enabled = bool(manual) or (auto and bool(cache))
    today = config.local_today(cfg).isoformat()
    cache_date = (cache or {}).get("date") or ""
    fetched_on = (cache or {}).get("fetched_on") or ""
    return {
        "enabled": enabled,
        "base": base,
        "auto_convert": auto,
        "date": cache_date or None,
        "source": (cache or {}).get("source") or None,
        "cache_base": (cache or {}).get("base") or None,
        "fetched_on": fetched_on or None,
        "stale": bool(auto and cache and fetched_on != today),
        "effective": {k: round(v, 6) for k, v in sorted(effective.items())},
        "manual": {k: round(v, 6) for k, v in sorted(manual.items())},
    }


def convert_amount(amount: float, currency: str, base: str,
                   effective: Dict[str, float]) -> Optional[float]:
    code = normalize_base(currency)
    if code == base:
        return float(amount)
    rate = effective.get(code)
    if not rate or rate <= 0:
        return None
    return float(amount) * float(rate)
