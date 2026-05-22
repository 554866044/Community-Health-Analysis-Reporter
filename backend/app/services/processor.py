from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any

import pandas as pd

from app.schemas.report import (
    CategoryRow,
    CategorySentimentRow,
    CrossTabRow,
    HealthMetricRow,
    HeatRow,
    KPI,
    ReportPayloadV2,
    SentimentRow,
    TopPostRow,
    TrendPoint,
)
from app.services.insights import generate_report_content

# Expected column order (row 1 = header is skipped automatically via header=0):
# 0:帖子标题  1:帖子链接  2:帖子ID  3:作者  4:作者个人页链接
# 5:帖子内容  6:发布时间  7:浏览量  8:情感
_COLUMN_MAP = [
    "title", "link", "post_id", "author", "author_link",
    "content", "created_at", "views", "sentiment",
]
MIN_COLUMNS = len(_COLUMN_MAP)

_CATEGORY_LABELS = {
    "issue": "问题求助",
    "experience": "经验分享",
    "product_feedback": "产品反馈",
    "tech_discussion": "技术讨论",
    "community_ops": "社区运营",
    # Backward-compatible aliases for old reports.
    "general": "社区运营",
    "praise": "经验分享",
    "feature_request": "产品反馈",
}


def parse_uploaded_file(file_bytes: bytes, filename: str) -> pd.DataFrame:
    """Parse CSV or XLSX bytes into a DataFrame, mapping columns by position."""
    name_lower = filename.lower()
    buf = pd.io.common.BytesIO(file_bytes)
    if name_lower.endswith(".xlsx") or name_lower.endswith(".xls"):
        df = pd.read_excel(buf, engine="openpyxl", header=0)
    elif name_lower.endswith(".csv"):
        df = pd.read_csv(buf, header=0)
    else:
        raise ValueError(f"Unsupported file type: {filename!r}. Accepted formats: .csv, .xlsx")

    if df.shape[1] < MIN_COLUMNS:
        raise ValueError(
            f"File must have at least {MIN_COLUMNS} columns, found {df.shape[1]}. "
            "Expected order: " + ", ".join(_COLUMN_MAP)
        )

    # Rename the first N columns by position; keep any extra columns as-is.
    rename_map = {df.columns[i]: _COLUMN_MAP[i] for i in range(MIN_COLUMNS)}
    df = df.rename(columns=rename_map)
    return df


# Alias kept for backward compatibility.
parse_uploaded_csv = parse_uploaded_file


def _derive_category(text: str) -> str:
    text = (text or "").lower()
    if any(word in text for word in ["bug", "error", "crash", "fail", "问题", "错误", "崩溃", "故障", "异常", "求助", "无法", "报错"]):
        return "issue"
    if any(word in text for word in ["经验", "最佳实践", "踩坑", "复盘", "优化", "教程", "方案", "实践", "工具推荐"]):
        return "experience"
    if any(word in text for word in ["feature", "request", "idea", "suggest", "建议", "功能", "ui", "ux", "版本", "升级反馈", "产品"]):
        return "product_feedback"
    if any(word in text for word in ["架构", "语言", "开源", "技术选型", "框架", "协议", "性能", "并发", "设计"]):
        return "tech_discussion"
    return "community_ops"


def _display_category(category: str) -> str:
    return _CATEGORY_LABELS.get(category, category)


_SENTIMENT_TEXT_MAP: dict[str, float] = {
    "正面": 1.0, "积极": 1.0, "positive": 1.0,
    "负面": -1.0, "消极": -1.0, "negative": -1.0,
    "中性": 0.0, "中立": 0.0, "neutral": 0.0,
}

_VIEWS_PATTERN = re.compile(r"(?P<number>\d+(?:\.\d+)?)\s*(?P<unit>万|w|k|千)?", re.IGNORECASE)


def _parse_sentiment(series: pd.Series) -> pd.Series:
    """Return a numeric sentiment series (-1 / 0 / 1). Unknown values → 0."""
    numeric = pd.to_numeric(series, errors="coerce")
    result = numeric.copy()
    for idx in numeric.index[numeric.isna()]:
        label = str(series.at[idx]).strip().lower()
        result.at[idx] = _SENTIMENT_TEXT_MAP.get(label, 0.0)
    return result.fillna(0.0)


