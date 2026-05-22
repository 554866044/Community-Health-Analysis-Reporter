from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional
from uuid import uuid4

from app.core.config import RAW_DIR, REPORTS_DIR, REPORT_VERSION_PREFIX


def build_version() -> str:
    ts = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    return f"{REPORT_VERSION_PREFIX}-{ts}-{uuid4().hex[:8]}"


def save_raw_csv(content: bytes, filename: str, version: str) -> Path:
    safe_name = Path(filename).name or "upload.csv"
    target = RAW_DIR / f"{version}-{safe_name}"
    target.write_bytes(content)
    return target


def save_report_json(payload: Dict[str, Any], version: str) -> Path:
    target = REPORTS_DIR / f"{version}.json"
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def load_report(version: str) -> Optional[Dict[str, Any]]:
    target = REPORTS_DIR / f"{version}.json"
    if not target.exists():
        return None
    return json.loads(target.read_text(encoding="utf-8"))


def load_latest_report() -> Optional[Dict[str, Any]]:
    files = sorted(REPORTS_DIR.glob(f"{REPORT_VERSION_PREFIX}-*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        return None
    return json.loads(files[0].read_text(encoding="utf-8"))


def list_reports() -> list[Dict[str, str]]:
    files = sorted(REPORTS_DIR.glob(f"{REPORT_VERSION_PREFIX}-*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    summaries: list[Dict[str, str]] = []
    for file in files:
        try:
            payload = json.loads(file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue

        version = str(payload.get("version") or file.stem)
        generated_at = str(payload.get("generated_at") or datetime.fromtimestamp(file.stat().st_mtime).isoformat())
        metadata = payload.get("metadata") or {}
        source = str(metadata.get("source") or "upload")
        summaries.append(
            {
                "version": version,
                "generated_at": generated_at,
                "source": source,
                "source_label": "数据库查询" if source == "mysql" else "文件上传",
                "date_range_start": str(metadata.get("date_range_start") or ""),
                "date_range_end": str(metadata.get("date_range_end") or ""),
            }
        )

    return summaries
