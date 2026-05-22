from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import logging
from json import JSONDecodeError
from typing import Any

import pandas as pd

from app.core.config import OPENAI_API_KEY, OPENAI_BASE_URL, OPENAI_MODEL
from app.schemas.report import (
	ActionItem,
	DashboardCaptions,
	HealthMetricRow,
	NoticeBox,
	ReportNarratives,
	ReportSections,
	SummaryCallout,
)

logger = logging.getLogger(__name__)

try:
	from openai import APIConnectionError, OpenAI
except Exception:  # pragma: no cover
	APIConnectionError = Exception  # type: ignore[assignment]
	OpenAI = None  # type: ignore[assignment]

REQUIRED_SECTION_KEYS = (
	"summary",
	"content_structure",
	"health_assessment",
	"cross_insights",
	"action_strategy",
)
REQUIRED_ROOT_KEYS = REQUIRED_SECTION_KEYS + (
	"summary_callouts",
	"dashboard_captions",
	"content_structure_notice",
	"health_risk_notice",
	"cross_insight_notice",
	"action_items",
)
REQUIRED_DASHBOARD_KEYS = (
	"category_distribution",
	"sentiment_distribution",
	"heat_distribution",
	"trend_series",
	"category_sentiment_matrix",
	"category_heat_matrix",
)
VALID_TONES = {"trend", "momentum", "signal", "risk", "opportunity", "action", "warning"}
TONE_ALIASES = {
	"danger": "risk",
	"critical": "risk",
	"negative": "risk",
	"risky": "risk",
	"warning": "warning",
	"warn": "warning",
	"alert": "warning",
	"caution": "warning",
	"预警": "warning",
	"告警": "warning",
	"警示": "warning",
	"risk": "risk",
	"signal": "signal",
	"insight": "signal",
	"info": "signal",
	"提示": "signal",
	"信号": "signal",
	"opportunity": "opportunity",
	"positive": "opportunity",
	"机会": "opportunity",
	"action": "action",
	"recommendation": "action",
	"strategy": "action",
	"建议": "action",
	"行动": "action",
	"trend": "trend",
	"趋势": "trend",
	"momentum": "momentum",
	"动量": "momentum",
}
NOTICE_TONE_DEFAULTS = {
	"content_structure_notice": "warning",
	"health_risk_notice": "risk",
	"cross_insight_notice": "signal",
}
LLM_BLOCK_SPECS = (
	("summary_text_zone", ("summary",)),
	("summary_callouts_zone", ("summary_callouts",)),
	("dashboard_category_distribution_zone", ("category_distribution",)),
	("dashboard_sentiment_distribution_zone", ("sentiment_distribution",)),
	("dashboard_heat_distribution_zone", ("heat_distribution",)),
	("dashboard_trend_series_zone", ("trend_series",)),
	("dashboard_category_sentiment_matrix_zone", ("category_sentiment_matrix",)),
	("dashboard_category_heat_matrix_zone", ("category_heat_matrix",)),
	("content_text_zone", ("content_structure",)),
	("content_notice_zone", ("content_structure_notice",)),
	("health_text_zone", ("health_assessment",)),
	("health_notice_zone", ("health_risk_notice",)),
	("cross_text_zone", ("cross_insights",)),
	("cross_notice_zone", ("cross_insight_notice",)),
	("action_strategy_zone", ("action_strategy",)),
	("action_items_zone", ("action_items",)),
)
LLM_BLOCK_KEY_MAP = {name: keys for name, keys in LLM_BLOCK_SPECS}
LLM_MAX_WORKERS = 6


class LLMGenerationError(RuntimeError):
	pass


def _preview_text(text: str, limit: int = 500) -> str:
	"""Return a single-line preview for logging malformed payloads."""
	compact = " ".join(text.split())
	if len(compact) <= limit:
		return compact
	return f"{compact[:limit]}...(truncated)"


