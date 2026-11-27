"""后台定时检查 + 提醒判定；也支持从接口手动触发。"""
from __future__ import annotations

import datetime as dt
import json
import threading
from typing import Any, Dict, List, Optional

import collectors
import notifiers
import storage
from config import load_config, local_today, now_utc_str

_scheduler: Optional["CheckScheduler"] = None


def _ssl_only(domain: Dict[str, Any]) -> bool:
    return str(domain.get("monitor_mode") or "").strip().lower() == "ssl_only"


def _today() -> dt.date:
    return local_today()


def _domain_message(domain: Dict[str, Any], extra: str = "") -> str:
    lines = [
        f"域名：{domain.get('domain', '')}",
        f"注册商：{domain.get('registrar') or '未填写'}",
        f"托管/平台：{domain.get('hosting_platform') or '未填写'}",
        f"到期日期：{domain.get('expire_date') or '未知'}",
        f"SSL 到期：{domain.get('ssl_expire_date') or '未知'}",
        f"续费成本：{domain.get('renewal_cost') or 0} {domain.get('currency') or 'CNY'}",
    ]
    if domain.get("renew_url"):
        lines.append(f"续费链接：{domain['renew_url']}")
    if domain.get("notes"):
        lines.append(f"备注：{domain['notes']}")
    if extra:
        lines.append(extra)
    return "\n".join(lines)


def _should_notify(domain_id: Any, reason: str) -> bool:
    day = _today().isoformat()
    return not storage.notification_sent_today(domain_id, reason, day)


# 异动字段：key -> 中文标签（写入事件表，前端也按 key 做多语言）
CHANGE_FIELDS = {
    "expire_date": "到期日期",
    "registrar": "注册商",
    "whois_owner": "WHOIS 注册人",
    "nameservers": "NS 服务器",
    "ips": "解析 IP",
    "ssl_issuer": "SSL 颁发者",
    "ssl_expire_date": "SSL 到期日期",
    "health_status": "可用性状态",
}


def _display_change(field: str, value: str) -> str:
    if field == "health_status":
        return value or "未知"
    if isinstance(value, str) and value.startswith("["):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return ", ".join(str(x) for x in parsed) or "（空）"
        except Exception:
            pass
    return value or "（空）"


def _detect_changes(config: Dict[str, Any], domain: Dict[str, Any],
                    snap_values: Dict[str, Any], summary: Dict[str, Any]) -> None:
    """对比上一次快照，记录并告警关键字段异动。"""
    domain_id = domain["id"]
    name = domain["domain"]
    previous = storage.latest_snapshot(domain_id)
    changes = []
    if previous:
        for field, label in CHANGE_FIELDS.items():
            old_value = str(previous.get(field) or "")
            new_value = str(snap_values.get(field) or "")
            if old_value == new_value:
                continue
            # 从"无"到"有"通常是首次补全，不算异动；从"有"到"无"才值得关注。
            if not old_value and new_value:
                continue
            # 短时间重复抖动不重复记录
            if storage.change_already_logged(domain_id, field, old_value, new_value):
                continue
            storage.log_change(domain_id, name, field, label, old_value, new_value)
            changes.append((field, label, old_value, new_value))

    # 保存本次快照（无论是否首次）
    storage.save_snapshot(domain_id, name, snap_values)

    if not changes or not config.get("change_alerts_enabled", True):
        return
    lines = [f"检测到域名 {name} 发生 {len(changes)} 项异动："]
    for field, label, old_value, new_value in changes:
        lines.append(
            f"• {label}：{_display_change(field, old_value)} → {_display_change(field, new_value)}"
        )
    title = f"【域名异动】{name} 有 {len(changes)} 项变更"
    notifiers.dispatch(
        config, title, "\n".join(lines),
        reason="change", domain=name, domain_id=domain_id,
    )
    summary["changes"] = summary.get("changes", 0) + len(changes)


