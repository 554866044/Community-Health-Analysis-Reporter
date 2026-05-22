export type KPI = {
  key: string;
  label: string;
  value: number;
  unit?: string;
};

export type CategoryRow = {
  category: string;
  count: number;
  ratio: number;
  avg_heat: number;
};

export type HeatRow = {
  bucket: string;
  count: number;
};

export type TrendPoint = {
  date: string;
  posts: number;
  avg_heat: number;
};

export type CrossTabRow = {
  category: string;
  low: number;
  medium: number;
  high: number;
};

export type TopPostRow = {
  title: string;
  category: string;
  heat: number;
  created_at: string;
};

export type SentimentRow = {
  sentiment: string;
  label: string;
  count: number;
  ratio: number;
};

export type CategorySentimentRow = {
  category: string;
  positive: number;
  neutral: number;
  negative: number;
};

export type HealthMetricRow = {
  label: string;
  count: number;
  ratio: number;
  assessment: string;
};

export type ReportSections = {
  summary: string;
  content_structure: string;
  health_assessment: string;
  cross_insights: string;
  action_strategy: string;
};

export type SummaryCallout = {
  icon: string;
  title: string;
  body: string;
  tone: string;
  highlight: string;
};

export type DashboardCaptions = {
  category_distribution: string;
  sentiment_distribution: string;
  heat_distribution: string;
  trend_series: string;
  category_sentiment_matrix: string;
  category_heat_matrix: string;
};

export type NoticeBox = {
  title: string;
  body: string;
  tone: string;
};

export type ActionItem = {
  priority: string;
  tone: string;
  title: string;
  description: string;
};

export type ReportNarratives = {
  summary_callouts: SummaryCallout[];
  dashboard_captions: DashboardCaptions;
  content_structure_notice: NoticeBox;
  health_risk_notice: NoticeBox;
  cross_insight_notice: NoticeBox;
  action_items: ActionItem[];
};

export type ReportPayload = {
  version: string;
  generated_at: string;
  summary_metrics: KPI[];
  category_table: CategoryRow[];
  heat_distribution: HeatRow[];
  trend_series: TrendPoint[];
  category_heat_matrix: CrossTabRow[];
  top_posts: TopPostRow[];
  insights_markdown: string;
  sentiment_distribution: SentimentRow[];
  category_sentiment_matrix: CategorySentimentRow[];
  health_metrics: HealthMetricRow[];
  report_sections: ReportSections;
  report_narratives: ReportNarratives;
  metadata: Record<string, string>;
};

export type ReportHistoryItem = {
  version: string;
  generated_at: string;
  source: string;
  source_label: string;
  date_range_start: string;
  date_range_end: string;
};
