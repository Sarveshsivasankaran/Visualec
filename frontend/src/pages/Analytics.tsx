import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AreaChart as AreaIcon,
  BarChart2,
  CircleAlert,
  Download,
  IndianRupee,
  Layers,
  Leaf,
  LineChart as LineIcon,
  PieChart as PieIcon,
  RefreshCw,
  TrendingDown,
  Zap,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiBase, errorMessage, request } from "../api";
import MetricCard from "../components/MetricCard";
import StatusPill from "../components/StatusPill";
import { Energy } from "../types";

type ViewMode = "grid" | "temporal" | "zones" | "distribution" | "trajectory";

const CHART_COLORS = {
  grid: "rgba(232,240,235,0.08)",
  axis: "#98a49d",
  tooltipBg: "#212624",
  tooltipBorder: "rgba(232,240,235,0.16)",
  tooltipText: "#edf2ef",
  mint: "#6ee7a8",
  teal: "#5ec8d8",
  amber: "#f2c166",
  baseline: "#4a534e",
  piePalette: ["#6ee7a8", "#5ec8d8", "#f2c166", "#d4e6dc", "#f08080", "#8e9a93"],
};

const tooltipStyle = {
  backgroundColor: CHART_COLORS.tooltipBg,
  borderColor: CHART_COLORS.tooltipBorder,
  borderRadius: 14,
  fontSize: 12,
  fontFamily: '"JetBrains Mono", ui-monospace, monospace',
  boxShadow: "0 14px 36px rgba(0,0,0,0.48)",
  color: CHART_COLORS.tooltipText,
};

function formatChartValue(value: number | string | ReadonlyArray<number | string> | undefined, name?: string | number) {
  const num = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(num)) return String(value ?? "—");
  const label = String(name ?? "").toLowerCase();
  if (label.includes("kwh")) return `${num.toFixed(3)} kWh`;
  if (label.includes("₹") || label.includes("cost") || label.includes("savings")) return `₹${num.toFixed(2)}`;
  if (label.includes("watt") || label.includes("load") || label.includes("baseline")) return `${num.toFixed(0)} W`;
  return num.toFixed(2);
}