def _safe_json_loads(text: str) -> dict[str, Any]:
	text = text.strip()
	if text.startswith("```"):
		text = text.split("\n", 1)[1]
		text = text.rsplit("```", 1)[0]
	try:
		return json.loads(text)
	except JSONDecodeError:
		start = text.find("{")
		end = text.rfind("}")
		if start >= 0 and end > start:
			return json.loads(text[start : end + 1])
		raise


def _require_text(payload: dict[str, Any], key: str) -> str:
	value = payload.get(key)
	if isinstance(value, list):
		lines = [str(item).strip() for item in value if str(item).strip()]
		if lines:
			value = "\n".join(f"- {line}" for line in lines)
	if not isinstance(value, str) or not value.strip():
		raise LLMGenerationError(f"LLM 返回内容缺少必要字段: {key}")
	return value.strip()


def _normalize_tone(value: Any) -> str | None:
	if not isinstance(value, str):
		return None
	normalized = value.strip().lower()
	if normalized in VALID_TONES:
		return normalized
	return TONE_ALIASES.get(normalized)


def _require_tone(value: Any, field_name: str, *, fallback: str | None = None) -> str:
	normalized = _normalize_tone(value)
	if normalized is not None:
		return normalized
	if fallback is not None:
		return fallback
	raise LLMGenerationError(f"LLM 返回字段 {field_name} 的 tone 非法")


def _validate_sections(payload: dict[str, Any]) -> ReportSections:
	return ReportSections(
		summary=_require_text(payload, "summary"),
		content_structure=_require_text(payload, "content_structure"),
		health_assessment=_require_text(payload, "health_assessment"),
		cross_insights=_require_text(payload, "cross_insights"),
		action_strategy=_require_text(payload, "action_strategy"),
	)


def _validate_summary_callouts(payload: dict[str, Any]) -> list[SummaryCallout]:
	raw_items = payload.get("summary_callouts")
	if not isinstance(raw_items, list) or len(raw_items) < 3:
		raise LLMGenerationError("LLM 返回的 summary_callouts 不完整")

	items: list[SummaryCallout] = []
	for index, item in enumerate(raw_items):
		if not isinstance(item, dict):
			raise LLMGenerationError(f"summary_callouts[{index}] 不是对象")
		items.append(
			SummaryCallout(
				icon=_require_text(item, "icon"),
				title=_require_text(item, "title"),
				body=_require_text(item, "body"),
				tone=_require_tone(item.get("tone"), f"summary_callouts[{index}].tone", fallback="signal"),
				highlight=str(item.get("highlight", "")).strip(),
			)
		)
	return items


def _validate_dashboard_captions(payload: dict[str, Any]) -> DashboardCaptions:
	raw = payload.get("dashboard_captions")
	if not isinstance(raw, dict):
		raise LLMGenerationError("LLM 返回的 dashboard_captions 不完整")
	missing = [key for key in REQUIRED_DASHBOARD_KEYS if not isinstance(raw.get(key), str) or not raw.get(key, "").strip()]
	if missing:
		raise LLMGenerationError(f"LLM 返回的 dashboard_captions 缺少字段: {', '.join(missing)}")
	return DashboardCaptions(**{key: raw[key].strip() for key in REQUIRED_DASHBOARD_KEYS})


def _validate_notice(raw: Any, field_name: str) -> NoticeBox:
	if not isinstance(raw, dict):
		raise LLMGenerationError(f"LLM 返回的 {field_name} 不完整")
	return NoticeBox(
		title=_require_text(raw, "title"),
		body=_require_text(raw, "body"),
		tone=_require_tone(raw.get("tone"), f"{field_name}.tone", fallback=NOTICE_TONE_DEFAULTS.get(field_name)),
	)


def _validate_action_items(payload: dict[str, Any]) -> list[ActionItem]:
	raw_items = payload.get("action_items")
	if not isinstance(raw_items, list) or len(raw_items) < 3:
		raise LLMGenerationError("LLM 返回的 action_items 不完整")

	items: list[ActionItem] = []
	for index, item in enumerate(raw_items):
		if not isinstance(item, dict):
			raise LLMGenerationError(f"action_items[{index}] 不是对象")
		items.append(
			ActionItem(
				priority=_require_text(item, "priority"),
				tone=_require_tone(item.get("tone"), f"action_items[{index}].tone", fallback="action"),
				title=_require_text(item, "title"),
				description=_require_text(item, "description"),
			)
		)
	return items