def _parse_views(series: pd.Series) -> pd.Series:
    """Normalize mixed-format view strings to numeric values.

    Supports values like "47浏览", "1,234", "1.2w", "3千", "2.5万".
    """

    parsed: list[float | None] = []
    for raw in series.astype(str):
        text = raw.strip().lower().replace(",", "")
        if not text or text in {"nan", "none", "null"}:
            parsed.append(None)
            continue

        match = _VIEWS_PATTERN.search(text)
        if not match:
            parsed.append(None)
            continue

        number = float(match.group("number"))
        unit = (match.group("unit") or "").lower()
        if unit in {"万", "w"}:
            number *= 10000
        elif unit in {"千", "k"}:
            number *= 1000
        parsed.append(number)

    return pd.Series(parsed, index=series.index, dtype="float64")


def _build_heat_score(df: pd.DataFrame) -> pd.Series:
    """Relative heat score = views / mean(views) within this sampled time window."""
    views = pd.to_numeric(df["views"], errors="coerce").fillna(0.0)
    if float(views.max()) <= 0:
        raise ValueError("浏览量字段全部为 0，无法计算热度。")
    avg_views = float(views.mean()) if len(views) else 0.0
    if avg_views <= 0:
        return pd.Series([0.0] * len(views), index=df.index)
    return (views / avg_views).round(4)


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    result = df.copy()
    result["title"] = result["title"].fillna("").astype(str)
    result["content"] = result["content"].fillna("").astype(str)
    result["created_at"] = pd.to_datetime(result["created_at"], errors="coerce", utc=True)
    result = result.dropna(subset=["created_at"])
    if result.empty:
        raise ValueError("清洗后没有可用数据，请检查发布时间列格式。")

    text_for_category = result["title"] + " " + result["content"]
    result["category"] = text_for_category.apply(_derive_category)

    parsed_views = _parse_views(result["views"])
    if not parsed_views.notna().any():
        raise ValueError("浏览量字段无法解析为数值，无法计算热度。")
    result["views"] = parsed_views.fillna(0.0)

    result["heat_score"] = _build_heat_score(result)
    result["date"] = result["created_at"].dt.date.astype(str)

    heat_bins = [float("-inf"), 0.5, 1.5, float("inf")]
    heat_labels = ["low", "medium", "high"]
    result["heat_bucket"] = pd.cut(result["heat_score"], bins=heat_bins, labels=heat_labels)

    sentiment_numeric = _parse_sentiment(result["sentiment"])
    result["sentiment_cat"] = sentiment_numeric.apply(
        lambda s: "positive" if s > 0 else ("negative" if s < 0 else "neutral")
    )

    return result


