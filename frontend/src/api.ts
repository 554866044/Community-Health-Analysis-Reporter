import { ReportHistoryItem, ReportPayload } from "./types/report";

const API_BASE = import.meta.env.VITE_API_BASE ?? "http://localhost:8000/api";

export type ReportProgressEvent = {
  event: "report_progress";
  request_id?: string;
  version?: string;
  stage: string;
  percent: number;
  message: string;
};

export type ReportUpdatedEvent = {
  event: "report_updated";
  request_id?: string;
  version?: string;
};

export type ReportFailedEvent = {
  event: "report_failed";
  request_id?: string;
  version?: string;
  stage: string;
  message: string;
};

type SocketEvent = ReportProgressEvent | ReportUpdatedEvent | ReportFailedEvent;

export async function fetchLatestReport(): Promise<ReportPayload> {
  const response = await fetch(`${API_BASE}/reports/latest`);
  if (!response.ok) {
    throw new Error(`Failed to fetch latest report: ${response.status}`);
  }
  return response.json() as Promise<ReportPayload>;
}

export async function fetchReport(version: string): Promise<ReportPayload> {
  const response = await fetch(`${API_BASE}/reports/${version}`);
  if (!response.ok) {
    throw new Error(`Failed to fetch report ${version}: ${response.status}`);
  }
  return response.json() as Promise<ReportPayload>;
}

export async function fetchReportHistory(): Promise<ReportHistoryItem[]> {
  const response = await fetch(`${API_BASE}/reports`);
  if (!response.ok) {
    throw new Error(`Failed to fetch report history: ${response.status}`);
  }
  return response.json() as Promise<ReportHistoryItem[]>;
}

export async function queryReport(
  startTime: string,
  endTime: string,
  requestId: string,
): Promise<ReportPayload> {
  const response = await fetch(`${API_BASE}/reports/query`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      start_time: startTime,
      end_time: endTime,
      request_id: requestId,
    }),
  });

  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(payload?.detail || `Query failed: ${response.status}`);
  }

  return response.json() as Promise<ReportPayload>;
}

export async function uploadCsv(
  file: File,
  requestId: string,
  onUploadProgress?: (percent: number) => void,
): Promise<ReportPayload> {
  return await new Promise<ReportPayload>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const formData = new FormData();

    formData.append("file", file);
    formData.append("request_id", requestId);

    xhr.open("POST", `${API_BASE}/reports/upload`);
    xhr.responseType = "json";

    xhr.upload.onprogress = (event) => {
      if (!event.lengthComputable) {
        return;
      }
      onUploadProgress?.(Math.round((event.loaded / event.total) * 100));
    };

    xhr.onerror = () => {
      reject(new Error("上传请求失败，请检查网络连接或后端服务状态。"));
    };

    xhr.onload = () => {
      const rawResponse = xhr.response ?? xhr.responseText;
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(rawResponse as ReportPayload);
        return;
      }

      try {
        const parsed = typeof rawResponse === "string"
          ? (JSON.parse(rawResponse) as { detail?: string })
          : (rawResponse as { detail?: string });
        reject(new Error(parsed.detail || `Upload failed: ${xhr.status}`));
      } catch {
        reject(new Error(typeof rawResponse === "string" ? rawResponse : `Upload failed: ${xhr.status}`));
      }
    };

    xhr.send(formData);
  });
}

export function connectReportSocket(
  onUpdate: (event: ReportUpdatedEvent) => void,
  onProgress?: (event: ReportProgressEvent) => void,
  onFailure?: (event: ReportFailedEvent) => void,
): WebSocket {
  const wsBase = API_BASE.replace(/^http/, "ws").replace(/\/api$/, "");
  const ws = new WebSocket(`${wsBase}/api/ws/reports`);
  ws.onmessage = (event) => {
    try {
      const payload = JSON.parse(event.data) as SocketEvent;
      if (payload.event === "report_updated") {
        onUpdate(payload);
      }
      if (payload.event === "report_progress") {
        onProgress?.(payload);
      }
      if (payload.event === "report_failed") {
        onFailure?.(payload);
      }
    } catch {
      // Ignore malformed websocket payloads.
    }
  };
  return ws;
}