def _validate_narratives(payload: dict[str, Any]) -> ReportNarratives:
	return ReportNarratives(
		summary_callouts=_validate_summary_callouts(payload),
		dashboard_captions=_validate_dashboard_captions(payload),
		content_structure_notice=_validate_notice(payload.get("content_structure_notice"), "content_structure_notice"),
		health_risk_notice=_validate_notice(payload.get("health_risk_notice"), "health_risk_notice"),
		cross_insight_notice=_validate_notice(payload.get("cross_insight_notice"), "cross_insight_notice"),
		action_items=_validate_action_items(payload),
	)


def _build_prompt_context(
	df: pd.DataFrame,
	category_agg: pd.DataFrame,
	sent_counts: pd.Series,
	health_metrics: list[HealthMetricRow],
	total_posts: int,
) -> str:
	time_start = df["created_at"].min()
	time_end = df["created_at"].max()
	sample_days = int(df["date"].nunique())
	weekday_posts = int((df["created_at"].dt.dayofweek < 5).sum())
	weekend_posts = int((df["created_at"].dt.dayofweek >= 5).sum())
	avg_views = float(pd.to_numeric(df["views"], errors="coerce").fillna(0).mean()) if total_posts else 0.0

	top_categories = category_agg.sort_values("count", ascending=False).head(6)
	category_lines = "\n".join(
		f"- {row['category']}: 数量 {int(row['count'])}，占比 {float(row['ratio']):.2%}，平均热度 {float(row['avg_heat']):.2f}"
		for _, row in top_categories.iterrows()
	)

	heat_counts = df["heat_bucket"].astype(str).value_counts().reindex(["low", "medium", "high"], fill_value=0)
	heat_lines = "\n".join(
		f"- {bucket}: {int(count)} 篇，占比 {int(count) / max(total_posts, 1):.2%}"
		for bucket, count in heat_counts.items()
	)

	category_sentiment = pd.crosstab(df["category"], df["sentiment_cat"])
	for col in ["positive", "neutral", "negative"]:
		if col not in category_sentiment.columns:
			category_sentiment[col] = 0
	category_sentiment = category_sentiment[["positive", "neutral", "negative"]]
	category_sentiment_lines = "\n".join(
		f"- {index}: 积极 {int(row['positive'])} / 中性 {int(row['neutral'])} / 消极 {int(row['negative'])}"
		for index, row in category_sentiment.iterrows()
	)

	category_heat = pd.crosstab(df["category"], df["heat_bucket"], dropna=False)
	for col in ["low", "medium", "high"]:
		if col not in category_heat.columns:
			category_heat[col] = 0
	category_heat = category_heat[["low", "medium", "high"]]
	category_heat_lines = "\n".join(
		f"- {index}: 低热 {int(row['low'])} / 中热 {int(row['medium'])} / 高热 {int(row['high'])}"
		for index, row in category_heat.iterrows()
	)

	top_posts = df.sort_values("heat_score", ascending=False).head(5)
	top_post_lines = "\n".join(
		f"- 标题：{row['title']} | 分类：{row['category']} | 情感：{row['sentiment_cat']} | 浏览量：{row['views']} | 热度：{float(row['heat_score']):.2f}"
		for _, row in top_posts.iterrows()
	)
	sentiment_lines = "\n".join(
		f"- {label}: {int(sent_counts.get(key, 0))} 篇，占比 {int(sent_counts.get(key, 0)) / max(total_posts, 1):.2%}"
		for key, label in [("negative", "消极"), ("neutral", "中性"), ("positive", "积极")]
	)
	health_lines = "\n".join(
		f"- {metric.label}: {metric.count} 篇，占比 {metric.ratio:.2%}，评估 {metric.assessment}"
		for metric in health_metrics
	)

	return f"""
你是一位开发者社区数据分析专家，擅长从小样本时间片段中提取有意义洞察，并处理社区信号偏差。

全局约束：
1. 所有结论必须限定为“在该时间段内”，不得外推到整体社区。
2. 负面情感不等于不健康，需按“情感 × 社区价值”双轴解释。
3. “负面+问题反馈”视为高价值信号；“负面+闲聊/纯抱怨”视为风险信号。
4. 数据量少于 10 条时必须显式提示样本较小。
5. 只允许引用下面给出的真实数据，不得编造。
6. 输出必须是合法 JSON，不得包含代码块或解释文字。

数据面板：
- 样本总帖子数：{total_posts}
- 样本时间范围：{time_start.strftime('%Y-%m-%d')} 至 {time_end.strftime('%Y-%m-%d')}
- 覆盖天数：{sample_days} 天
- 工作日发帖量：{weekday_posts}
- 周末发帖量：{weekend_posts}
- 平均浏览量：{avg_views:.2f}

分类概览：
{category_lines}

情感分布：
{sentiment_lines}

热度层级分布：
{heat_lines}

分类 × 情感交叉矩阵：
{category_sentiment_lines}

分类 × 热度层级交叉矩阵：
{category_heat_lines}

健康度指标：
{health_lines}

高热帖子样本：
{top_post_lines}
""".strip()


