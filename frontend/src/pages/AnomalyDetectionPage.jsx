import React, { useCallback, useEffect, useState } from "react";
import { Check, Radar, X } from "lucide-react";
import { anomaliesApi, extractApiError } from "../api/client";
import { AlertBanner, EmptyState, LoadingSpinner, PlotlyChart } from "../components/UiStates";
import { useAuth } from "../context/AuthContext";
import { useDatasetContext } from "../context/DatasetContext";

export function AnomalyDetectionPage() {
  const { user } = useAuth();
  const { selectedVersionId } = useDatasetContext();
  const [data, setData] = useState(null);
  const [contamination, setContamination] = useState(user?.anomaly_contamination || 0.05);
  const [zThreshold, setZThreshold] = useState(3.0);
  const [iqrMultiplier, setIqrMultiplier] = useState(1.5);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [notesDraft, setNotesDraft] = useState({});

  const isViewer = user?.role === "viewer";

  const fetchAnomalies = useCallback(async () => {
    if (!selectedVersionId) return;
    setLoading(true);
    setError("");
    try {
      const res = await anomaliesApi.get(selectedVersionId, {
        review_status: statusFilter || undefined,
      });
      setData(res.data);
    } catch (err) {
      setError(extractApiError(err, "Failed to load anomaly results."));
    } finally {
      setLoading(false);
    }
  }, [selectedVersionId, statusFilter]);

  useEffect(() => {
    fetchAnomalies();
  }, [fetchAnomalies]);

  const handleRunDetection = async (e) => {
    e.preventDefault();
    if (!selectedVersionId) return;
    setRunning(true);
    setError("");
    setSuccess("");
    try {
      const res = await anomaliesApi.run(selectedVersionId, {
        contamination: Number(contamination),
        z_threshold: Number(zThreshold),
        iqr_multiplier: Number(iqrMultiplier),
      });
      setSuccess(res.data.summary?.message || "Anomaly detection completed.");
      await fetchAnomalies();
    } catch (err) {
      setError(extractApiError(err, "Anomaly detection failed."));
    } finally {
      setRunning(false);
    }
  };

  const handleReview = async (anomalyId, reviewStatus) => {
    setError("");
    try {
      await anomaliesApi.review(anomalyId, {
        review_status: reviewStatus,
        reviewer_notes: notesDraft[anomalyId] || "",
      });
      setSuccess(`Updated anomaly review status to '${reviewStatus}'. Records remain preserved.`);
      await fetchAnomalies();
    } catch (err) {
      setError(extractApiError(err, "Failed to save review."));
    }
  };

  if (!selectedVersionId) {
    return (
      <EmptyState
        title="No dataset selected"
        description="Select a dataset version to run Isolation Forest, Local Outlier Factor, IQR, and Z-Score anomaly detection."
      />
    );
  }

  const results = data?.results || [];
  const mc = data?.method_counts || {};

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">ML Anomaly Detection</h1>
        <p className="text-sm text-slate-600">
          Multi-algorithm outlier detection (Isolation Forest, Local Outlier Factor, IQR, Z-score). Suspicious rows are flagged for review and never auto-deleted.
        </p>
      </div>

      <AlertBanner type="error" message={error} onDismiss={() => setError("")} />
      <AlertBanner type="success" message={success} onDismiss={() => setSuccess("")} />

      {/* Detection Parameters Form */}
      <form
        onSubmit={handleRunDetection}
        className="grid grid-cols-1 gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs sm:grid-cols-4"
      >
        <div>
          <label htmlFor="anom-contam" className="block text-xs font-semibold text-slate-600">
            ML Contamination (0.01–0.45)
          </label>
          <input
            id="anom-contam"
            type="number"
            step="0.01"
            min="0.01"
            max="0.45"
            value={contamination}
            onChange={(e) => setContamination(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label htmlFor="anom-z" className="block text-xs font-semibold text-slate-600">
            Z-Score Threshold
          </label>
          <input
            id="anom-z"
            type="number"
            step="0.1"
            min="1.5"
            max="6.0"
            value={zThreshold}
            onChange={(e) => setZThreshold(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label htmlFor="anom-iqr" className="block text-xs font-semibold text-slate-600">
            IQR Multiplier
          </label>
          <input
            id="anom-iqr"
            type="number"
            step="0.1"
            min="1.0"
            max="4.0"
            value={iqrMultiplier}
            onChange={(e) => setIqrMultiplier(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <div className="flex items-end">
          <button
            type="submit"
            disabled={running}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            <Radar className="h-4 w-4" aria-hidden="true" />
            {running ? "Running Models..." : "Run Detection"}
          </button>
        </div>
      </form>

      {loading ? (
        <LoadingSpinner label="Loading anomaly results..." />
      ) : data ? (
        <>
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h2 className="text-base font-semibold text-slate-900">Detections by Algorithm</h2>
              <PlotlyChart
                data={[
                  {
                    type: "bar",
                    x: ["Isolation Forest", "Local Outlier Factor", "IQR Fence", "Z-Score"],
                    y: [
                      mc.isolation_forest || 0,
                      mc.local_outlier_factor || 0,
                      mc.iqr || 0,
                      mc.zscore || 0,
                    ],
                    marker: { color: ["#4f46e5", "#0ea5e9", "#f59e0b", "#ef4444"] },
                  },
                ]}
                layout={{ yaxis: { title: "Flagged Rows" }, margin: { t: 20, r: 16, b: 48, l: 48 } }}
                height={260}
              />
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h2 className="text-base font-semibold text-slate-900">Anomaly Score Distribution</h2>
              {results.length > 0 ? (
                <PlotlyChart
                  data={[
                    {
                      type: "scatter",
                      mode: "markers",
                      x: results.map((r) => r.row_index),
                      y: results.map((r) => r.composite_anomaly_score),
                      text: results.map((r) => `Row ${r.row_index}: ${r.methods_flagged.join(", ")}`),
                      marker: {
                        size: 10,
                        color: results.map((r) => r.composite_anomaly_score),
                        colorscale: "YlOrRd",
                        showscale: true,
                      },
                    },
                  ]}
                  layout={{
                    xaxis: { title: "Row Index" },
                    yaxis: { title: "Composite Score", range: [0, 1.05] },
                    margin: { t: 20, r: 16, b: 48, l: 48 },
                  }}
                  height={260}
                />
              ) : (
                <p className="py-16 text-center text-sm text-slate-500">
                  No anomalies flagged yet. Click "Run Detection" above.
                </p>
              )}
            </section>
          </div>

          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 id="anom-table-title" className="text-base font-semibold text-slate-900">
                Suspicious Records ({results.length})
              </h2>
              <select
                aria-label="Filter anomalies by review status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
              >
                <option value="">All Review Statuses</option>
                <option value="pending">Pending Review</option>
                <option value="confirmed">Confirmed Anomaly</option>
                <option value="dismissed">Dismissed</option>
                <option value="false_positive">False Positive</option>
              </select>
            </div>

            <div
              tabIndex={0}
              role="region"
              aria-labelledby="anom-table-title"
              className="table-wrapper mt-4 rounded-xl border border-slate-200"
            >
              <table className="w-full border-collapse text-left text-xs">
                <thead className="bg-slate-100 font-semibold text-slate-700">
                  <tr>
                    <th className="px-3 py-2.5">Row</th>
                    <th className="px-3 py-2.5">Composite</th>
                    <th className="px-3 py-2.5">IF / LOF</th>
                    <th className="px-3 py-2.5">Methods</th>
                    <th className="px-3 py-2.5">Affected Columns</th>
                    <th className="px-3 py-2.5">Explanation</th>
                    <th className="px-3 py-2.5">Review</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {results.map((anom) => (
                    <tr key={anom.id} className="hover:bg-slate-50 align-top">
                      <td className="px-3 py-2.5 font-mono font-semibold text-slate-900">
                        #{anom.row_index}
                      </td>
                      <td className="px-3 py-2.5 font-mono font-bold text-rose-700">
                        {anom.composite_anomaly_score.toFixed(3)}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-slate-600">
                        {anom.isolation_forest_score?.toFixed(2)} / {anom.lof_score?.toFixed(2)}
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="flex flex-wrap gap-1">
                          {(anom.methods_flagged || []).map((m) => (
                            <span
                              key={m}
                              className="rounded bg-indigo-50 px-1.5 py-0.5 text-[11px] font-medium text-indigo-700"
                            >
                              {m}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td className="px-3 py-2.5 font-mono text-slate-700">
                        {(anom.affected_columns || []).join(", ")}
                      </td>
                      <td className="max-w-sm px-3 py-2.5 text-slate-700">{anom.explanation}</td>
                      <td className="px-3 py-2.5">
                        <div className="space-y-1.5">
                          <span className="inline-block rounded-full bg-slate-100 px-2 py-0.5 font-semibold capitalize text-slate-700">
                            {anom.review_status.replace("_", " ")}
                          </span>
                          {!isViewer && (
                            <div className="flex flex-col gap-1">
                              <input
                                type="text"
                                placeholder="Reviewer note..."
                                value={notesDraft[anom.id] ?? anom.reviewer_notes ?? ""}
                                onChange={(e) =>
                                  setNotesDraft((p) => ({ ...p, [anom.id]: e.target.value }))
                                }
                                className="w-36 rounded border border-slate-300 px-2 py-1 text-[11px]"
                              />
                              <div className="flex gap-1">
                                <button
                                  type="button"
                                  onClick={() => handleReview(anom.id, "confirmed")}
                                  title="Confirm Anomaly"
                                  className="inline-flex items-center gap-0.5 rounded bg-emerald-600 px-2 py-1 text-[11px] font-medium text-white hover:bg-emerald-700"
                                >
                                  <Check className="h-3 w-3" /> Confirm
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleReview(anom.id, "false_positive")}
                                  title="Mark False Positive"
                                  className="inline-flex items-center gap-0.5 rounded bg-slate-600 px-2 py-1 text-[11px] font-medium text-white hover:bg-slate-700"
                                >
                                  <X className="h-3 w-3" /> FP
                                </button>
                              </div>
                            </div>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                  {results.length === 0 && (
                    <tr>
                      <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                        No suspicious records found. Click "Run Detection" to scan this version.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </>
      ) : null}
    </div>
  );
}