def aggregate_report(df: pd.DataFrame, version: str) -> dict[str, Any]:
    total_posts = int(len(df))
    avg_heat = float(df["heat_score"].mean()) if total_posts else 0.0
    issue_ratio = float((df["category"] == "issue").mean()) if total_posts else 0.0

    category_agg = (
        df.groupby("category", as_index=False)
        .agg(count=("title", "count"), avg_heat=("heat_score", "mean"))
        .sort_values("count", ascending=False)
    )
    category_agg["ratio"] = category_agg["count"] / total_posts if total_posts else 0

    heat_distribution = (
        df.groupby("heat_bucket", observed=False)
        .size()
        .reindex(["low", "medium", "high"], fill_value=0)
    )

    trend = (
        df.groupby("date", as_index=False)
        .agg(posts=("title", "count"), avg_heat=("heat_score", "mean"))
        .sort_values("date")
    )

    matrix_df = pd.crosstab(df["category"], df["heat_bucket"], dropna=False)
    for bucket in ["low", "medium", "high"]:
        if bucket not in matrix_df.columns:
            matrix_df[bucket] = 0
    matrix_df = matrix_df[["low", "medium", "high"]].reset_index()

    top_posts_df = df.sort_values("heat_score", ascending=False).head(10)

    # ── Sentiment distribution ──────────────────────────────────────────────
    _SENT_LABEL = {"positive": "积极", "neutral": "中性", "negative": "消极"}
    sent_counts = (
        df["sentiment_cat"]
        .value_counts()
        .reindex(["positive", "neutral", "negative"], fill_value=0)
    )
    sentiment_distribution = [
        SentimentRow(
            sentiment=key,
            label=_SENT_LABEL[key],
            count=int(cnt),
            ratio=round(int(cnt) / total_posts, 4) if total_posts else 0.0,
        )
        for key, cnt in sent_counts.items()
    ]

    # ── Category × Sentiment cross-tab ─────────────────────────────────────
    sent_matrix_df = pd.crosstab(df["category"], df["sentiment_cat"])
    for col in ["positive", "neutral", "negative"]:
        if col not in sent_matrix_df.columns:
            sent_matrix_df[col] = 0
    sent_matrix_df = sent_matrix_df[["positive", "neutral", "negative"]].reset_index()
    sent_matrix_df_display = sent_matrix_df.copy()
    sent_matrix_df_display["category"] = sent_matrix_df_display["category"].apply(_display_category)
    category_sentiment_matrix = [
        CategorySentimentRow(
            category=str(row["category"]),
            positive=int(row["positive"]),
            neutral=int(row["neutral"]),
            negative=int(row["negative"]),
        )
        for _, row in sent_matrix_df_display.iterrows()
    ]

    # ── Health metrics ──────────────────────────────────────────────────────
    negative_issue = int(
        ((df["category"] == "issue") & (df["sentiment_cat"] == "negative")).sum()
    )
    negative_community = int(
        ((df["category"] == "community_ops") & (df["sentiment_cat"] == "negative")).sum()
    )
    health_metrics = [
        HealthMetricRow(
            label="高价值信号（消极+问题求助）",
            count=negative_issue,
            ratio=round(negative_issue / max(total_posts, 1), 4),
            assessment="healthy",
        ),
        HealthMetricRow(
            label="健康度威胁（消极+闲聊）",
            count=negative_community,
            ratio=round(negative_community / max(total_posts, 1), 4),
            assessment="danger" if negative_community / max(total_posts, 1) > 0.15 else "warning",
        ),
    ]

    category_agg = category_agg.copy()
    category_agg["category"] = category_agg["category"].apply(_display_category)
    matrix_df = matrix_df.copy()
    matrix_df["category"] = matrix_df["category"].apply(_display_category)
    top_posts_df = top_posts_df.copy()
    top_posts_df["category"] = top_posts_df["category"].apply(_display_category)
    report_df = df.copy()
    report_df["category"] = report_df["category"].apply(_display_category)

    # ── LLM structured report sections ─────────────────────────────────────
    report_sections, report_narratives = generate_report_content(
        df=report_df,
        category_agg=category_agg,
        sent_counts=sent_counts,
        health_metrics=health_metrics,
        total_posts=total_posts,
    )
    insights_markdown = "\n\n".join(
        [
            report_sections.summary,
            report_sections.content_structure,
            report_sections.health_assessment,
            report_sections.cross_insights,
            report_sections.action_strategy,
        ]
    )

    payload = ReportPayloadV2(
        version=version,
        generated_at=datetime.now(timezone.utc).isoformat(),
        summary_metrics=[
            KPI(key="total_posts", label="帖子总数", value=total_posts),
            KPI(key="avg_heat", label="平均热度", value=round(avg_heat, 2)),
            KPI(key="issue_ratio", label="问题求助占比", value=round(issue_ratio, 4), unit="ratio"),
            KPI(
                key="negative_ratio",
                label="消极情感占比",
                value=round(int(sent_counts.get("negative", 0)) / max(total_posts, 1), 4),
                unit="ratio",
            ),
        ],
        category_table=[
            CategoryRow(
                category=str(row["category"]),
                count=int(row["count"]),
                ratio=round(float(row["ratio"]), 4),
                avg_heat=round(float(row["avg_heat"]), 2),
            )
            for _, row in category_agg.iterrows()
        ],
        heat_distribution=[
            HeatRow(bucket=str(bucket), count=int(count)) for bucket, count in heat_distribution.items()
        ],
        trend_series=[
            TrendPoint(date=str(row["date"]), posts=int(row["posts"]), avg_heat=round(float(row["avg_heat"]), 2))
            for _, row in trend.iterrows()
        ],
        category_heat_matrix=[
            CrossTabRow(
                category=str(row["category"]),
                low=int(row["low"]),
                medium=int(row["medium"]),
                high=int(row["high"]),
            )
            for _, row in matrix_df.iterrows()
        ],
        top_posts=[
            TopPostRow(
                title=str(row["title"]),
                category=str(row["category"]),
                heat=round(float(row["heat_score"]), 2),
                created_at=str(row["created_at"]),
            )
            for _, row in top_posts_df.iterrows()
        ],
        insights_markdown=insights_markdown,
        metadata={"pipeline": "backend-owned", "schema_version": "2.0"},
        sentiment_distribution=sentiment_distribution,
        category_sentiment_matrix=category_sentiment_matrix,
        health_metrics=health_metrics,
        report_sections=report_sections,
        report_narratives=report_narratives,
    )
    return payload.model_dump()
