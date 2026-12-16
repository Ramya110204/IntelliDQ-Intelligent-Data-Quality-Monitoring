import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, GitCompare } from "lucide-react";
import { datasetsApi, driftApi, extractApiError } from "../api/client";
import {
  AlertBanner,
  EmptyState,
  LoadingSpinner,
  PlotlyChart,
  SeverityBadge,
} from "../components/UiStates";
import { useAuth } from "../context/AuthContext";
import { useDatasetContext } from "../context/DatasetContext";

export function DriftMonitoringPage() {
  const { user } = useAuth();
  const { datasets } = useDatasetContext();
  const [allVersions, setAllVersions] = useState([]);
  const [refVersionId, setRefVersionId] = useState("");
  const [targetVersionId, setTargetVersionId] = useState("");
  const [psiThreshold, setPsiThreshold] = useState(user?.drift_psi_threshold || 0.25);

  const [history, setHistory] = useState([]);
  const [activeDrift, setActiveDrift] = useState(null);
  const [selectedCol, setSelectedCol] = useState("");
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");

  const loadAllVersionsAndHistory = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const versionLists = await Promise.all(
        datasets.map(async (ds) => {
          const res = await datasetsApi.listVersions(ds.id);
          const list = res.data.results || res.data || [];
          return list.map((v) => ({
            ...v,
            label: `${ds.name} — v${v.version_number} (${v.is_original ? "Original" : "Cleaned"}, ${v.row_count} rows)`,
          }));
        })
      );
      const flat = versionLists.flat();
      setAllVersions(flat);
      if (flat.length >= 2 && !refVersionId) {
        setRefVersionId(flat[flat.length - 1].id);
        setTargetVersionId(flat[0].id);
      } else if (flat.length === 1 && !refVersionId) {
        setRefVersionId(flat[0].id);
        setTargetVersionId(flat[0].id);
      }

      const driftRes = await driftApi.list();
      const runs = driftRes.data || [];
      setHistory(runs);
      if (runs.length > 0 && !activeDrift) {
        setActiveDrift(runs[0]);
        setSelectedCol(runs[0].column_drift_details?.[0]?.column || "");
      }
    } catch (err) {
      setError(extractApiError(err, "Failed to load drift monitoring data."));
    } finally {
      setLoading(false);
    }
  }, [datasets]);

  useEffect(() => {
    loadAllVersionsAndHistory();
  }, [loadAllVersionsAndHistory]);

  const handleCompare = async (e) => {
    e.preventDefault();
    if (!refVersionId || !targetVersionId) return;
    setRunning(true);
    setError("");
    try {
      const res = await driftApi.compare({
        reference_version_id: refVersionId,
        target_version_id: targetVersionId,
        psi_threshold: Number(psiThreshold),
      });
      setActiveDrift(res.data);
      setSelectedCol(res.data.column_drift_details?.[0]?.column || "");
      const listRes = await driftApi.list();
      setHistory(listRes.data || []);
    } catch (err) {
      setError(extractApiError(err, "Drift comparison failed."));
    } finally {
      setRunning(false);
    }
  };

  if (datasets.length === 0) {
    return (
      <EmptyState
        title="No datasets available for drift comparison"
        description="Upload a baseline dataset and a new dataset batch (or new version) to detect distribution drift."
      />
    );
  }

  const colDetail = (activeDrift?.column_drift_details || []).find((c) => c.column === selectedCol);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Data Drift Monitoring</h1>
        <p className="text-sm text-slate-600">
          Compare Reference vs Target datasets using Population Stability Index (PSI), Kolmogorov-Smirnov, Chi-Square, and missing-rate deltas.
        </p>
      </div>

      <AlertBanner type="error" message={error} onDismiss={() => setError("")} />

      <form
        onSubmit={handleCompare}
        className="grid grid-cols-1 gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs lg:grid-cols-4"
      >
        <div>
          <label htmlFor="drift-ref" className="block text-xs font-semibold text-slate-600">
            Reference Dataset Version
          </label>
          <select
            id="drift-ref"
            value={refVersionId}
            onChange={(e) => setRefVersionId(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
          >
            {allVersions.map((v) => (
              <option key={v.id} value={v.id}>
                {v.label}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="drift-target" className="block text-xs font-semibold text-slate-600">
            Target (New) Dataset Version
          </label>
          <select
            id="drift-target"
            value={targetVersionId}
            onChange={(e) => setTargetVersionId(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
          >
            {allVersions.map((v) => (
              <option key={v.id} value={v.id}>
                {v.label}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="drift-psi" className="block text-xs font-semibold text-slate-600">
            PSI Alert Threshold
          </label>
          <input
            id="drift-psi"
            type="number"
            step="0.05"
            min="0.05"
            max="1.0"
            value={psiThreshold}
            onChange={(e) => setPsiThreshold(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div className="flex items-end">
          <button
            type="submit"
            disabled={running}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            <GitCompare className="h-4 w-4" aria-hidden="true" />
            {running ? "Comparing..." : "Compare Distributions"}
          </button>
        </div>
      </form>

      {loading ? (
        <LoadingSpinner label="Loading drift monitoring..." />
      ) : activeDrift ? (
        <>
          {/* Summary Strip */}
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Comparison Result
              </p>
              <h2 className="mt-0.5 text-base font-bold text-slate-900">
                {activeDrift.reference_label} → {activeDrift.target_label}
              </h2>
            </div>
            <div className="flex items-center gap-4 text-sm">
              <span>
                Drifted Columns:{" "}
                <strong>
                  {activeDrift.drifted_columns_count} / {activeDrift.total_compared_columns}
                </strong>
              </span>
              <SeverityBadge severity={activeDrift.overall_drift_status} />
            </div>
          </div>

          {/* Alerts */}
          {(activeDrift.alerts || []).length > 0 && (
            <section className="space-y-2 rounded-2xl border border-amber-200 bg-amber-50 p-4">
              <h3 className="flex items-center gap-2 text-sm font-semibold text-amber-950">
                <AlertTriangle className="h-4 w-4 text-amber-700" aria-hidden="true" />
                Drift & Schema Alerts ({activeDrift.alerts.length})
              </h3>
              <ul className="space-y-1 text-xs text-amber-900">
                {activeDrift.alerts.map((al, i) => (
                  <li key={i}>
                    <strong className="uppercase">[{al.severity}]</strong> {al.message}
                  </li>
                ))}
              </ul>
            </section>
          )}

          {/* Charts */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-slate-900">
                  Feature Distribution Comparison
                </h2>
                <select
                  aria-label="Select column for distribution comparison"
                  value={selectedCol}
                  onChange={(e) => setSelectedCol(e.target.value)}
                  className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs"
                >
                  {(activeDrift.column_drift_details || []).map((c) => (
                    <option key={c.column} value={c.column}>
                      {c.column} (PSI: {c.psi})
                    </option>
                  ))}
                </select>
              </div>
              {colDetail ? (
                <PlotlyChart
                  data={[
                    {
                      name: "Reference (%)",
                      type: "bar",
                      x: colDetail.distribution_comparison.labels,
                      y: colDetail.distribution_comparison.reference_pct,
                      marker: { color: "#64748b" },
                    },
                    {
                      name: "Target (%)",
                      type: "bar",
                      x: colDetail.distribution_comparison.labels,
                      y: colDetail.distribution_comparison.target_pct,
                      marker: { color: "#4f46e5" },
                    },
                  ]}
                  layout={{
                    barmode: "group",
                    yaxis: { title: "Share (%)" },
                    margin: { t: 20, r: 16, b: 64, l: 48 },
                  }}
                  height={280}
                />
              ) : (
                <p className="py-12 text-center text-sm text-slate-500">No shared columns to compare.</p>
              )}
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h2 className="text-base font-semibold text-slate-900">Missing-Value Rate Comparison</h2>
              <PlotlyChart
                data={[
                  {
                    name: "Reference Missing %",
                    type: "bar",
                    x: (activeDrift.missing_rate_comparison || []).map((m) => m.column),
                    y: (activeDrift.missing_rate_comparison || []).map((m) => m.reference_missing_pct),
                    marker: { color: "#94a3b8" },
                  },
                  {
                    name: "Target Missing %",
                    type: "bar",
                    x: (activeDrift.missing_rate_comparison || []).map((m) => m.column),
                    y: (activeDrift.missing_rate_comparison || []).map((m) => m.target_missing_pct),
                    marker: { color: "#f59e0b" },
                  },
                ]}
                layout={{
                  barmode: "group",
                  yaxis: { title: "Missing (%)" },
                  margin: { t: 20, r: 16, b: 64, l: 48 },
                }}
                height={280}
              />
            </section>
          </div>

          {/* Column Metrics Table */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <h2 id="drift-col-title" className="text-base font-semibold text-slate-900">
              Statistical Drift Tests per Column
            </h2>
            <div
              tabIndex={0}
              role="region"
              aria-labelledby="drift-col-title"
              className="table-wrapper mt-4 rounded-xl border border-slate-200"
            >
              <table className="w-full border-collapse text-left text-xs">
                <thead className="bg-slate-100 font-semibold text-slate-700">
                  <tr>
                    <th className="px-3 py-2.5">Column</th>
                    <th className="px-3 py-2.5">Type</th>
                    <th className="px-3 py-2.5">PSI</th>
                    <th className="px-3 py-2.5">KS Stat / p-value</th>
                    <th className="px-3 py-2.5">Chi² Stat / p-value</th>
                    <th className="px-3 py-2.5">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {(activeDrift.column_drift_details || []).map((col) => (
                    <tr key={col.column} className="hover:bg-slate-50">
                      <td className="px-3 py-2.5 font-semibold text-slate-900">{col.column}</td>
                      <td className="px-3 py-2.5 capitalize">{col.feature_type}</td>
                      <td className="px-3 py-2.5 font-mono font-semibold">{col.psi}</td>
                      <td className="px-3 py-2.5 font-mono">
                        {col.ks_statistic !== null ? `${col.ks_statistic} (p=${col.ks_p_value})` : "-"}
                      </td>
                      <td className="px-3 py-2.5 font-mono">
                        {col.chi2_statistic !== null ? `${col.chi2_statistic} (p=${col.chi2_p_value})` : "-"}
                      </td>
                      <td className="px-3 py-2.5">
                        <SeverityBadge severity={col.drift_status} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Past Comparisons */}
          {history.length > 1 && (
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h2 className="text-sm font-semibold text-slate-900">Recent Drift Runs</h2>
              <div className="mt-3 flex flex-wrap gap-2">
                {history.map((run) => (
                  <button
                    key={run.id}
                    type="button"
                    onClick={() => {
                      setActiveDrift(run);
                      setSelectedCol(run.column_drift_details?.[0]?.column || "");
                    }}
                    className={`rounded-lg border px-3 py-1.5 text-xs font-medium ${
                      activeDrift.id === run.id
                        ? "border-indigo-600 bg-indigo-50 text-indigo-800"
                        : "border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                    }`}
                  >
                    {run.reference_label} vs {run.target_label} ({run.overall_drift_status})
                  </button>
                ))}
              </div>
            </section>
          )}
        </>
      ) : null}
    </div>
  );
}
