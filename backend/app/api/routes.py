from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect

from app.schemas.report import ReportHistoryItem, ReportQueryRequest
from app.services.database import DatabaseQueryError, fetch_posts_by_timerange
from app.services.processor import aggregate_report, engineer_features, parse_uploaded_file
from app.services.insights import LLMGenerationError
from app.services.storage import (
    build_version,
    list_reports,
    load_latest_report,
    load_report,
    save_raw_csv,
    save_report_json,
)

router = APIRouter(prefix="/api", tags=["reports"])


class WebSocketHub:
    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self.clients.discard(ws)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        stale_clients = []
        for client in self.clients:
            try:
                await client.send_json(payload)
            except Exception:
                stale_clients.append(client)
        for client in stale_clients:
            self.disconnect(client)


hub = WebSocketHub()


def _annotate_metadata(payload: dict[str, Any], **entries: str) -> dict[str, Any]:
    metadata = payload.get("metadata") or {}
    metadata.update({key: value for key, value in entries.items() if value})
    payload["metadata"] = metadata
    return payload


async def broadcast_progress(
    *,
    request_id: str,
    version: str | None,
    stage: str,
    percent: int,
    message: str,
) -> None:
    await hub.broadcast(
        {
            "event": "report_progress",
            "request_id": request_id,
            "version": version,
            "stage": stage,
            "percent": percent,
            "message": message,
        }
    )


@router.post("/reports/upload")
async def upload_and_analyze(
    file: UploadFile = File(...),
    request_id: str | None = Form(None),
) -> dict[str, Any]:
    version: str | None = None
    try:
        request_id = request_id or build_version()
        content = await file.read()
        if not content:
            raise ValueError("Uploaded file is empty")

        original_name = file.filename or "upload"
        version = build_version()

        await broadcast_progress(
            request_id=request_id,
            version=version,
            stage="received",
            percent=15,
            message="文件上传完成，正在保存原始文件...",
        )
        save_raw_csv(content=content, filename=original_name, version=version)

        await broadcast_progress(
            request_id=request_id,
            version=version,
            stage="parsing",
            percent=30,
            message="原始文件已保存，正在解析数据结构...",
        )
        raw_df = parse_uploaded_file(content, original_name)

        await broadcast_progress(
            request_id=request_id,
            version=version,
            stage="feature_engineering",
            percent=45,
            message="数据解析完成，正在执行清洗和特征工程...",
        )
        featured_df = engineer_features(raw_df)

        await broadcast_progress(
            request_id=request_id,
            version=version,
            stage="llm_analysis",
            percent=70,
            message="统计聚合完成，正在调用 DeepSeek 生成完整分析报告...",
        )
        report_payload = aggregate_report(featured_df, version=version)
        report_payload = _annotate_metadata(
            report_payload,
            source="upload",
            source_filename=original_name,
        )

        await broadcast_progress(
            request_id=request_id,
            version=version,
            stage="saving",
            percent=90,
            message="动态分析已生成，正在保存报告结果...",
        )
        save_report_json(report_payload, version=version)

        await broadcast_progress(
            request_id=request_id,
            version=version,
            stage="completed",
            percent=100,
            message="报告生成完成，正在刷新页面数据。",
        )
        await hub.broadcast({"event": "report_updated", "version": version, "request_id": request_id})
        return report_payload
    except LLMGenerationError as exc:
        await hub.broadcast(
            {
                "event": "report_failed",
                "request_id": request_id,
                "version": version,
                "stage": "llm_analysis",
                "message": str(exc),
            }
        )
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        await hub.broadcast(
            {
                "event": "report_failed",
                "request_id": request_id,
                "version": version,
                "stage": "validation",
                "message": str(exc),
            }
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except DatabaseQueryError as exc:
        await hub.broadcast(
            {
                "event": "report_failed",
                "request_id": request_id,
                "version": version,
                "stage": "querying",
                "message": str(exc),
            }
        )
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        await hub.broadcast(
            {
                "event": "report_failed",
                "request_id": request_id,
                "version": version,
                "stage": "unknown",
                "message": f"报告生成过程中发生未预期错误: {exc}",
            }
        )
        raise


@router.post("/reports/query")
async def query_and_analyze(payload: ReportQueryRequest) -> dict[str, Any]:
    version: str | None = None
    request_id = payload.request_id or build_version()
    try:
        version = build_version()

        await broadcast_progress(
            request_id=request_id,
            version=version,
            stage="querying",
            percent=20,
            message="正在从数据库读取指定时间段的数据...",
        )
        raw_df = fetch_posts_by_timerange(payload.start_time, payload.end_time)

        await broadcast_progress(
            request_id=request_id,
            version=version,
            stage="feature_engineering",
            percent=45,
            message="数据库查询完成，正在执行清洗和特征工程...",
        )
        featured_df = engineer_features(raw_df)

        await broadcast_progress(
            request_id=request_id,
            version=version,
            stage="llm_analysis",
            percent=70,
            message="统计聚合完成，正在调用 DeepSeek 生成完整分析报告...",
        )
        report_payload = aggregate_report(featured_df, version=version)
        report_payload = _annotate_metadata(
            report_payload,
            source="mysql",
            date_range_start=payload.start_time.isoformat(),
            date_range_end=payload.end_time.isoformat(),
        )

        await broadcast_progress(
            request_id=request_id,
            version=version,
            stage="saving",
            percent=90,
            message="动态分析已生成，正在保存报告结果...",
        )
        save_report_json(report_payload, version=version)

        await broadcast_progress(
            request_id=request_id,
            version=version,
            stage="completed",
            percent=100,
            message="报告生成完成，正在刷新页面数据。",
        )
        await hub.broadcast({"event": "report_updated", "version": version, "request_id": request_id})
        return report_payload
    except LLMGenerationError as exc:
        await hub.broadcast(
            {
                "event": "report_failed",
                "request_id": request_id,
                "version": version,
                "stage": "llm_analysis",
                "message": str(exc),
            }
        )
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        await hub.broadcast(
            {
                "event": "report_failed",
                "request_id": request_id,
                "version": version,
                "stage": "validation",
                "message": str(exc),
            }
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        await hub.broadcast(
            {
                "event": "report_failed",
                "request_id": request_id,
                "version": version,
                "stage": "unknown",
                "message": f"报告生成过程中发生未预期错误: {exc}",
            }
        )
        raise


@router.get("/reports/latest")
def get_latest_report() -> dict[str, Any]:
    payload = load_latest_report()
    if not payload:
        raise HTTPException(status_code=404, detail="No reports found")
    return payload


@router.get("/reports", response_model=list[ReportHistoryItem])
def get_report_history() -> list[dict[str, str]]:
    return list_reports()


@router.get("/reports/{version}")
def get_report(version: str) -> dict[str, Any]:
    payload = load_report(version)
    if not payload:
        raise HTTPException(status_code=404, detail="Report version not found")
    return payload


@router.websocket("/ws/reports")
async def reports_ws(websocket: WebSocket) -> None:
    await hub.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        hub.disconnect(websocket)