def _build_block_prompt(base_context: str, block_name: str) -> str:
	if block_name == "summary_text_zone":
		return (
			base_context
			+ "\n\n任务：只生成摘要正文。仅返回 JSON：{\"summary\":\"...\"}。"
			+ "\n- summary：3-4 句中文，必须包含时间段说明、最突出内容类型、健康度判断、偏差提示。"
			+ "\n- 不要输出列表，不要重复原始统计表。"
		)
	if block_name == "summary_callouts_zone":
		return (
			base_context
			+ "\n\n任务：只生成摘要提示卡。仅返回 JSON：{\"summary_callouts\":[...]}。"
			+ "\n- 产出 3 条，每项字段必须为 icon/title/body/tone/highlight。"
			+ "\n- tone 仅可使用 trend、momentum、signal、risk、opportunity、action、warning。"
			+ "\n- 每条 body 控制在 1 句内，highlight 尽量短。"
		)
	if block_name == "dashboard_category_distribution_zone":
		return (
			base_context
			+ "\n\n任务：只生成分类分布图注。仅返回 JSON：{\"category_distribution\":\"...\"}。"
			+ "\n- 1-2 句中文，强调讨论重心和集中度。"
		)
	if block_name == "dashboard_sentiment_distribution_zone":
		return (
			base_context
			+ "\n\n任务：只生成情感分布图注。仅返回 JSON：{\"sentiment_distribution\":\"...\"}。"
			+ "\n- 1-2 句中文，必须说明负面情感不能直接等于社区不健康。"
		)
	if block_name == "dashboard_heat_distribution_zone":
		return (
			base_context
			+ "\n\n任务：只生成热度层级图注。仅返回 JSON：{\"heat_distribution\":\"...\"}。"
			+ "\n- 1-2 句中文，强调注意力是否集中。"
		)
	if block_name == "dashboard_trend_series_zone":
		return (
			base_context
			+ "\n\n任务：只生成时间趋势图注。仅返回 JSON：{\"trend_series\":\"...\"}。"
			+ "\n- 1-2 句中文，强调工作日/周末差异或阶段波动。"
		)
	if block_name == "dashboard_category_sentiment_matrix_zone":
		return (
			base_context
			+ "\n\n任务：只生成分类×情感矩阵图注。仅返回 JSON：{\"category_sentiment_matrix\":\"...\"}。"
			+ "\n- 1-2 句中文，优先指出高价值信号与风险信号落在哪些分类。"
		)
	if block_name == "dashboard_category_heat_matrix_zone":
		return (
			base_context
			+ "\n\n任务：只生成分类×热度矩阵图注。仅返回 JSON：{\"category_heat_matrix\":\"...\"}。"
			+ "\n- 1-2 句中文，指出高热内容最集中在哪些分类。"
		)
	if block_name == "content_text_zone":
		return (
			base_context
			+ "\n\n任务：只生成内容结构分析正文。仅返回 JSON：{\"content_structure\":\"...\"}。"
			+ "\n- 使用中文 Markdown，强调分类占比、类型集中度和样本偏差。"
		)
	if block_name == "content_notice_zone":
		return (
			base_context
			+ "\n\n任务：只生成内容结构提示框。仅返回 JSON：{\"content_structure_notice\":{...}}。"
			+ "\n- 对象字段必须为 title/body/tone。tone 仅可使用 trend、momentum、signal、risk、opportunity、action、warning。"
			+ "\n- title 不超过 8 个字，body 1 句。"
		)
	if block_name == "health_text_zone":
		return (
			base_context
			+ "\n\n任务：只生成健康度评估正文。仅返回 JSON：{\"health_assessment\":\"...\"}。"
			+ "\n- 使用中文 Markdown，必须体现双轴模型，并明确高价值信号与风险信号。"
		)
	if block_name == "health_notice_zone":
		return (
			base_context
			+ "\n\n任务：只生成健康度提示框。仅返回 JSON：{\"health_risk_notice\":{...}}。"
			+ "\n- 对象字段必须为 title/body/tone。tone 优先使用 risk 或 warning。"
			+ "\n- title 不超过 8 个字，body 1 句。"
		)
	if block_name == "cross_text_zone":
		return (
			base_context
			+ "\n\n任务：只生成深度交叉洞察正文。仅返回 JSON：{\"cross_insights\":\"...\"}。"
			+ "\n- 给出 2-3 个关键发现，优先覆盖“情感×类型”“热度层级×类别”。"
		)
	if block_name == "cross_notice_zone":
		return (
			base_context
			+ "\n\n任务：只生成交叉洞察提示框。仅返回 JSON：{\"cross_insight_notice\":{...}}。"
			+ "\n- 对象字段必须为 title/body/tone。tone 优先使用 signal、trend 或 warning。"
			+ "\n- title 不超过 8 个字，body 1 句。"
		)
	if block_name == "action_strategy_zone":
		return (
			base_context
			+ "\n\n任务：只生成行动策略正文。仅返回 JSON：{\"action_strategy\":\"...\"}。"
			+ "\n- 使用中文 Markdown，给出可执行的行动路径，不要空泛口号。"
		)
	if block_name == "action_items_zone":
		return (
			base_context
			+ "\n\n任务：只生成行动项列表。仅返回 JSON：{\"action_items\":[...]}。"
			+ "\n- 产出 4 条，每项字段必须为 priority/tone/title/description。"
			+ "\n- tone 仅可使用 trend、momentum、signal、risk、opportunity、action、warning。"
			+ "\n- priority 使用 P0/P1/P2。"
		)
	raise LLMGenerationError(f"未知的分析分区: {block_name}")


