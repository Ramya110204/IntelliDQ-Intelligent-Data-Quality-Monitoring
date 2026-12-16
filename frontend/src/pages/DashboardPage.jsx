import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  CopyCheck,
  Database,
  FileUp,
  GitCompare,
  Radar,
  RefreshCw,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import { dashboardApi, extractApiError } from "../api/client";
import {
  AlertBanner,
  EmptyState,
  LoadingSpinner,
  PlotlyChart,
  SeverityBadge,
} from "../components/UiStates";
import { useDatasetContext } from "../context/DatasetContext";

export function DashboardPage() {
  const { datasets } = useDatasetContext();
  const [filterDatasetId, setFilterDatasetId] = useState("");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const fetchSummary = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = filterDatasetId ? { dataset_id: filterDatasetId } : {};
      const res = await dashboardApi.summary(params);
      setData(res.data);
    } catch (err) {
      setError(extractApiError(err, "Failed to load analytics dashboard."));
    } finally {
      setLoading(false);
    }
  }, [filterDatasetId]);

  useEffect(() => {
    fetchSummary();
  }, [fetchSummary]);

  const kpis = data?.kpis;
  const dim = data?.dimension_averages;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Analytics Dashboard</h1>
          <p className="text-sm text-slate-600">
            Real-time data quality posture, ML anomalies, drift status, and cleaning ROI.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <label htmlFor="dash-dataset-filter" className="sr-only">
            Filter dashboard by dataset
          </label>
          <select
            id="dash-dataset-filter"
            value={filterDatasetId}
            onChange={(e) => setFilterDatasetId(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800"
          >
            <option value="">All Datasets</option>
            {datasets.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={fetchSummary}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-4 w-4" aria-hidden="true" />
            Refresh
          </button>

          <Link
            to="/upload"
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
          >
            <FileUp className="h-4 w-4" aria-hidden="true" />
            Upload Dataset
          </Link>
        </div>
      </div>

      <AlertBanner type="error" message={error} onDismiss={() => setError("")} />

      {loading ? (
        <LoadingSpinner label="Aggregating quality metrics..." />
      ) : !kpis || kpis.total_datasets === 0 ? (
        <EmptyState
          title="No datasets analysed yet"
          description="Upload your first CSV or Excel dataset to generate automated profiling, quality scores, ML anomaly alerts, and drift comparisons."
          action={
            <Link
              to="/upload"
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
            >
              <FileUp className="h-4 w-4" aria-hidden="true" />
              Upload Dataset
            </Link>
          }
        />
      ) : (
        <>
          {/* KPI Summary Grid */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
            <KpiCard
              label="Uploaded Datasets"
              value={kpis.total_datasets}
              sub={`${kpis.total_records_analysed.toLocaleString()} records analysed`}
              icon={Database}
              tone="indigo"
            />
            <KpiCard
              label="Overall Quality Score"
              value={kpis.overall_quality_score !== null ? `${kpis.overall_quality_score}/100` : "Pending"}
              sub="Weighted 5-dimension DQ"
              icon={ShieldCheck}
              tone="emerald"
            />
            <KpiCard
              label="Missing & Duplicates"
              value={`${kpis.missing_value_percentage}%`}
              sub={`${kpis.duplicate_count} duplicate · ${kpis.invalid_record_count} invalid rows`}
              icon={CopyCheck}
              tone="amber"
            />
            <KpiCard
              label="ML Anomalies Flagged"
              value={kpis.anomaly_count}
              sub="Isolation Forest · LOF · IQR · Z"
              icon={Radar}
              tone="rose"
            />
            <KpiCard
              label="Cleaning Improvement"
              value={
                kpis.quality_improvement_after_cleaning
                  ? `+${kpis.quality_improvement_after_cleaning} pts`
                  : "0.0 pts"
              }
              sub={`Drift: ${kpis.data_drift_status} · ${kpis.cleaning_operations_applied} ops applied`}
              icon={TrendingUp}
              tone="violet"
            />
          </div>

          {/* Drift Status & Quick Summary Strip */}
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white px-5 py-3.5 shadow-xs">
            <div className="flex items-center gap-3">
              <GitCompare className="h-5 w-5 text-indigo-600" aria-hidden="true" />
              <span className="text-sm font-semibold text-slate-800">Latest Data Drift Status:</span>
              <SeverityBadge severity={kpis.data_drift_status} />
            </div>
            <div className="flex flex-wrap gap-3 text-xs text-slate-600">
              <span>Invalid Records: <strong className="text-slate-900">{kpis.invalid_record_count}</strong></span>
              <span>Duplicate Rows: <strong className="text-slate-900">{kpis.duplicate_count}</strong></span>
              <span>Applied Cleanings: <strong className="text-slate-900">{kpis.cleaning_operations_applied}</strong></span>
            </div>
          </div>

          {/* Charts Row 1 */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h2 className="text-base font-semibold text-slate-900">
                5-Dimension Quality Profile
              </h2>
              <p className="text-xs text-slate-500">
                Average Completeness, Uniqueness, Validity, Consistency, and Accuracy Validation
              </p>
              <PlotlyChart
                data={[
                  {
                    type: "scatterpolar",
                    r: [
                      dim.completeness,
                      dim.uniqueness,
                      dim.validity,
                      dim.consistency,
                      dim.accuracy_validation,
                      dim.completeness,
                    ],
                    theta: [
                      "Completeness",
                      "Uniqueness",
                      "Validity",
                      "Consistency",
                      "Accuracy Val.",
                      "Completeness",
                    ],
                    fill: "toself",
                    fillcolor: "rgba(79, 70, 229, 0.18)",
                    line: { color: "#4f46e5", width: 2 },
                  },
                ]}
                layout={{
                  polar: { radialaxis: { visible: true, range: [0, 100] } },
                  showlegend: false,
                  margin: { t: 30, r: 40, b: 30, l: 40 },
                }}
                height={310}
              />
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h2 className="text-base font-semibold text-slate-900">
                Quality Score by Dataset
              </h2>
              <p className="text-xs text-slate-500">
                Latest assessed Overall DQ Score across active datasets
              </p>
              {data.dataset_scores?.length > 0 ? (
                <PlotlyChart
                  data={[
                    {
                      type: "bar",
                      x: data.dataset_scores.map((d) => `${d.dataset_name} (v${d.version_number})`),
                      y: data.dataset_scores.map((d) => d.overall_dq_score),
                      marker: {
                        color: data.dataset_scores.map((d) =>
                          d.overall_dq_score >= 85
                            ? "#10b981"
                            : d.overall_dq_score >= 65
                            ? "#f59e0b"
                            : "#ef4444"
                        ),
                      },
                    },
                  ]}
                  layout={{
                    yaxis: { title: "DQ Score", range: [0, 105] },
                    margin: { t: 20, r: 16, b: 64, l: 48 },
                  }}
                  height={310}
                />
              ) : (
                <p className="py-16 text-center text-sm text-slate-500">
                  Run a Quality Assessment on your uploaded dataset to populate this chart.
                </p>
              )}
            </section>
          </div>

          {/* Charts Row 2 */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h2 className="text-base font-semibold text-slate-900">
                Detected Quality Issues Breakdown
              </h2>
              <p className="text-xs text-slate-500">Issue distribution across latest dataset versions</p>
              {Object.keys(data.issue_type_counts || {}).length > 0 ? (
                <PlotlyChart
                  data={[
                    {
                      type: "bar",
                      orientation: "h",
                      y: Object.keys(data.issue_type_counts).map((k) => k.replace(/_/g, " ")),
                      x: Object.values(data.issue_type_counts),
                      marker: { color: "#6366f1" },
                    },
                  ]}
                  layout={{
                    margin: { t: 20, r: 20, b: 40, l: 140 },
                    xaxis: { title: "Issue Count" },
                  }}
                  height={280}
                />
              ) : (
                <p className="py-14 text-center text-sm text-slate-500">
                  No open quality issues detected across assessed versions.
                </p>
              )}
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h2 className="text-base font-semibold text-slate-900">
                Before vs After Cleaning Quality
              </h2>
              <p className="text-xs text-slate-500">
                Measured DQ Score lift from original upload to latest cleaned version
              </p>
              {data.cleaning_improvements?.length > 0 ? (
                <PlotlyChart
                  data={[
                    {
                      name: "Before Cleaning",
                      type: "bar",
                      x: data.cleaning_improvements.map((c) => c.dataset_name),
                      y: data.cleaning_improvements.map((c) => c.score_before),
                      marker: { color: "#94a3b8" },
                    },
                    {
                      name: "After Cleaning",
                      type: "bar",
                      x: data.cleaning_improvements.map((c) => c.dataset_name),
                      y: data.cleaning_improvements.map((c) => c.score_after),
                      marker: { color: "#10b981" },
                    },
                  ]}
                  layout={{
                    barmode: "group",
                    yaxis: { title: "DQ Score", range: [0, 105] },
                    margin: { t: 20, r: 16, b: 56, l: 48 },
                  }}
                  height={280}
                />
              ) : (
                <p className="py-14 text-center text-sm text-slate-500">
                  Apply recommended cleaning operations to view before-and-after quality gains.
                </p>
              )}
            </section>
          </div>

          {/* Audit Activity Table */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <h2 id="audit-activity-heading" className="text-base font-semibold text-slate-900">
              Recent Platform Activity & Audit Log
            </h2>
            <div
              tabIndex={0}
              role="region"
              aria-labelledby="audit-activity-heading"
              className="table-wrapper mt-4 rounded-xl border border-slate-200"
            >
              <table className="w-full border-collapse text-left text-sm">
                <thead className="bg-slate-100 text-xs font-semibold uppercase text-slate-600">
                  <tr>
                    <th className="px-4 py-3">Action</th>
                    <th className="px-4 py-3">Resource</th>
                    <th className="px-4 py-3">User</th>
                    <th className="px-4 py-3">Timestamp</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {data.recent_activity?.map((act) => (
                    <tr key={act.id} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5 font-mono text-xs font-medium text-indigo-700">
                        {act.action}
                      </td>
                      <td className="px-4 py-2.5 text-slate-700">
                        {act.resource_type} <span className="text-xs text-slate-400">{act.resource_id?.slice(0, 8)}</span>
                      </td>
                      <td className="px-4 py-2.5 text-slate-700">{act.username}</td>
                      <td className="px-4 py-2.5 text-xs text-slate-500">
                        {new Date(act.created_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                  {(!data.recent_activity || data.recent_activity.length === 0) && (
                    <tr>
                      <td colSpan={4} className="px-4 py-6 text-center text-slate-500">
                        No audit events recorded yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}

function KpiCard({ label, value, sub, icon: Icon, tone = "indigo" }) {
  const tones = {
    indigo: "bg-indigo-50 text-indigo-600",
    emerald: "bg-emerald-50 text-emerald-600",
    amber: "bg-amber-50 text-amber-600",
    rose: "bg-rose-50 text-rose-600",
    violet: "bg-violet-50 text-violet-600",
  };
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">{label}</span>
        <div className={`flex h-9 w-9 items-center justify-center rounded-lg ${tones[tone]}`}>
          <Icon className="h-4 w-4" aria-hidden="true" />
        </div>
      </div>
      <p className="mt-3 text-2xl font-bold text-slate-900">{value}</p>
      <p className="mt-1 text-xs text-slate-500">{sub}</p>
    </div>
  );
}