def _evaluate_notifications(config: Dict[str, Any], domain: Dict[str, Any], prev_health: str) -> List[str]:
    sent: List[str] = []
    if not config.get("notify_on_check", True):
        return sent
    # 已放弃的域名不再提醒任何事项（到期、SSL、可用性）
    if str(domain.get("status") or "").strip().lower() == "abandoned":
        return sent
    # 域名级提醒天数优先；留空才使用全局配置
    custom_days = storage.normalize_remind_days(domain.get("remind_days"))
    if custom_days:
        days_cfg = [int(x) for x in custom_days.split(",") if x.isdigit()]
    else:
        days_cfg = [int(x) for x in (config.get("warning_days") or []) if str(x).isdigit()]
    target = domain.get("domain", "")
    ssl_only = _ssl_only(domain)

    expire_raw = collectors.parse_date(domain.get("expire_date"))
    expire = dt.date.fromisoformat(expire_raw) if expire_raw else None
    if expire and not ssl_only:
        left = (expire - _today()).days
        reason = ""
        one_time = False
        if left in days_cfg:
            reason, title = f"expire:{left}", f"【{left}天后到期】域名 {target}"
        elif left < 0:
            # 过期只提醒一次，reason 用「方向 + 到期日」做唯一键：
            # 同一个到期日跨天不再重复；续费换了新日期后可再提醒一次。
            reason, title = f"expired@{expire_raw}", f"【已过期】域名 {target}"
            one_time = True
        if reason and (storage.notification_once_claim(domain["id"], reason) if one_time
                       else _should_notify(domain["id"], reason)):
            detail = (f"域名已于 {expire_raw} 到期，请尽快处理" if one_time
                      else f"距离到期还有 {left} 天")
            notifiers.dispatch(
                config, title, _domain_message(domain, detail),
                reason=reason, domain=target, domain_id=domain["id"],
            )
            sent.append(reason)

    ssl_raw = collectors.parse_date(domain.get("ssl_expire_date"))
    ssl_expire = dt.date.fromisoformat(ssl_raw) if ssl_raw else None
    if ssl_expire:
        ssl_left = (ssl_expire - _today()).days
        threshold = int(config.get("ssl_warning_days") or 30)
        reason = ""
        one_time = False
        if ssl_left > 0:
            # SSL 沿用到期同一批提醒节点，但不越过证书告警窗口
            ssl_nodes = [x for x in days_cfg if 0 < x <= threshold] or [threshold]
            if ssl_left in ssl_nodes:
                reason, title = f"ssl:{ssl_left}", f"【SSL {ssl_left}天后到期】域名 {target}"
        elif ssl_left < 0:
            reason, title = f"ssl_expired@{ssl_raw}", f"【SSL 已过期】域名 {target}"
            one_time = True
        if reason and (storage.notification_once_claim(domain["id"], reason) if one_time
                       else _should_notify(domain["id"], reason)):
            detail = (f"SSL 证书已于 {ssl_raw} 过期，请尽快更新" if one_time
                      else f"SSL 证书剩余 {ssl_left} 天")
            notifiers.dispatch(
                config, title, _domain_message(domain, detail),
                reason=reason, domain=target, domain_id=domain["id"],
            )
            sent.append(reason)

    if not ssl_only and prev_health and prev_health != "异常" and domain.get("health_status") == "异常":
        reason = "health"
        if _should_notify(domain["id"], reason):
            notifiers.dispatch(
                config, f"【访问异常】域名 {target}",
                _domain_message(domain, f"DNS/HTTP 检测异常：{domain.get('health_status')}"),
                reason=reason, domain=target, domain_id=domain["id"],
            )
            sent.append(reason)
    return sent


