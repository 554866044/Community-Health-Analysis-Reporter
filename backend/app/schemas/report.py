from __future__ import annotations

from datetime import datetime
from typing import Dict, List

from pydantic import BaseModel


class KPI(BaseModel):
    key: str
    label: str
    value: float
    unit: str = ""


class CategoryRow(BaseModel):
    category: str
    count: int
    ratio: float
    avg_heat: float


class HeatRow(BaseModel):
    bucket: str
    count: int


class TrendPoint(BaseModel):
    date: str
    posts: int
    avg_heat: float


class CrossTabRow(BaseModel):
    category: str
    low: int
    medium: int
    high: int


class TopPostRow(BaseModel):
    title: str
    category: str
    heat: float
    created_at: str


class ReportPayload(BaseModel):
    version: str
    generated_at: str
    summary_metrics: List[KPI]
    category_table: List[CategoryRow]
    heat_distribution: List[HeatRow]
    trend_series: List[TrendPoint]
    category_heat_matrix: List[CrossTabRow]
    top_posts: List[TopPostRow]
    insights_markdown: str
    metadata: Dict[str, str]


class ReportQueryRequest(BaseModel):
    start_time: datetime
    end_time: datetime
    request_id: str | None = None


class ReportHistoryItem(BaseModel):
    version: str
    generated_at: str
    source: str
    source_label: str
    date_range_start: str = ""
    date_range_end: str = ""


class SentimentRow(BaseModel):
    sentiment: str        # "positive" | "neutral" | "negative"
    label: str            # Chinese display label
    count: int
    ratio: float


class CategorySentimentRow(BaseModel):
    category: str
    positive: int
    neutral: int
    negative: int


class HealthMetricRow(BaseModel):
    label: str
    count: int
    ratio: float
    assessment: str       # "healthy" | "warning" | "danger"


class ReportSections(BaseModel):
    summary: str
    content_structure: str
    health_assessment: str
    cross_insights: str
    action_strategy: str


class SummaryCallout(BaseModel):
    icon: str
    title: str
    body: str
    tone: str
    highlight: str = ""


class DashboardCaptions(BaseModel):
    category_distribution: str
    sentiment_distribution: str
    heat_distribution: str
    trend_series: str
    category_sentiment_matrix: str
    category_heat_matrix: str


class NoticeBox(BaseModel):
    title: str
    body: str
    tone: str


class ActionItem(BaseModel):
    priority: str
    tone: str
    title: str
    description: str


class ReportNarratives(BaseModel):
    summary_callouts: List[SummaryCallout]
    dashboard_captions: DashboardCaptions
    content_structure_notice: NoticeBox
    health_risk_notice: NoticeBox
    cross_insight_notice: NoticeBox
    action_items: List[ActionItem]


# Re-export extended payload so routes only import one symbol.
class ReportPayloadV2(ReportPayload):
    sentiment_distribution: List[SentimentRow] = []
    category_sentiment_matrix: List[CategorySentimentRow] = []
    health_metrics: List[HealthMetricRow] = []
    report_sections: ReportSections = ReportSections(
        summary="",
        content_structure="",
        health_assessment="",
        cross_insights="",
        action_strategy="",
    )
    report_narratives: ReportNarratives = ReportNarratives(
        summary_callouts=[],
        dashboard_captions=DashboardCaptions(
            category_distribution="",
            sentiment_distribution="",
            heat_distribution="",
            trend_series="",
            category_sentiment_matrix="",
            category_heat_matrix="",
        ),
        content_structure_notice=NoticeBox(title="", body="", tone="warning"),
        health_risk_notice=NoticeBox(title="", body="", tone="risk"),
        cross_insight_notice=NoticeBox(title="", body="", tone="signal"),
        action_items=[],
    )