export default function Analytics({ energy: live }: { energy?: Energy }) {
  const [period, setPeriod] = useState<"daily" | "weekly" | "monthly">("daily");
  const [viewMode, setViewMode] = useState<ViewMode>("grid");
  const [reloadTick, setReloadTick] = useState(0);
  const [retrying, setRetrying] = useState(false);
  const [result, setResult] = useState<{ period: string; data?: Energy; error?: string }>();

  const reload = useCallback(() => {
    setRetrying(true);
    setReloadTick(tick => tick + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let loading = false;
    const load = async () => {
      if (loading) return;
      loading = true;
      try {
        const data = await request<Energy>("/api/analytics/summary?period=" + period, {
          signal: controller.signal,
        });
        if (!controller.signal.aborted) setResult({ period, data });
      } catch (error) {
        if (!controller.signal.aborted) setResult({ period, error: errorMessage(error) });
      } finally {
        loading = false;
        if (!controller.signal.aborted) setRetrying(false);
      }
    };
    void load();
    const timer = window.setInterval(load, 30000);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, [period, live?.relay_activations, reloadTick]);

  const currentResult = result?.period === period ? result : undefined;
  const energy = currentResult?.data;
  const baselineKwh = energy?.baseline_energy_kwh ?? 0;
  const actualKwh = energy?.actual_energy_kwh ?? 0;
  const savedKwh = energy?.energy_saved_kwh ?? 0;
  const savingsPct = baselineKwh ? Math.round((savedKwh / baselineKwh) * 100) : 0;
  const costSaved = energy?.cost_saved ?? 0;
  const currentWatts = live?.current_power_watts ?? energy?.current_power_watts ?? 0;

  const zoneComparisonData = (energy?.zone_usage ?? []).map(item => ({
    name: item.name,
    actualKwh: item.energy_kwh,
    baselineKwh: item.baseline_kwh,
    avoidedKwh: Math.max(0, item.baseline_kwh - item.energy_kwh),
    minutes: Math.round(item.runtime_seconds / 60),
  }));

  const temporalData = (energy?.timeline ?? []).map(point => ({
    time: new Date(point.timestamp).toLocaleString(
      undefined,
      period === "daily" ? { hour: "2-digit", minute: "2-digit" } : { day: "numeric", month: "short" },
    ),
    adaptiveWatts: point.adaptive_watts,
    baselineWatts: point.baseline_watts,
    avoidedWatts:
      point.baseline_watts === null ? null : point.baseline_watts - (point.adaptive_watts ?? 0),
    intervalAvoidedKwh: point.avoided_kwh,
    cumulativeCostSaved: point.cumulative_cost_saved,
  }));

  const trajectoryData = temporalData;
  const circuitDistributionData = zoneComparisonData.map((item, idx) => ({
    name: item.name,
    value: item.actualKwh,
    color: CHART_COLORS.piePalette[idx % CHART_COLORS.piePalette.length],
    minutes: item.minutes,
  }));
  const hasPieLoad = circuitDistributionData.some(item => item.value > 0);

  return (
    <div className="page analytics-page">
      <header className="topbar">
        <div className="topbar-title-group">
          <p className="eyebrow">GRID TELEMETRY / INSIGHTS</p>
          <h1>Energy analytics & performance</h1>
        </div>
        <div className="top-actions">
          <div className="period-tabs" role="tablist" aria-label="Reporting interval">
            {(["daily", "weekly", "monthly"] as const).map(p => (
              <button
                key={p}
                type="button"
                role="tab"
                aria-selected={period === p}
                className={period === p ? "active" : ""}
                onClick={() => {
                  if (p !== period) setRetrying(false);
                  setPeriod(p);
                }}
              >
                {p}
              </button>
            ))}
          </div>
          <a className="button primary" href={`${apiBase}/api/analytics/export`}>
            <Download size={15} />
            Export CSV
          </a>
        </div>
      </header>

      {!currentResult ? (
        <div className="state-card" role="status">
          <strong>Loading energy history…</strong>
          <p>Fetching acknowledged relay runtime for the {period} window.</p>
        </div>
      ) : currentResult.error ? (
        <div className="state-card error" role="alert">
          <CircleAlert size={22} />
          <strong>Unable to load energy analytics</strong>
          <p>{currentResult.error}</p>
          <button type="button" className="button dark" onClick={reload} disabled={retrying} aria-busy={retrying}>
            <RefreshCw size={14} />
            {retrying ? "Retrying…" : "Retry"}
          </button>
        </div>
      ) : !energy?.has_history ? (
        <div className="state-card" role="status">
          <strong>No energy history yet</strong>
          <p>No acknowledged relay transitions have been recorded for the {period} period.</p>
        </div>
      ) : (
        <>
          <p className="analytics-intro">
            Estimates use rated power and acknowledged relay states. Each circuit starts at its first
            recorded state and retains its last state between events.
          </p>

          <section className="metrics-grid">
            <MetricCard
              label="Adaptive consumption"
              value={`${actualKwh.toFixed(3)} kWh`}
              detail="Estimated from relay run time"
              icon={<Zap />}
              tone="neutral"
              badge={<StatusPill tone="info">Estimated</StatusPill>}
            />
            <MetricCard
              label="All-on baseline"
              value={`${baselineKwh.toFixed(3)} kWh`}
              detail="Continuous static unmanaged load"
              icon={<TrendingDown />}
              tone="warn"
              badge={<StatusPill tone="warn">Reference</StatusPill>}
            />
            <MetricCard
              label="Energy avoided"
              value={`${savedKwh.toFixed(3)} kWh`}
              detail={`${savingsPct}% adaptive reduction`}
              icon={<Leaf />}
              tone="good"
              badge={<StatusPill tone="good">-{savingsPct}%</StatusPill>}
            />
            <MetricCard
              label="Cost avoided"
              value={`₹${costSaved.toFixed(2)}`}
              detail="Direct utility tariff savings"
              icon={<IndianRupee />}
              tone="good"
              badge={<StatusPill tone="good">Grid tariff</StatusPill>}
            />
          </section>

          <nav className="chart-view-nav" aria-label="Chart views">
            <div className="chart-view-tabs" role="tablist" aria-label="Analytics chart layout">
              <button
                type="button"
                role="tab"
                aria-selected={viewMode === "grid"}
                className={viewMode === "grid" ? "active" : ""}
                onClick={() => setViewMode("grid")}
              >
                <Layers size={14} /> Executive Matrix
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={viewMode === "temporal"}
                className={viewMode === "temporal" ? "active" : ""}
                onClick={() => setViewMode("temporal")}
              >
                <AreaIcon size={14} /> Power Curve
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={viewMode === "zones"}
                className={viewMode === "zones" ? "active" : ""}
                onClick={() => setViewMode("zones")}
              >
                <BarChart2 size={14} /> Zone Audit
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={viewMode === "distribution"}
                className={viewMode === "distribution" ? "active" : ""}
                onClick={() => setViewMode("distribution")}
              >
                <PieIcon size={14} /> Circuit Share
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={viewMode === "trajectory"}
                className={viewMode === "trajectory" ? "active" : ""}
                onClick={() => setViewMode("trajectory")}
              >
                <LineIcon size={14} /> Payback Trend
              </button>
            </div>
          </nav>

          {viewMode === "grid" ? (
            <div className="dashboard-stack">
              <div className="analytics-multi-grid bento-2-1">
                <article className="panel panel-hero chart-panel">
                  <div className="panel-heading">
                    <div className="panel-heading-left">
                      <div className="panel-heading-text">
                        <strong>Zone Consumption Audit (kWh)</strong>
                        <small>Actual draw vs avoided waste by circuit</small>
                      </div>
                    </div>
                    <StatusPill tone="good">{savingsPct}% avoided</StatusPill>
                  </div>
                  <div className="chart-hero-total">
                    <strong>{savedKwh.toFixed(3)} kWh</strong>
                    <span>avoided vs {baselineKwh.toFixed(3)} kWh baseline</span>
                  </div>
                  <div className="chart-legend-inline">
                    <span className="legend-swatch">
                      <i className="solid-mint" /> Actual draw
                    </span>
                    <span className="legend-swatch">
                      <i className="hatched-teal" /> Avoided waste
                    </span>
                  </div>
                  <div className="chart-wrap">
                    <ResponsiveContainer width="100%" height={270}>
                      <BarChart data={zoneComparisonData} margin={{ top: 12, right: 14, left: -10, bottom: 0 }}>
                        <defs>
                          <pattern
                            id="heroAvoidedHatch"
                            width="8"
                            height="8"
                            patternUnits="userSpaceOnUse"
                            patternTransform="rotate(45)"
                          >
                            <rect width="8" height="8" fill={CHART_COLORS.teal} />
                            <line x1="0" y1="0" x2="0" y2="8" stroke="rgba(12,17,15,0.42)" strokeWidth="2.4" />
                          </pattern>
                        </defs>
                        <CartesianGrid vertical={false} stroke={CHART_COLORS.grid} strokeDasharray="3 3" />
                        <XAxis
                          dataKey="name"
                          stroke={CHART_COLORS.axis}
                          tick={{ fontSize: 11, fill: CHART_COLORS.axis }}
                          tickLine={false}
                          axisLine={false}
                        />
                        <YAxis
                          stroke={CHART_COLORS.axis}
                          tick={{ fontSize: 11, fill: CHART_COLORS.axis }}
                          tickLine={false}
                          axisLine={false}
                          unit=" kWh"
                        />
                        <Tooltip
                          formatter={formatChartValue}
                          contentStyle={tooltipStyle}
                          itemStyle={{ color: CHART_COLORS.tooltipText }}
                        />
                        <Bar
                          dataKey="actualKwh"
                          name="Actual (kWh)"
                          stackId="audit"
                          fill={CHART_COLORS.mint}
                          radius={[6, 6, 6, 6]}
                          barSize={32}
                        />
                        <Bar
                          dataKey="avoidedKwh"
                          name="Avoided (kWh)"
                          stackId="audit"
                          fill="url(#heroAvoidedHatch)"
                          radius={[6, 6, 6, 6]}
                          barSize={32}
                        />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </article>

                <article className="panel chart-panel">
                  <div className="panel-heading">
                    <div className="panel-heading-left">
                      <div className="panel-heading-text">
                        <strong>Circuit Energy Distribution</strong>
                        <small>Proportional load footprint by relay</small>
                      </div>
                    </div>
                    <StatusPill tone="neutral">{circuitDistributionData.length} Circuits</StatusPill>
                  </div>
                  {hasPieLoad ? (
                    <div className="chart-wrap donut-wrap">
                      <ResponsiveContainer width="50%" height={260}>
                        <PieChart>
                          <Tooltip
                            formatter={(val) => formatChartValue(val, "kWh")}
                            contentStyle={tooltipStyle}
                            itemStyle={{ color: CHART_COLORS.tooltipText }}
                          />
                          <Pie
                            data={circuitDistributionData}
                            cx="50%"
                            cy="50%"
                            innerRadius={52}
                            outerRadius={82}
                            paddingAngle={4}
                            dataKey="value"
                            stroke="none"
                          >
                            {circuitDistributionData.map((entry, index) => (
                              <Cell key={`cell-${index}`} fill={entry.color} />
                            ))}
                          </Pie>
                        </PieChart>
                      </ResponsiveContainer>
                      <div className="circuit-legend-list">
                        {circuitDistributionData.map((item, index) => (
                          <div key={index} className="circuit-legend-row">
                            <span className="circuit-dot" style={{ background: item.color }} />
                            <div className="circuit-name">
                              <strong>{item.name}</strong>
                              <small>{item.minutes} active min</small>
                            </div>
                            <span className="circuit-kwh">{item.value.toFixed(3)} kWh</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <div className="chart-empty-note">No active relay runtime recorded in this period.</div>
                  )}
                </article>
              </div>

              <div className="analytics-multi-grid">
                <article className="panel chart-panel">
                  <div className="panel-heading">
                    <div className="panel-heading-left">
                      <div className="panel-heading-text">
                        <strong>Temporal Load Profile (Watts)</strong>
                        <small>Adaptive load vs all-on baseline over time</small>
                      </div>
                    </div>
                    <StatusPill tone="good">Now: {currentWatts.toFixed(0)}W</StatusPill>
                  </div>
                  <div className="chart-wrap">
                    <ResponsiveContainer width="100%" height={290}>
                      <AreaChart data={temporalData} margin={{ top: 10, right: 15, left: -10, bottom: 0 }}>
                        <defs>
                          <linearGradient id="adaptiveGrad" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="5%" stopColor={CHART_COLORS.mint} stopOpacity={0.38} />
                            <stop offset="95%" stopColor={CHART_COLORS.mint} stopOpacity={0.0} />
                          </linearGradient>
                        </defs>
                        <CartesianGrid vertical={false} stroke={CHART_COLORS.grid} strokeDasharray="3 3" />
                        <XAxis
                          dataKey="time"
                          stroke={CHART_COLORS.axis}
                          tick={{ fontSize: 10, fill: CHART_COLORS.axis }}
                          tickLine={false}
                          axisLine={false}
                        />
                        <YAxis
                          stroke={CHART_COLORS.axis}
                          tick={{ fontSize: 10, fill: CHART_COLORS.axis }}
                          tickLine={false}
                          axisLine={false}
                          unit="W"
                        />
                        <Tooltip
                          formatter={formatChartValue}
                          contentStyle={tooltipStyle}
                          itemStyle={{ color: CHART_COLORS.tooltipText }}
                        />
                        <Legend wrapperStyle={{ fontSize: 11, paddingTop: 6 }} iconType="circle" />
                        <Area
                          type="monotone"
                          dataKey="baselineWatts"
                          name="Static Baseline"
                          stroke={CHART_COLORS.teal}
                          strokeDasharray="4 4"
                          fill="none"
                          strokeWidth={2}
                        />
                        <Area
                          type="monotone"
                          dataKey="adaptiveWatts"
                          name="Adaptive Load"
                          stroke={CHART_COLORS.mint}
                          fill="url(#adaptiveGrad)"
                          strokeWidth={2.5}
                        />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                </article>

                <article className="panel chart-panel">
                  <div className="panel-heading">
                    <div className="panel-heading-left">
                      <div className="panel-heading-text">
                        <strong>Cumulative Savings Trajectory</strong>
                        <small>Monetary avoided cost (₹) & kWh accumulated</small>
                      </div>
                    </div>
                    <StatusPill tone="info">₹{costSaved.toFixed(2)} Saved</StatusPill>
                  </div>
                  <div className="chart-wrap">
                    <ResponsiveContainer width="100%" height={290}>
                      <ComposedChart data={trajectoryData} margin={{ top: 10, right: 15, left: -5, bottom: 0 }}>
                        <CartesianGrid vertical={false} stroke={CHART_COLORS.grid} strokeDasharray="3 3" />
                        <XAxis
                          dataKey="time"
                          stroke={CHART_COLORS.axis}
                          tick={{ fontSize: 10, fill: CHART_COLORS.axis }}
                          tickLine={false}
                          axisLine={false}
                        />
                        <YAxis
                          yAxisId="cost"
                          orientation="right"
                          stroke={CHART_COLORS.amber}
                          tick={{ fontSize: 10, fill: CHART_COLORS.axis }}
                          tickLine={false}
                          axisLine={false}
                          unit="₹"
                        />
                        <YAxis
                          yAxisId="kwh"
                          orientation="left"
                          stroke={CHART_COLORS.mint}
                          tick={{ fontSize: 10, fill: CHART_COLORS.axis }}
                          tickLine={false}
                          axisLine={false}
                          unit="kWh"
                        />
                        <Tooltip
                          formatter={formatChartValue}
                          contentStyle={tooltipStyle}
                          itemStyle={{ color: CHART_COLORS.tooltipText }}
                        />
                        <Legend wrapperStyle={{ fontSize: 11, paddingTop: 6 }} iconType="circle" />
                        <Bar
                          yAxisId="kwh"
                          dataKey="intervalAvoidedKwh"
                          name="Step Avoided (kWh)"
                          fill={CHART_COLORS.mint}
                          fillOpacity={0.72}
                          radius={[6, 6, 0, 0]}
                        />
                        <Line
                          yAxisId="cost"
                          type="monotone"
                          dataKey="cumulativeCostSaved"
                          name="Cumulative Cost Saved (₹)"
                          stroke={CHART_COLORS.amber}
                          strokeWidth={2.5}
                          dot={{ fill: CHART_COLORS.amber, r: 3 }}
                        />
                      </ComposedChart>
                    </ResponsiveContainer>
                  </div>
                </article>
              </div>
            </div>
          ) : null}

          {viewMode === "temporal" ? (
            <article className="panel chart-panel full-width-panel">
              <div className="panel-heading">
                <div className="panel-heading-left">
                  <div className="panel-heading-text">
                    <strong>Temporal Power Profile & Gated Demand Curve</strong>
                    <small>Real-time edge automated load tracking vs continuous static baseline</small>
                  </div>
                </div>
                <StatusPill tone="good">{savingsPct}% Power Waste Curtailed</StatusPill>
              </div>
              <div className="chart-wrap large-chart">
                <ResponsiveContainer width="100%" height={400}>
                  <AreaChart data={temporalData} margin={{ top: 20, right: 30, left: 0, bottom: 10 }}>
                    <defs>
                      <linearGradient id="largeAdaptiveGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor={CHART_COLORS.mint} stopOpacity={0.44} />
                        <stop offset="95%" stopColor={CHART_COLORS.mint} stopOpacity={0.0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid vertical={false} stroke={CHART_COLORS.grid} strokeDasharray="3 3" />
                    <XAxis dataKey="time" stroke={CHART_COLORS.axis} tick={{ fill: CHART_COLORS.axis, fontSize: 11 }} tickLine={false} axisLine={false} />
                    <YAxis stroke={CHART_COLORS.axis} tick={{ fill: CHART_COLORS.axis, fontSize: 11 }} tickLine={false} axisLine={false} unit=" W" />
                    <Tooltip
                      formatter={formatChartValue}
                      contentStyle={tooltipStyle}
                      itemStyle={{ color: CHART_COLORS.tooltipText }}
                    />
                    <Legend wrapperStyle={{ fontSize: 12, paddingTop: 12 }} iconType="circle" />
                    <Area
                      type="monotone"
                      dataKey="baselineWatts"
                      name="Unmanaged Static Baseline (W)"
                      stroke={CHART_COLORS.teal}
                      strokeDasharray="5 5"
                      strokeWidth={2}
                      fill="none"
                    />
                    <Area
                      type="monotone"
                      dataKey="adaptiveWatts"
                      name="Adaptive Edge Load (W)"
                      stroke={CHART_COLORS.mint}
                      strokeWidth={3}
                      fill="url(#largeAdaptiveGrad)"
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </article>
          ) : null}

          {viewMode === "zones" ? (
            <article className="panel panel-hero chart-panel full-width-panel">
              <div className="panel-heading">
                <div className="panel-heading-left">
                  <div className="panel-heading-text">
                    <strong>Zone-by-Zone Energy Efficiency Breakdown</strong>
                    <small>Comparative analysis of unmanaged baseline vs measured adaptive consumption</small>
                  </div>
                </div>
                <StatusPill tone="good">All Zones Gated</StatusPill>
              </div>
              <div className="chart-wrap large-chart">
                <ResponsiveContainer width="100%" height={400}>
                  <BarChart data={zoneComparisonData} margin={{ top: 20, right: 30, left: 0, bottom: 10 }}>
                    <defs>
                      <pattern
                        id="zoneAuditHatchLarge"
                        width="8"
                        height="8"
                        patternUnits="userSpaceOnUse"
                        patternTransform="rotate(45)"
                      >
                        <rect width="8" height="8" fill={CHART_COLORS.mint} />
                        <line x1="0" y1="0" x2="0" y2="8" stroke="rgba(12,17,15,0.4)" strokeWidth="2.4" />
                      </pattern>
                    </defs>
                    <CartesianGrid vertical={false} stroke={CHART_COLORS.grid} strokeDasharray="3 3" />
                    <XAxis dataKey="name" stroke={CHART_COLORS.axis} tick={{ fill: CHART_COLORS.axis, fontSize: 12 }} tickLine={false} axisLine={false} />
                    <YAxis stroke={CHART_COLORS.axis} tick={{ fill: CHART_COLORS.axis, fontSize: 11 }} tickLine={false} axisLine={false} unit=" kWh" />
                    <Tooltip
                      formatter={formatChartValue}
                      contentStyle={tooltipStyle}
                      itemStyle={{ color: CHART_COLORS.tooltipText }}
                    />
                    <Legend wrapperStyle={{ fontSize: 12, paddingTop: 12 }} iconType="circle" />
                    <Bar dataKey="baselineKwh" name="Baseline Load (kWh)" fill={CHART_COLORS.baseline} radius={[8, 8, 0, 0]} />
                    <Bar dataKey="actualKwh" name="Actual Consumed (kWh)" fill={CHART_COLORS.teal} radius={[8, 8, 0, 0]} />
                    <Bar dataKey="avoidedKwh" name="Avoided Waste (kWh)" fill="url(#zoneAuditHatchLarge)" radius={[8, 8, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </article>
          ) : null}

          {viewMode === "distribution" ? (
            <article className="panel chart-panel full-width-panel">
              <div className="panel-heading">
                <div className="panel-heading-left">
                  <div className="panel-heading-text">
                    <strong>Proportional Circuit Energy Footprint</strong>
                    <small>Percentage share of active consumption across relay controllers</small>
                  </div>
                </div>
                <StatusPill tone="neutral">{circuitDistributionData.length} Circuits Monitored</StatusPill>
              </div>
              {hasPieLoad ? (
                <div className="chart-wrap donut-wrap large-chart">
                  <ResponsiveContainer width="50%" height={380}>
                    <PieChart>
                      <Tooltip
                        formatter={(val) => formatChartValue(val, "kWh")}
                        contentStyle={tooltipStyle}
                        itemStyle={{ color: CHART_COLORS.tooltipText }}
                      />
                      <Pie
                        data={circuitDistributionData}
                        cx="50%"
                        cy="50%"
                        innerRadius={80}
                        outerRadius={130}
                        paddingAngle={5}
                        dataKey="value"
                        stroke="none"
                      >
                        {circuitDistributionData.map((entry, index) => (
                          <Cell key={`cell-large-${index}`} fill={entry.color} />
                        ))}
                      </Pie>
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="circuit-legend-list large-list">
                    {circuitDistributionData.map((item, index) => (
                      <div key={index} className="circuit-legend-row">
                        <span className="circuit-dot" style={{ background: item.color }} />
                        <div className="circuit-name">
                          <strong>{item.name}</strong>
                          <small>{item.minutes} active minutes during {period} period</small>
                        </div>
                        <span className="circuit-kwh">{item.value.toFixed(3)} kWh</span>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="chart-empty-note">No active relay runtime recorded in this period.</div>
              )}
            </article>
          ) : null}

          {viewMode === "trajectory" ? (
            <article className="panel chart-panel full-width-panel">
              <div className="panel-heading">
                <div className="panel-heading-left">
                  <div className="panel-heading-text">
                    <strong>Estimated savings over time</strong>
                    <small>Cumulative utility cost saved (₹) and equivalent carbon footprint avoided</small>
                  </div>
                </div>
                <StatusPill tone="info">₹{costSaved.toFixed(2)} Net Utility Reduction</StatusPill>
              </div>
              <div className="chart-wrap large-chart">
                <ResponsiveContainer width="100%" height={400}>
                  <ComposedChart data={trajectoryData} margin={{ top: 20, right: 30, left: 10, bottom: 10 }}>
                    <CartesianGrid vertical={false} stroke={CHART_COLORS.grid} strokeDasharray="3 3" />
                    <XAxis dataKey="time" stroke={CHART_COLORS.axis} tick={{ fill: CHART_COLORS.axis, fontSize: 11 }} tickLine={false} axisLine={false} />
                    <YAxis yAxisId="cost" orientation="right" stroke={CHART_COLORS.amber} tick={{ fill: CHART_COLORS.axis, fontSize: 11 }} tickLine={false} axisLine={false} unit=" ₹" />
                    <YAxis yAxisId="kwh" orientation="left" stroke={CHART_COLORS.mint} tick={{ fill: CHART_COLORS.axis, fontSize: 11 }} tickLine={false} axisLine={false} unit=" kWh" />
                    <Tooltip
                      formatter={formatChartValue}
                      contentStyle={tooltipStyle}
                      itemStyle={{ color: CHART_COLORS.tooltipText }}
                    />
                    <Legend wrapperStyle={{ fontSize: 12, paddingTop: 12 }} iconType="circle" />
                    <Bar
                      yAxisId="kwh"
                      dataKey="intervalAvoidedKwh"
                      name="Interval Avoided (kWh)"
                      fill={CHART_COLORS.mint}
                      fillOpacity={0.76}
                      radius={[6, 6, 0, 0]}
                    />
                    <Line
                      yAxisId="cost"
                      type="monotone"
                      dataKey="cumulativeCostSaved"
                      name="Cumulative Savings (₹)"
                      stroke={CHART_COLORS.amber}
                      strokeWidth={3}
                      dot={{ fill: CHART_COLORS.amber, r: 4 }}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </article>
          ) : null}

          <section className="analytics-summary-banner panel">
            <div className="summary-banner-item">
              <div className="summary-banner-icon"><Leaf size={20} /></div>
              <div>
                <strong>{(savedKwh * 0.82).toFixed(2)} kg CO₂e</strong>
                <small>Estimated at 0.82 kg CO₂e/kWh</small>
              </div>
            </div>
            <div className="summary-banner-item">
              <div className="summary-banner-icon info"><Zap size={20} /></div>
              <div>
                <strong>{energy?.relay_activations ?? 0} cycles</strong>
                <small>Gated relay activations</small>
              </div>
            </div>
            <div className="summary-banner-item">
              <div className="summary-banner-icon"><Activity size={20} /></div>
              <div>
                <strong>{savingsPct}% duty reduction</strong>
                <small>Off-hours load curtailment</small>
              </div>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
