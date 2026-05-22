import { useEffect, useMemo, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { connectReportSocket, fetchLatestReport, fetchReport, fetchReportHistory, queryReport, uploadCsv } from "./api";
import { ReportHistoryItem, ReportPayload } from "./types/report";

const SECTION_ITEMS = [
  { id: "summary", label: "摘要" },
  { id: "dashboard", label: "数据仪表盘" },
  { id: "content-structure", label: "内容结构分析" },
  { id: "health-assessment", label: "健康度评估" },
  { id: "cross-insight", label: "深度交叉洞察" },
  { id: "actions", label: "行动策略" },
  { id: "top-posts", label: "高热帖子" },
] as const;

const HEAT_COLORS: Record<string, string> = {
  low: "#d8c8ad",
  medium: "#a9c3b0",
  high: "#d97757",
};

const SENTIMENT_COLORS: Record<string, string> = {
  positive: "#438730",
  neutral: "#2f6fb3",
  negative: "#c4291c",
};

const HEAT_LABELS: Record<string, string> = {
  low: "低热度",
  medium: "中热度",
  high: "高热度",
};

const ASSESSMENT_LABELS: Record<string, string> = {
  healthy: "健康指标",
  warning: "观察信号",
  danger: "风险信号",
};

const CATEGORY_COLORS = ["#438730", "#2f6fb3", "#b54708", "#6941c6", "#c4291c", "#0f766e"];

function formatPercent(value: number): string {
  return `${(value * 100).toFixed(2)}%`;
}

function formatAssessmentClass(value: string): string {
  if (value === "healthy") {
    return "assessment-healthy";
  }
  if (value === "danger") {
    return "assessment-danger";
  }
  return "assessment-warning";
}

function formatToneClass(value: string): string {
  if (["risk", "warning"].includes(value)) {
    return "risk";
  }
  if (value === "trend") {
    return "trend";
  }
  if (value === "momentum") {
    return "momentum";
  }
  if (value === "opportunity") {
    return "opportunity";
  }
  if (value === "action") {
    return "action";
  }
  return "signal";
}

function formatNoticeClass(value: string): string {
  if (value === "risk") {
    return "risk-box";
  }
  if (["warning", "action"].includes(value)) {
    return "warning-box";
  }
  return "callout-panel compact";
}

function scrollToSection(sectionId: string): void {
  document.getElementById(sectionId)?.scrollIntoView({ behavior: "smooth", block: "start" });
}

type ProgressState = {
  active: boolean;
  phase: "idle" | "uploading" | "analysis";
  stage: string;
  percent: number;
  message: string;
};

function createRequestId(): string {
  return globalThis.crypto?.randomUUID?.() ?? `req-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function formatDateTimeInput(value: Date): string {
  const offset = value.getTimezoneOffset();
  const local = new Date(value.getTime() - offset * 60 * 1000);
  return local.toISOString().slice(0, 16);
}

function formatHistoryLabel(item: ReportHistoryItem): string {
  const generatedAt = new Date(item.generated_at).toLocaleString("zh-CN");
  if (item.date_range_start && item.date_range_end) {
    return `${item.source_label} · ${generatedAt} · ${new Date(item.date_range_start).toLocaleString("zh-CN")} - ${new Date(item.date_range_end).toLocaleString("zh-CN")}`;
  }
  return `${item.source_label} · ${generatedAt} · ${item.version}`;
}

function App() {
  const [report, setReport] = useState<ReportPayload | null>(null);
  const [reportHistory, setReportHistory] = useState<ReportHistoryItem[]>([]);
  const [selectedVersion, setSelectedVersion] = useState<string>("");
  const [queryStart, setQueryStart] = useState(() => formatDateTimeInput(new Date(Date.now() - 7 * 24 * 60 * 60 * 1000)));
  const [queryEnd, setQueryEnd] = useState(() => formatDateTimeInput(new Date()));
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [activeSection, setActiveSection] = useState<string>("summary");
  const [progress, setProgress] = useState<ProgressState>({
    active: false,
    phase: "idle",
    stage: "idle",
    percent: 0,
    message: "",
  });
  const activeRequestIdRef = useRef<string | null>(null);

  const refreshHistory = async (nextSelectedVersion?: string) => {
    const history = await fetchReportHistory();
    setReportHistory(history);
    const fallbackVersion = nextSelectedVersion || history[0]?.version || "";
    setSelectedVersion((current) => current || fallbackVersion);
    return history;
  };

  useEffect(() => {
    const load = async () => {
      try {
        const [latest, history] = await Promise.all([
          fetchLatestReport().catch(() => null),
          fetchReportHistory().catch(() => [] as ReportHistoryItem[]),
        ]);
        setReport(latest);
        setReportHistory(history);
        setSelectedVersion(latest?.version ?? history[0]?.version ?? "");
      } catch (err) {
        setError((err as Error).message);
      } finally {
        setLoading(false);
      }
    };

    void load();

    const ws = connectReportSocket(
      async (event) => {
        if (event.request_id && activeRequestIdRef.current === event.request_id) {
          return;
        }

        try {
          const latest = await fetchLatestReport();
          setReport(latest);
          await refreshHistory(latest.version);
        } catch {
          // ignore live-refresh failures
        }
      },
      (event) => {
        if (!activeRequestIdRef.current || event.request_id !== activeRequestIdRef.current) {
          return;
        }

        setProgress({
          active: true,
          phase: event.stage === "received" ? "uploading" : "analysis",
          stage: event.stage,
          percent: event.percent,
          message: event.message,
        });
      },
      (event) => {
        if (!activeRequestIdRef.current || event.request_id !== activeRequestIdRef.current) {
          return;
        }

        activeRequestIdRef.current = null;
        setUploading(false);
        setProgress({
          active: false,
          phase: "idle",
          stage: "failed",
          percent: 0,
          message: "",
        });
        setReport(null);
        setError(event.message);
      },
    );

    return () => ws.close();
  }, []);

  useEffect(() => {
    if (!report) {
      return undefined;
    }

    const observedSections = SECTION_ITEMS
      .map((section) => document.getElementById(section.id))
      .filter((section): section is HTMLElement => section !== null);

    if (observedSections.length === 0) {
      return undefined;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        const visibleEntry = entries.find((entry) => entry.isIntersecting);
        if (visibleEntry?.target.id) {
          setActiveSection(visibleEntry.target.id);
        }
      },
      {
        root: null,
        rootMargin: "-20% 0px -65% 0px",
        threshold: 0,
      },
    );

    observedSections.forEach((section) => observer.observe(section));

    return () => observer.disconnect();
  }, [report]);

  const metricsMap = useMemo(() => {
    const map = new Map<string, number>();
    report?.summary_metrics.forEach((item) => map.set(item.key, item.value));
    return map;
  }, [report]);

  const onUpload = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }

    const requestId = createRequestId();
    activeRequestIdRef.current = requestId;

    try {
      setUploading(true);
      setError(null);
      setProgress({
        active: true,
        phase: "uploading",
        stage: "uploading",
        percent: 0,
        message: "正在上传文件...",
      });
      const next = await uploadCsv(file, requestId, (percent) => {
        setProgress({
          active: true,
          phase: "uploading",
          stage: "uploading",
          percent,
          message: percent >= 100 ? "文件上传完成，等待后端开始分析..." : `正在上传文件... ${percent}%`,
        });
      });
      setReport(next);
      await refreshHistory(next.version);
      setSelectedVersion(next.version);
    } catch (err) {
      activeRequestIdRef.current = null;
      setReport(null);
      setError((err as Error).message);
    } finally {
      activeRequestIdRef.current = null;
      setUploading(false);
      setProgress({
        active: false,
        phase: "idle",
        stage: "idle",
        percent: 0,
        message: "",
      });
      event.target.value = "";
    }
  };

  const onQuery = async () => {
    if (!queryStart || !queryEnd) {
      setError("请选择完整的开始和结束时间。\n");
      return;
    }

    const requestId = createRequestId();
    activeRequestIdRef.current = requestId;

    try {
      setUploading(true);
      setError(null);
      setProgress({
        active: true,
        phase: "analysis",
        stage: "querying",
        percent: 10,
        message: "正在从数据库加载时间段数据...",
      });
      const next = await queryReport(queryStart, queryEnd, requestId);
      setReport(next);
      await refreshHistory(next.version);
      setSelectedVersion(next.version);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      activeRequestIdRef.current = null;
      setUploading(false);
      setProgress({
        active: false,
        phase: "idle",
        stage: "idle",
        percent: 0,
        message: "",
      });
    }
  };

  const onSelectHistory = async (version: string) => {
    setSelectedVersion(version);
    if (!version) {
      return;
    }

    try {
      setLoading(true);
      setError(null);
      const next = await fetchReport(version);
      setReport(next);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const progressOverlay = progress.active ? (
    <div className="progress-overlay" role="status" aria-live="polite">
      <div className="progress-card">
        <div className="progress-kicker">{progress.phase === "uploading" ? "文件上传中" : "报告分析中"}</div>
        <div className="progress-title">{progress.message}</div>
        <div className="progress-bar">
          <div className="progress-bar-fill" style={{ width: `${Math.max(progress.percent, 6)}%` }} />
        </div>
        <div className="progress-meta">
          <span>{progress.stage}</span>
          <span>{progress.percent}%</span>
        </div>
      </div>
    </div>
  ) : null;

  if (loading) {
    return <main className="page-shell"><div className="page-frame">正在加载最新报告...</div></main>;
  }

  if (!report) {
    return (
      <main className="page-shell">
        {progressOverlay}
        <div className="page-frame">
          <header className="hero-card">
            <div className="hero-icon">📊</div>
            <h1>社区内容健康度分析报告</h1>
            <p className="hero-subtitle">当前暂无可用报告，请先上传 CSV/XLSX，或使用下方时间段从数据库生成报告。</p>
            {error && <p className="error-inline">{error}</p>}
            <div className="hero-control-stack">
              <div className="hero-actions">
                <label className="upload-button">
                  上传数据文件
                  <input className="hidden" type="file" accept=".csv,.xlsx,.xls" disabled={uploading} onChange={onUpload} />
                </label>
              </div>
              <div className="query-panel">
                <label>
                  <span>开始时间</span>
                  <input type="datetime-local" value={queryStart} onChange={(event) => setQueryStart(event.target.value)} />
                </label>
                <label>
                  <span>结束时间</span>
                  <input type="datetime-local" value={queryEnd} onChange={(event) => setQueryEnd(event.target.value)} />
                </label>
                <button type="button" className="secondary-button" disabled={uploading} onClick={() => void onQuery()}>
                  查询数据库
                </button>
              </div>
            </div>
          </header>
        </div>
      </main>
    );
  }

  return (
    <main className="page-shell">
      {progressOverlay}
      <div className="layout">
        <nav className="floating-toc" aria-label="页面目录">
          {SECTION_ITEMS.map((section) => (
            <button
              key={section.id}
              type="button"
              className={`toc-indicator ${activeSection === section.id ? "active" : ""}`}
              onClick={() => scrollToSection(section.id)}
              aria-current={activeSection === section.id ? "true" : undefined}
              title={section.label}
            >
              <span className="toc-label">{section.label}</span>
            </button>
          ))}
        </nav>

        <button
          type="button"
          className="mobile-nav-btn"
          aria-label="打开导航目录"
          onClick={() => setMobileDrawerOpen(true)}
        >
          <span />
        </button>

        <div className={`mobile-drawer ${mobileDrawerOpen ? "active" : ""}`} aria-hidden={!mobileDrawerOpen}>
          <button type="button" className="drawer-overlay" aria-label="关闭导航" onClick={() => setMobileDrawerOpen(false)} />
          <div className="drawer-content">
            {SECTION_ITEMS.map((section) => (
              <button
                key={section.id}
                type="button"
                className="drawer-link"
                onClick={() => {
                  scrollToSection(section.id);
                  setMobileDrawerOpen(false);
                }}
              >
                {section.label}
              </button>
            ))}
          </div>
        </div>

        <div className="page-frame">
        <header className="hero-card">
          <div className="hero-icon">📊</div>
          <h1>社区内容健康度分析报告</h1>
          <p className="hero-subtitle">
            版本 {report.version} · 生成于 {new Date(report.generated_at).toLocaleString("zh-CN")}
          </p>
          <div className="hero-control-stack">
            <div className="hero-actions">
              <label className="upload-button">
                上传 CSV / XLSX
                <input className="hidden" type="file" accept=".csv,.xlsx,.xls" disabled={uploading} onChange={onUpload} />
              </label>
              <div className="query-panel inline">
                <label>
                  <span>开始时间</span>
                  <input type="datetime-local" value={queryStart} onChange={(event) => setQueryStart(event.target.value)} />
                </label>
                <label>
                  <span>结束时间</span>
                  <input type="datetime-local" value={queryEnd} onChange={(event) => setQueryEnd(event.target.value)} />
                </label>
                <button type="button" className="secondary-button" disabled={uploading} onClick={() => void onQuery()}>
                  查询数据库
                </button>
              </div>
            </div>
            <div className="history-panel">
              <label className="history-select-wrap">
                <span>历史报告</span>
                <select value={selectedVersion} onChange={(event) => void onSelectHistory(event.target.value)}>
                  {reportHistory.map((item) => (
                    <option key={item.version} value={item.version}>{formatHistoryLabel(item)}</option>
                  ))}
                </select>
              </label>
              {uploading && <span className="status-chip">{progress.message || "正在处理数据..."}</span>}
              {error && <span className="error-chip">{error}</span>}
            </div>
          </div>
          <div className="kpi-grid">
            <div className="kpi-card blue">
              <div className="kpi-label">帖子总数</div>
              <div className="kpi-value">{metricsMap.get("total_posts") ?? 0}</div>
            </div>
            <div className="kpi-card amber">
              <div className="kpi-label">问题求助占比</div>
              <div className="kpi-value">{(((metricsMap.get("issue_ratio") ?? 0) * 100)).toFixed(2)}%</div>
            </div>
            <div className="kpi-card green">
              <div className="kpi-label">平均热度</div>
              <div className="kpi-value">{(metricsMap.get("avg_heat") ?? 0).toFixed(2)}</div>
            </div>
            <div className="kpi-card red">
              <div className="kpi-label">消极情感占比</div>
              <div className="kpi-value">{(((metricsMap.get("negative_ratio") ?? 0) * 100)).toFixed(2)}%</div>
            </div>
          </div>
        </header>

        <section id="summary" className="report-section">
          <h2>摘要</h2>
          <div className="callout-panel">
            {report.report_narratives.summary_callouts.map((item) => (
              <p key={`${item.title}-${item.body}`}>
                <span className="callout-icon">{item.icon}</span>
                <strong>{item.title}：</strong>
                {item.body}
                {item.highlight && <span className={`tag ${formatToneClass(item.tone)}`}>{item.highlight}</span>}
              </p>
            ))}
          </div>
          <article className="markdown-panel"><ReactMarkdown>{report.report_sections.summary}</ReactMarkdown></article>
        </section>

        <section id="dashboard" className="report-section">
          <h2>数据仪表盘</h2>
          <div className="chart-grid two-up">
            <div className="panel-card">
              <h3>帖子分类占比分布</h3>
              <p className="section-lead">通过帖子分类结果，可以快速判断社区讨论重心是否过度集中。</p>
              <div className="chart-wrap">
                <div className="chart-area tall">
                  <ResponsiveContainer>
                    <PieChart>
                      <Pie data={report.category_table} dataKey="count" nameKey="category" outerRadius={110} innerRadius={56}>
                        {report.category_table.map((entry, index) => (
                          <Cell key={`${entry.category}-${index}`} fill={CATEGORY_COLORS[index % CATEGORY_COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip formatter={(value: number | string) => `${value} 篇`} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
                <div className="chart-caption">
                  <span className="icon">💡</span>
                  {report.report_narratives.dashboard_captions.category_distribution}
                </div>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr><th>分类</th><th>帖子数量</th><th>占比</th><th>平均热度</th></tr>
                  </thead>
                  <tbody>
                    {report.category_table.map((row) => (
                      <tr key={row.category}>
                        <td>{row.category}</td>
                        <td>{row.count}</td>
                        <td>{(row.ratio * 100).toFixed(2)}%</td>
                        <td>{row.avg_heat.toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="panel-card">
              <h3>情感分布概览</h3>
              <p className="section-lead">情感分布反映的是社区氛围，而不是单纯的正负数量对比。</p>
              <div className="chart-wrap">
                <div className="chart-area tall">
                  <ResponsiveContainer>
                    <BarChart data={report.sentiment_distribution}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="label" />
                      <YAxis />
                      <Tooltip formatter={(value: number | string) => `${value} 篇`} />
                      <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                        {report.sentiment_distribution.map((entry) => (
                          <Cell key={entry.sentiment} fill={SENTIMENT_COLORS[entry.sentiment] ?? "#888"} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <div className="chart-caption">
                  <span className="icon">💡</span>
                  {report.report_narratives.dashboard_captions.sentiment_distribution}
                </div>
              </div>
            </div>
          </div>

          <div className="chart-grid two-up">
            <div className="panel-card">
              <h3>热度层级分布</h3>
              <div className="chart-wrap">
                <div className="chart-area">
                  <ResponsiveContainer>
                    <BarChart data={report.heat_distribution.map((entry) => ({ ...entry, label: HEAT_LABELS[entry.bucket] ?? entry.bucket }))}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="label" />
                      <YAxis />
                      <Tooltip formatter={(value: number | string) => `${value} 篇`} />
                      <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                        {report.heat_distribution.map((entry) => (
                          <Cell key={entry.bucket} fill={HEAT_COLORS[entry.bucket] ?? "#999"} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <div className="chart-caption">
                  <span className="icon">💡</span>
                  {report.report_narratives.dashboard_captions.heat_distribution}
                </div>
              </div>
            </div>

            <div className="panel-card">
              <h3>时间趋势</h3>
              <div className="chart-wrap">
                <div className="chart-area">
                  <ResponsiveContainer>
                    <LineChart data={report.trend_series}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="date" />
                      <YAxis />
                      <Tooltip />
                      <Line type="monotone" dataKey="avg_heat" stroke="#2f6fb3" strokeWidth={2.5} dot={{ r: 3 }} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
                <div className="chart-caption">
                  <span className="icon">💡</span>
                  {report.report_narratives.dashboard_captions.trend_series}
                </div>
              </div>
            </div>
          </div>

          <div className="panel-card">
            <h3>分类 × 情感交叉矩阵</h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>一级分类</th><th>积极</th><th>中性</th><th>消极</th></tr>
                </thead>
                <tbody>
                  {report.category_sentiment_matrix.map((row) => (
                    <tr key={row.category}>
                      <td>{row.category}</td>
                      <td>{row.positive}</td>
                      <td>{row.neutral}</td>
                      <td>{row.negative}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="chart-caption">
              <span className="icon">💡</span>
              {report.report_narratives.dashboard_captions.category_sentiment_matrix}
            </div>
          </div>

          <div className="panel-card">
            <h3>分类 × 热度层级交叉矩阵</h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>一级分类</th><th>低热度</th><th>中热度</th><th>高热度</th></tr>
                </thead>
                <tbody>
                  {report.category_heat_matrix.map((row) => (
                    <tr key={row.category}>
                      <td>{row.category}</td>
                      <td>{row.low}</td>
                      <td>{row.medium}</td>
                      <td>{row.high}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="chart-caption">
              <span className="icon">💡</span>
              {report.report_narratives.dashboard_captions.category_heat_matrix}
            </div>
          </div>
        </section>

        <section id="content-structure" className="report-section">
          <h2>内容结构分析</h2>
          <div className={formatNoticeClass(report.report_narratives.content_structure_notice.tone)}>
            <p>
              <strong>{report.report_narratives.content_structure_notice.title}：</strong>
              {report.report_narratives.content_structure_notice.body}
            </p>
          </div>
          <article className="markdown-panel"><ReactMarkdown>{report.report_sections.content_structure}</ReactMarkdown></article>
        </section>

        <section id="health-assessment" className="report-section">
          <h2>健康度评估</h2>
          <div className="panel-card">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>健康度指标</th><th>数量</th><th>占比</th><th>评估</th></tr>
                </thead>
                <tbody>
                  {report.health_metrics.map((row) => (
                    <tr key={row.label}>
                      <td>{row.label}</td>
                      <td>{row.count}</td>
                      <td>{(row.ratio * 100).toFixed(2)}%</td>
                      <td>
                        <span className={`metric-assessment ${formatAssessmentClass(row.assessment)}`}>
                          {ASSESSMENT_LABELS[row.assessment] ?? row.assessment}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          <div className={formatNoticeClass(report.report_narratives.health_risk_notice.tone)}>
            <p>
              <strong>{report.report_narratives.health_risk_notice.title}：</strong>
              {report.report_narratives.health_risk_notice.body}
            </p>
          </div>
          <article className="markdown-panel"><ReactMarkdown>{report.report_sections.health_assessment}</ReactMarkdown></article>
        </section>

        <section id="cross-insight" className="report-section">
          <h2>深度交叉洞察</h2>
          <div className={formatNoticeClass(report.report_narratives.cross_insight_notice.tone)}>
            <p>
              <strong>{report.report_narratives.cross_insight_notice.title}：</strong>
              {report.report_narratives.cross_insight_notice.body}
            </p>
          </div>
          <article className="markdown-panel"><ReactMarkdown>{report.report_sections.cross_insights}</ReactMarkdown></article>
        </section>

        <section id="actions" className="report-section">
          <h2>行动策略</h2>
          <article className="markdown-panel action-panel"><ReactMarkdown>{report.report_sections.action_strategy}</ReactMarkdown></article>
          <div className="panel-card">
            <ul className="action-list">
              {report.report_narratives.action_items.map((item) => (
                <li key={`${item.priority}-${item.title}`}>
                  <span className="action-checkbox" aria-hidden="true">☐</span>
                  <div className="action-content">
                    <div className="action-meta">
                      <span className={`tag ${formatToneClass(item.tone)}`}>{item.priority}</span>
                    </div>
                    <div className="action-title">{item.title}</div>
                    <p className="action-desc">{item.description}</p>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section id="top-posts" className="report-section">
          <h2>高热帖子样本</h2>
          <div className="panel-card">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>标题</th><th>分类</th><th>热度</th><th>发布时间</th></tr>
                </thead>
                <tbody>
                  {report.top_posts.map((row) => (
                    <tr key={`${row.title}-${row.created_at}`}>
                      <td>{row.title}</td>
                      <td>{row.category}</td>
                      <td>{row.heat.toFixed(2)}</td>
                      <td>{row.created_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>
        </div>
      </div>
    </main>
  );
}

export default App;