def _llm_json(
	client: Any,
	prompt: str,
	*,
	block_name: str,
	retries: int = 3,
) -> dict[str, Any]:
	last_error: Exception | None = None
	current_prompt = prompt
	for attempt in range(1, retries + 1):
		try:
			response = client.chat.completions.create(
				model=OPENAI_MODEL,
				messages=[
					{"role": "system", "content": "你是中文社区健康度分析专家，只能返回合法 JSON。"},
					{"role": "user", "content": current_prompt},
				],
				temperature=0.2,
				response_format={"type": "json_object"},
			)
			raw = response.choices[0].message.content or "{}"
			finish_reason = getattr(response.choices[0], "finish_reason", "unknown")
			logger.info(
				"LLM block response received: block=%s attempt=%s chars=%s finish_reason=%s",
				block_name,
				attempt,
				len(raw),
				finish_reason,
			)
			return _safe_json_loads(raw)
		except (APIConnectionError, JSONDecodeError, KeyError, IndexError) as exc:
			last_error = exc
			finish_reason = "unknown"
			if "response" in locals() and getattr(response, "choices", None):
				finish_reason = str(getattr(response.choices[0], "finish_reason", "unknown"))
			logger.warning(
				"LLM block failed: block=%s attempt=%s/%s error=%s finish_reason=%s",
				block_name,
				attempt,
				retries,
				exc,
				finish_reason,
			)
			if "raw" in locals() and isinstance(raw, str):
				logger.warning(
					"LLM malformed payload preview: block=%s attempt=%s payload=%s",
					block_name,
					attempt,
					_preview_text(raw),
				)
			if finish_reason == "length":
				current_prompt = (
					prompt
					+ "\n\n重试要求：输出更短，只保留请求字段，不要补充解释，每个字符串尽量简洁。"
				)
				logger.info(
					"LLM block retry with shorter-output constraint: block=%s",
					block_name,
				)
	if last_error:
		raise LLMGenerationError(f"LLM 分区调用失败[{block_name}]: {last_error}") from last_error
	raise LLMGenerationError("LLM 分区调用失败")