def run_checks(config: Optional[Dict[str, Any]] = None, domain_id: Optional[int] = None) -> Dict[str, Any]:
    cfg = config or load_config()
    domains = storage.list_domains()
    if domain_id is not None:
        domains = [d for d in domains if d["id"] == domain_id]
    summary: Dict[str, Any] = {"checked": 0, "skipped": 0, "notified": [], "errors": [], "changes": 0}
    advanced = cfg.get("advanced") or {}
    if not any(advanced.get(key) for key in ("whois_enabled", "ssl_enabled", "dns_enabled")):
        summary["errors"].append("未启用任何采集项：请在 设置 → 数据采集开关 中至少开启一项")
        return summary

    for domain in domains:
        if not domain.get("auto_check") and domain_id is None:
            summary["skipped"] += 1
            continue
        prev_health = domain.get("health_status") or ""
        ssl_only = _ssl_only(domain)
        # 已过期的域名不再自动采集（手动点检查仍会执行）；仅 SSL 监控的不看到期日。
        # 仍做一次本地通知评估，让「过期只提醒一次」能触发，这一步不联网、不采集。
        if domain_id is None and not ssl_only:
            expired_raw = collectors.parse_date(domain.get("expire_date"))
            if expired_raw and dt.date.fromisoformat(expired_raw) < _today():
                summary["skipped"] += 1
                summary["notified"].extend(_evaluate_notifications(cfg, domain, prev_health))
                continue
        changes: Dict[str, Any] = {}
        # 本次采集到的完整字段视图，用于生成快照（不覆盖人工锁定的日期）
        snap_values: Dict[str, Any] = {
            "registrar": domain.get("registrar") or "",
            "expire_date": domain.get("expire_date") or "",
            "register_date": domain.get("register_date") or "",
            "whois_owner": domain.get("whois_owner") or "",
            "nameservers": domain.get("nameservers") or "",
            "ips": domain.get("ips") or "",
            "ssl_issuer": domain.get("ssl_issuer") or "",
            "ssl_expire_date": domain.get("ssl_expire_date") or "",
            "health_status": prev_health,
        }

        if advanced.get("whois_enabled", True) and not ssl_only:
            try:
                info = collectors.check_domain_info(domain["domain"])
                if info.get("expire_date") and not domain.get("expire_manual"):
                    changes["expire_date"] = info["expire_date"]
                if info.get("register_date") and not domain.get("register_manual") and not domain.get("register_date"):
                    changes["register_date"] = info["register_date"]
                if info.get("registrar") and not domain.get("registrar"):
                    changes["registrar"] = info["registrar"]
                # 采集值进入快照视图（注册商即使已有值也记录，用于检测注册商变更）
                if info.get("registrar"):
                    snap_values["registrar"] = info["registrar"]
                if info.get("whois_owner"):
                    snap_values["whois_owner"] = info["whois_owner"]
                if info.get("nameservers"):
                    snap_values["nameservers"] = json.dumps(info["nameservers"], ensure_ascii=False)
                if info.get("error"):
                    summary["errors"].append(f"{domain['domain']} WHOIS: {info['error']}")
                storage.log_check(domain["id"], domain["domain"], "whois", json.dumps(info, ensure_ascii=False))
            except Exception as exc:
                summary["errors"].append(f"{domain['domain']} WHOIS 失败: {exc}")

        if advanced.get("ssl_enabled", True):
            try:
                info = collectors.check_ssl(domain["domain"])
                if info.get("ssl_expire_date"):
                    changes["ssl_expire_date"] = info["ssl_expire_date"]
                    changes["ssl_issuer"] = info.get("ssl_issuer", "")
                    snap_values["ssl_expire_date"] = info["ssl_expire_date"]
                    snap_values["ssl_issuer"] = info.get("ssl_issuer", "")
                storage.log_check(domain["id"], domain["domain"], "ssl", json.dumps(info, ensure_ascii=False))
            except Exception as exc:
                storage.log_check(
                    domain["id"], domain["domain"], "ssl",
                    json.dumps({"error": str(exc)}, ensure_ascii=False),
                )
                summary["errors"].append(f"{domain['domain']} SSL 失败: {exc}")

        if advanced.get("dns_enabled", True) and not ssl_only:
            try:
                info = collectors.check_dns(domain["domain"])
                changes["health_status"] = info["health_status"]
                snap_values["health_status"] = info["health_status"]
                if info.get("ips"):
                    snap_values["ips"] = json.dumps(info["ips"], ensure_ascii=False)
                storage.log_check(domain["id"], domain["domain"], "dns", json.dumps(info, ensure_ascii=False))
            except Exception as exc:
                changes["health_status"] = "无法解析"
                storage.log_check(
                    domain["id"], domain["domain"], "dns",
                    json.dumps({"error": str(exc)}, ensure_ascii=False),
                )
                summary["errors"].append(f"{domain['domain']} DNS 失败: {exc}")

        changes["last_checked"] = now_utc_str()
        storage.update_domain(domain["id"], changes)
        updated = storage.get_domain(domain["id"]) or domain
        summary["notified"].extend(_evaluate_notifications(cfg, updated, prev_health))
        # 快照字段里的到期日/注册日取采集后的实际值（手动锁定的仍用人工值）
        snap_values["expire_date"] = updated.get("expire_date") or ""
        snap_values["register_date"] = updated.get("register_date") or ""
        _detect_changes(cfg, updated, snap_values, summary)
        summary["checked"] += 1
    return summary


class CheckScheduler:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, name="domain-checker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        if self._stop.wait(10):
            return
        while not self._stop.is_set():
            try:
                run_checks(load_config())
            except Exception as exc:
                print(f"[scheduler] 检查失败: {exc}", flush=True)
            hours = max(1, int(load_config().get("check_interval_hours") or 6))
            if self._stop.wait(hours * 3600):
                break


def start_scheduler() -> CheckScheduler:
    global _scheduler
    if _scheduler is None:
        _scheduler = CheckScheduler()
        _scheduler.start()
    return _scheduler


def get_scheduler() -> Optional[CheckScheduler]:
    return _scheduler
