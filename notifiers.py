"""通知渠道：邮件（SMTP）、Telegram Bot、通用 Webhook / Server酱。"""
from __future__ import annotations

import json
import smtplib
import ssl
import urllib.request
from email.message import EmailMessage
from typing import Any, Dict, List

import storage


def _log(domain_id: Any, domain: str, channel: str, reason: str,
         title: str, message: str, ok: bool, error: str = "") -> None:
    storage.log_notification({
        "domain_id": domain_id,
        "domain": domain,
        "channel": channel,
        "reason": reason,
        "title": title,
        "message": message,
        "status": "ok" if ok else "fail",
        "error": error,
    })


def send_email(cfg: Dict[str, Any], title: str, message: str) -> None:
    host = str(cfg.get("smtp_host", "")).strip()
    port = int(cfg.get("smtp_port") or 587)
    recipients = [a.strip() for a in str(cfg.get("to_addrs", "")).split(",") if a.strip()]
    if not host or not recipients:
        raise ValueError("SMTP 主机或收件人为空")
    msg = EmailMessage()
    msg["Subject"] = title
    msg["From"] = cfg.get("from_addr") or cfg.get("username") or "domain-manager@localhost"
    msg["To"] = ", ".join(recipients)
    msg.set_content(message)
    context = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=context, timeout=15) as client:
            if cfg.get("username"):
                client.login(str(cfg["username"]), str(cfg.get("password", "")))
            client.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=15) as client:
            if cfg.get("use_tls", True):
                client.starttls(context=context)
            if cfg.get("username"):
                client.login(str(cfg["username"]), str(cfg.get("password", "")))
            client.send_message(msg)


def send_telegram(cfg: Dict[str, Any], title: str, message: str) -> None:
    token = str(cfg.get("bot_token", "")).strip()
    chat_id = str(cfg.get("chat_id", "")).strip()
    if not token or not chat_id:
        raise ValueError("Telegram Bot Token 或 Chat ID 为空")
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps({
        "chat_id": chat_id,
        "text": f"{title}\n\n{message}",
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        body = json.loads(resp.read().decode("utf-8", "replace"))
    if not body.get("ok"):
        raise RuntimeError(f"Telegram 返回失败: {body.get('description', '')}")


def send_webhook(cfg: Dict[str, Any], title: str, message: str) -> None:
    url = str(cfg.get("url", "")).strip()
    if not url:
        raise ValueError("Webhook 地址为空")
    # Server酱 / 常见 webhook 都能接受 JSON；同时兼容纯文本型服务。
    payload = json.dumps({
        "title": title,
        "text": message,
        "desp": message,
        "msgtype": "text",
        "content": f"{title}\n\n{message}",
    }, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        if resp.status >= 400:
            raise RuntimeError(f"Webhook HTTP {resp.status}")


CHANNELS = (
    ("email", send_email),
    ("telegram", send_telegram),
    ("webhook", send_webhook),
)


def dispatch(config: Dict[str, Any], title: str, message: str,
             reason: str = "", domain: str = "", domain_id: Any = None) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for name, sender in CHANNELS:
        settings = config.get(name) or {}
        if not settings.get("enabled"):
            continue
        try:
            sender(settings, title, message)
            _log(domain_id, domain, name, reason, title, message, True)
            results.append({"channel": name, "ok": True})
        except Exception as exc:
            _log(domain_id, domain, name, reason, title, message, False, str(exc))
            results.append({"channel": name, "ok": False, "error": str(exc)})
    return results