def _build_openai_client() -> Any:
	if OpenAI is None:
		raise LLMGenerationError("OpenAI SDK 不可用")
	return OpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_BASE_URL)


def _fetch_block_payload(base_context: str, block_name: str) -> dict[str, Any]:
	client = _build_openai_client()
	prompt = _build_block_prompt(base_context, block_name)
	block_data = _llm_json(client, prompt, block_name=block_name)
	if not isinstance(block_data, dict):
		raise LLMGenerationError(f"LLM 分区返回非对象: {block_name}")
	expected_keys = LLM_BLOCK_KEY_MAP[block_name]
	missing = [key for key in expected_keys if key not in block_data]
	if missing:
		raise LLMGenerationError(f"LLM 分区返回缺少字段[{block_name}]: {', '.join(missing)}")
	return {key: block_data[key] for key in expected_keys}


def _llm_content(
	df: pd.DataFrame,
	category_agg: pd.DataFrame,
	sent_counts: pd.Series,
	health_metrics: list[HealthMetricRow],
	total_posts: int,
) -> tuple[ReportSections, ReportNarratives]:
	if OpenAI is None:
		raise LLMGenerationError("OpenAI SDK 不可用")

	base_context = _build_prompt_context(df, category_agg, sent_counts, health_metrics, total_posts)
	assembled: dict[str, Any] = {}

	with ThreadPoolExecutor(max_workers=min(LLM_MAX_WORKERS, len(LLM_BLOCK_SPECS))) as executor:
		future_map = {
			executor.submit(_fetch_block_payload, base_context, block_name): block_name
			for block_name, _ in LLM_BLOCK_SPECS
		}
		for future in as_completed(future_map):
			block_name = future_map[future]
			block_data = future.result()
			logger.info("LLM block merged: block=%s keys=%s", block_name, ",".join(block_data.keys()))
			assembled.update(block_data)

	assembled["dashboard_captions"] = {
		key: _require_text(assembled, key) for key in REQUIRED_DASHBOARD_KEYS
	}

	missing = [key for key in REQUIRED_ROOT_KEYS if key not in assembled]
	if missing:
		raise LLMGenerationError(f"LLM 返回内容缺少必要根字段: {', '.join(missing)}")

	return _validate_sections(assembled), _validate_narratives(assembled)


def generate_report_content(
	df: pd.DataFrame,
	category_agg: pd.DataFrame,
	sent_counts: pd.Series,
	health_metrics: list[HealthMetricRow],
	total_posts: int,
) -> tuple[ReportSections, ReportNarratives]:
	if df.empty:
		raise ValueError("清洗后没有可用于分析的有效数据行。")

	if not OPENAI_API_KEY:
		raise LLMGenerationError("OpenAI/DeepSeek API Key 未配置，无法生成 LLM 分析报告。")

	try:
		return _llm_content(df, category_agg, sent_counts, health_metrics, total_posts)
	except LLMGenerationError:
		raise
	except Exception as exc:
		logger.exception("LLM call failed")
		raise LLMGenerationError(f"LLM 调用失败: {exc}") from exc

