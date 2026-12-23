"""Independent, opt-in feedback & crash-report client for EEWH-BERS Studio.

Never ships with any hardcoded third-party Apps Script URL. Users or team builds
configure their own Google Apps Script `/exec` URL via UI settings or env var
`EEWH_STUDIO_REPORT_URL`.
"""

from __future__ import annotations

import json
import os
import platform
import re
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from eewh_bers import ENGINE_VERSION


def _config_path() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "EEWH_BERS_Studio"
    base.mkdir(parents=True, exist_ok=True)
    return base / "feedback_config.json"


def scrub_paths(text: str) -> str:
    """Remove local usernames/home paths before sending any error text."""
    text = str(text or "")
    home = str(Path.home())
    if home and len(home) > 3:
        text = re.sub(re.escape(home), "~", text, flags=re.I)
    return re.sub(r"(?i)([A-Z]:[\\/]+Users[\\/]+)[^\\/\"'\r\n]+", r"\1*", text)


def load_feedback_config() -> dict[str, Any]:
    path = _config_path()
    cfg: dict[str, Any] = {
        "reportUrl": os.environ.get("EEWH_STUDIO_REPORT_URL", "").strip(),
        "token": os.environ.get("EEWH_STUDIO_REPORT_TOKEN", "").strip(),
        "statsEnabled": False,
        "installId": "",
    }
    if path.is_file():
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                cfg.update({k: saved[k] for k in ("reportUrl", "token", "statsEnabled", "installId") if k in saved})
        except Exception:  # noqa: BLE001
            pass
    if not cfg["installId"]:
        cfg["installId"] = uuid.uuid4().hex[:16]
        save_feedback_config(cfg)
    return cfg


def save_feedback_config(cfg: dict[str, Any]) -> dict[str, Any]:
    url = str(cfg.get("reportUrl") or "").strip()
    if url:
        u = urllib.parse.urlsplit(url)
        if u.scheme != "https" or not u.hostname:
            raise ValueError("回報端點網址必須以 https:// 開頭（例如 Google Apps Script 的 /exec 網址）。")
    current = {
        "reportUrl": url,
        "token": str(cfg.get("token") or "").strip(),
        "statsEnabled": bool(cfg.get("statsEnabled", False)),
        "installId": str(cfg.get("installId") or uuid.uuid4().hex[:16]),
    }
    _config_path().write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    return current


def _post_payload(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8", "User-Agent": f"EEWH-BERS-Studio/{ENGINE_VERSION}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=12) as resp:  # noqa: S310
        raw = resp.read().decode("utf-8", errors="replace")
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {"ok": resp.status in (200, 201, 204), "raw": raw[:200]}


def submit_feedback(
    *,
    kind: str = "report",
    category: str = "問題回報",
    description: str = "",
    contact: str = "",
    crash_tail: str = "",
    event: str = "",
) -> dict[str, Any]:
    cfg = load_feedback_config()
    url = cfg.get("reportUrl", "").strip()
    if not url:
        return {"ok": False, "reason": "not_configured", "message": "尚未設定專屬 Google Apps Script 回報網址。"}
    if kind in ("ping", "usage") and not cfg.get("statsEnabled"):
        return {"ok": False, "reason": "stats_disabled", "message": "匿名使用統計為關閉狀態，未傳送任何資料。"}

    payload = {
        "type": kind,
        "token": cfg.get("token", ""),
        "installId": cfg.get("installId", ""),
        "version": ENGINE_VERSION,
        "os": f"{platform.system()} {platform.release()}",
        "category": category,
        "contact": contact,
        "description": scrub_paths(description)[:3000],
        "crashTail": scrub_paths(crash_tail)[:4000],
        "event": event,
    }
    try:
        res = _post_payload(url, payload)
        if not res.get("ok", True):
            return {"ok": False, "reason": "remote_rejected", "message": f"端點拒絕接收：{res.get('error', '未知錯誤')}"}
        return {"ok": True, "message": "已成功送出至專屬回報試算表！", "remote": res}
    except urllib.error.URLError as exc:
        return {"ok": False, "reason": "network_error", "message": f"無法連線至回報端點（目前可能離線）：{exc.reason}"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "reason": "error", "message": f"傳送失敗：{exc}"}
