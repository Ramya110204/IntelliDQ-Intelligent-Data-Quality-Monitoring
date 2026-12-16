import React, { useCallback, useEffect, useState } from "react";
import { Check, Eye, Play, Sparkles, Wand2, X } from "lucide-react";
import { cleaningApi, extractApiError } from "../api/client";
import { AlertBanner, EmptyState, LoadingSpinner } from "../components/UiStates";
import { useAuth } from "../context/AuthContext";
import { useDatasetContext } from "../context/DatasetContext";

export function DataCleaningPage() {
  const { user } = useAuth();
  const { selectedDatasetId, selectedVersion, selectedVersionId, refreshDatasets } = useDatasetContext();
  const [operations, setOperations] = useState([]);
  const [previewData, setPreviewData] = useState(null);
  const [customOps, setCustomOps] = useState([]);
  const [customDraft, setCustomDraft] = useState({
    operation_type: "missing_imputation",
    column_name: "",
    strategy: "median",
    fill_value: "",
    target_type: "numeric",
    date_format: "%Y-%m-%d",
    cat_mode: "canonical_mode",
    outlier_method: "winsorize_iqr",
  });
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const isViewer = user?.role === "viewer";
  const columns = (selectedVersion?.columns_metadata || []).map((c) => c.name);

  const fetchOperations = useCallback(async () => {
    if (!selectedVersionId) return;
    setLoading(true);
    setError("");
    try {
      const res = await cleaningApi.list(selectedVersionId, "dataset");
      setOperations(res.data || []);
    } catch (err) {
      setError(extractApiError(err, "Failed to load cleaning operations."));
    } finally {
      setLoading(false);
    }
  }, [selectedVersionId]);

  useEffect(() => {
    setPreviewData(null);
    fetchOperations();
  }, [fetchOperations]);

  const handleGenerateRecommendations = async () => {
    if (!selectedVersionId) return;
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      const res = await cleaningApi.recommend(selectedVersionId);
      setSuccess(`Generated ${res.data.length} intelligent cleaning recommendation(s).`);
      await fetchOperations();
    } catch (err) {
      setError(extractApiError(err, "Failed to generate recommendations."));
    } finally {
      setBusy(false);
    }
  };

  const handleDecision = async (opId, decision) => {
    setError("");
    try {
      await cleaningApi.decide(opId, decision);
      await fetchOperations();
    } catch (err) {
      setError(extractApiError(err, `Failed to ${decision} operation.`));
    }
  };

  const currentOps = operations.filter(
    (o) => o.source_version === selectedVersionId && o.status !== "applied"
  );
  const approvedOps = currentOps.filter((o) => o.status === "approved");
  const historyOps = operations.filter((o) => o.status === "applied" || o.status === "rejected");

  const handleAddCustomOp = (e) => {
    e.preventDefault();
    const isDatasetLevel = customDraft.operation_type === "duplicate_removal";
    const col = isDatasetLevel ? "__dataset__" : customDraft.column_name;
    if (!isDatasetLevel && !col) {
      setError("Select a target column for the custom cleaning operation.");
      return;
    }
    const params = {};
    if (customDraft.operation_type === "missing_imputation") {
      params.strategy = customDraft.strategy;
      if (customDraft.strategy === "constant") params.fill_value = customDraft.fill_value;
    } else if (customDraft.operation_type === "duplicate_removal") {
      params.keep = "first";
    } else if (customDraft.operation_type === "dtype_correction") {
      params.target_type = customDraft.target_type;
    } else if (customDraft.operation_type === "date_standardization") {
      params.date_format = customDraft.date_format || "%Y-%m-%d";
    } else if (customDraft.operation_type === "categorical_standardization") {
      params.mode = customDraft.cat_mode;
    } else if (customDraft.operation_type === "invalid_value_handling") {
      params.action = "clamp_non_negative";
    } else if (customDraft.operation_type === "outlier_treatment") {
      params.method = customDraft.outlier_method;
    }
    setCustomOps((prev) => [
      ...prev,
      { operation_type: customDraft.operation_type, column_name: col, parameters: params },
    ]);
  };

  const handlePreviewApproved = async () => {
    const ids = (approvedOps.length > 0 ? approvedOps : currentOps).map((o) => o.id);
    if (ids.length === 0 && customOps.length === 0) return;
    setBusy(true);
    setError("");
    try {
      const res = await cleaningApi.preview(selectedVersionId, {
        operation_ids: ids,
        custom_operations: customOps,
      });
      setPreviewData(res.data);
    } catch (err) {
      setError(extractApiError(err, "Failed to preview cleaning impact."));
    } finally {
      setBusy(false);
    }
  };

  const handleApplyApproved = async () => {
    if (approvedOps.length === 0 && customOps.length === 0) {
      setError("Approve at least one cleaning operation or add a custom operation before applying.");
      return;
    }
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      const res = await cleaningApi.apply(selectedVersionId, {
        operation_ids: approvedOps.map((o) => o.id),
        custom_operations: customOps,
      });
      setPreviewData(null);
      setCustomOps([]);
      setSuccess(
        `Created cleaned version v${res.data.new_version_number} (New DQ Score: ${res.data.new_overall_dq_score}/100). Original dataset remains untouched.`
      );
      await refreshDatasets(selectedDatasetId, res.data.new_version_id);
      await fetchOperations();
    } catch (err) {
      setError(extractApiError(err, "Failed to apply cleaning operations."));
    } finally {
      setBusy(false);
    }
  };

  if (!selectedVersionId) {
    return (
      <EmptyState
        title="No dataset selected"
        description="Select a dataset version to generate intelligent cleaning recommendations and produce a cleaned version."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Intelligent Data Cleaning</h1>
          <p className="text-sm text-slate-600">
            Review automated recommendations, preview diffs & projected DQ scores, and apply approved steps to a brand-new version.
          </p>
        </div>

        {!isViewer && (
          <div className="flex flex-wrap gap-2.5">
            <button
              type="button"
              onClick={handleGenerateRecommendations}
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 px-3.5 py-2 text-sm font-semibold text-indigo-700 hover:bg-indigo-100 disabled:opacity-50"
            >
              <Wand2 className="h-4 w-4" aria-hidden="true" />
              Generate Recommendations
            </button>
            <button
              type="button"
              onClick={handlePreviewApproved}
              disabled={busy || (currentOps.length === 0 && customOps.length === 0)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              <Eye className="h-4 w-4" aria-hidden="true" />
              Preview Impact
            </button>
            <button
              type="button"
              onClick={handleApplyApproved}
              disabled={busy || (approvedOps.length === 0 && customOps.length === 0)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              <Play className="h-4 w-4" aria-hidden="true" />
              Apply Cleaning ({approvedOps.length + customOps.length})
            </button>
          </div>
        )}
      </div>

      <AlertBanner type="error" message={error} onDismiss={() => setError("")} />
      <AlertBanner type="success" message={success} onDismiss={() => setSuccess("")} />

      {!isViewer && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-sm font-semibold text-slate-900">Configure Custom Cleaning Operation</h2>
          <form onSubmit={handleAddCustomOp} className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-4">
            <select
              aria-label="Custom operation type"
              value={customDraft.operation_type}
              onChange={(e) => setCustomDraft((d) => ({ ...d, operation_type: e.target.value }))}
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
            >
              <option value="missing_imputation">Missing-Value Imputation</option>
              <option value="duplicate_removal">Duplicate Removal</option>
              <option value="dtype_correction">Data Type Correction</option>
              <option value="date_standardization">Date Format Standardization</option>
              <option value="categorical_standardization">Categorical Standardization</option>
              <option value="invalid_value_handling">Invalid-Value Handling</option>
              <option value="outlier_treatment">Outlier Treatment</option>
            </select>

            <select
              aria-label="Custom operation column"
              disabled={customDraft.operation_type === "duplicate_removal"}
              value={customDraft.column_name}
              onChange={(e) => setCustomDraft((d) => ({ ...d, column_name: e.target.value }))}
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs disabled:bg-slate-100"
            >
              <option value="">
                {customDraft.operation_type === "duplicate_removal" ? "Whole Dataset" : "Select column..."}
              </option>
              {columns.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>

            {customDraft.operation_type === "missing_imputation" && (
              <select
                aria-label="Imputation strategy"
                value={customDraft.strategy}
                onChange={(e) => setCustomDraft((d) => ({ ...d, strategy: e.target.value }))}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
              >
                <option value="median">Median</option>
                <option value="mean">Mean</option>
                <option value="mode">Mode</option>
                <option value="ffill">Forward Fill</option>
                <option value="bfill">Backward Fill</option>
                <option value="drop_rows">Drop Missing Rows</option>
              </select>
            )}

            {customDraft.operation_type === "categorical_standardization" && (
              <select
                aria-label="Categorical normalization mode"
                value={customDraft.cat_mode}
                onChange={(e) => setCustomDraft((d) => ({ ...d, cat_mode: e.target.value }))}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
              >
                <option value="canonical_mode">Canonical Most Frequent</option>
                <option value="trim_and_title">Trim & Title Case</option>
                <option value="trim_and_lower">Trim & Lowercase</option>
                <option value="trim_and_upper">Trim & Uppercase</option>
              </select>
            )}

            {customDraft.operation_type === "outlier_treatment" && (
              <select
                aria-label="Outlier treatment method"
                value={customDraft.outlier_method}
                onChange={(e) => setCustomDraft((d) => ({ ...d, outlier_method: e.target.value }))}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
              >
                <option value="winsorize_iqr">Winsorize to IQR Fences</option>
                <option value="median_replace">Replace with Median</option>
                <option value="flag_column">Add Outlier Flag Column</option>
              </select>
            )}

            {customDraft.operation_type === "dtype_correction" && (
              <select
                aria-label="Target data type"
                value={customDraft.target_type}
                onChange={(e) => setCustomDraft((d) => ({ ...d, target_type: e.target.value }))}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
              >
                <option value="numeric">Numeric</option>
                <option value="datetime">Datetime</option>
                <option value="boolean">Boolean</option>
                <option value="string">String (Trimmed)</option>
              </select>
            )}

            {!["missing_imputation", "categorical_standardization", "outlier_treatment", "dtype_correction"].includes(
              customDraft.operation_type
            ) && <div className="hidden sm:block" />}

            <button
              type="submit"
              className="rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white hover:bg-slate-800"
            >
              + Queue Custom Step
            </button>
          </form>

          {customOps.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {customOps.map((co, i) => (
                <span
                  key={i}
                  className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-800"
                >
                  {co.operation_type.replace(/_/g, " ")} ({co.column_name})
                  <button
                    type="button"
                    onClick={() => setCustomOps((p) => p.filter((_, idx) => idx !== i))}
                    aria-label="Remove queued step"
                    className="text-indigo-600 hover:text-rose-600"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </span>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Preview Impact Panel */}
      {previewData && (
        <section className="rounded-2xl border border-indigo-200 bg-indigo-50/60 p-5">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="text-base font-bold text-indigo-950">Cleaning Impact Simulation</h2>
              <p className="text-xs text-indigo-800">
                Rows: {previewData.rows_before} → {previewData.rows_after} · Overall DQ Score:{" "}
                <strong>{previewData.score_before}</strong> →{" "}
                <strong>{previewData.projected_score_after}</strong> (
                <span className="text-emerald-700 font-bold">
                  {previewData.score_improvement >= 0 ? "+" : ""}
                  {previewData.score_improvement} pts
                </span>
                )
              </p>
            </div>
            <button
              type="button"
              onClick={() => setPreviewData(null)}
              className="text-xs font-semibold text-indigo-700 underline"
            >
              Close Preview
            </button>
          </div>

          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-5">
            {Object.entries(previewData.dimension_comparison || {}).map(([dim, [b, a]]) => (
              <div key={dim} className="rounded-xl bg-white p-3 text-xs shadow-2xs">
                <p className="font-semibold capitalize text-slate-500">{dim}</p>
                <p className="mt-1 font-mono font-bold text-slate-900">
                  {b} → <span className="text-emerald-700">{a}</span>
                </p>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Recommended / Pending Operations */}
      {loading ? (
        <LoadingSpinner label="Loading cleaning recommendations..." />
      ) : (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 id="clean-rec-title" className="text-base font-semibold text-slate-900">
            Pending & Approved Operations for Current Version ({currentOps.length})
          </h2>
          {currentOps.length === 0 ? (
            <div className="mt-4 rounded-xl border border-dashed border-slate-200 py-10 text-center text-sm text-slate-500">
              <Sparkles className="mx-auto mb-2 h-6 w-6 text-indigo-500" aria-hidden="true" />
              Click <strong>Generate Recommendations</strong> to analyse this version and propose cleaning actions.
            </div>
          ) : (
            <div
              tabIndex={0}
              role="region"
              aria-labelledby="clean-rec-title"
              className="table-wrapper mt-4 rounded-xl border border-slate-200"
            >
              <table className="w-full border-collapse text-left text-xs">
                <thead className="bg-slate-100 font-semibold text-slate-700">
                  <tr>
                    <th className="px-3 py-2.5">Operation</th>
                    <th className="px-3 py-2.5">Column</th>
                    <th className="px-3 py-2.5">Reason & Parameters</th>
                    <th className="px-3 py-2.5">Est. Rows</th>
                    <th className="px-3 py-2.5">Sample Diff</th>
                    <th className="px-3 py-2.5">Status</th>
                    {!isViewer && <th className="px-3 py-2.5">Decision</th>}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {currentOps.map((op) => (
                    <tr key={op.id} className="hover:bg-slate-50 align-top">
                      <td className="px-3 py-2.5 font-semibold capitalize text-slate-900">
                        {op.operation_type.replace(/_/g, " ")}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-indigo-700">{op.column_name}</td>
                      <td className="max-w-sm px-3 py-2.5 text-slate-700">
                        <p>{op.recommendation_reason}</p>
                        <p className="mt-1 font-mono text-[11px] text-slate-500">
                          {JSON.stringify(op.parameters)}
                        </p>
                      </td>
                      <td className="px-3 py-2.5 font-mono">{op.estimated_rows_affected}</td>
                      <td className="max-w-xs px-3 py-2.5 font-mono text-[11px] text-slate-600">
                        {(op.preview_diff?.sample_changes || []).slice(0, 2).map((ch, idx) => (
                          <div key={idx}>
                            #{ch.row_index}: {String(ch.before ?? "NULL")} →{" "}
                            <span className="text-emerald-700 font-semibold">{String(ch.after)}</span>
                          </div>
                        ))}
                      </td>
                      <td className="px-3 py-2.5">
                        <span
                          className={`rounded-full px-2 py-0.5 font-semibold capitalize ${
                            op.status === "approved"
                              ? "bg-emerald-100 text-emerald-800"
                              : "bg-amber-100 text-amber-800"
                          }`}
                        >
                          {op.status}
                        </span>
                      </td>
                      {!isViewer && (
                        <td className="px-3 py-2.5">
                          <div className="flex gap-1.5">
                            <button
                              type="button"
                              onClick={() => handleDecision(op.id, "approve")}
                              className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2 py-1 font-medium text-white hover:bg-emerald-700"
                            >
                              <Check className="h-3 w-3" /> Approve
                            </button>
                            <button
                              type="button"
                              onClick={() => handleDecision(op.id, "reject")}
                              className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2 py-1 font-medium text-slate-700 hover:bg-slate-100"
                            >
                              <X className="h-3 w-3" /> Reject
                            </button>
                          </div>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {/* Cleaning History */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 id="clean-hist-title" className="text-base font-semibold text-slate-900">
          Dataset Cleaning History ({historyOps.length})
        </h2>
        <div
          tabIndex={0}
          role="region"
          aria-labelledby="clean-hist-title"
          className="table-wrapper mt-4 rounded-xl border border-slate-200"
        >
          <table className="w-full border-collapse text-left text-xs">
            <thead className="bg-slate-100 font-semibold text-slate-700">
              <tr>
                <th className="px-3 py-2.5">Operation</th>
                <th className="px-3 py-2.5">Column</th>
                <th className="px-3 py-2.5">Versions</th>
                <th className="px-3 py-2.5">Rows Affected</th>
                <th className="px-3 py-2.5">Status</th>
                <th className="px-3 py-2.5">By</th>
                <th className="px-3 py-2.5">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {historyOps.map((op) => (
                <tr key={op.id} className="hover:bg-slate-50">
                  <td className="px-3 py-2 font-semibold capitalize">
                    {op.operation_type.replace(/_/g, " ")}
                  </td>
                  <td className="px-3 py-2 font-mono">{op.column_name}</td>
                  <td className="px-3 py-2">
                    v{op.source_version_number} →{" "}
                    {op.target_version_number ? `v${op.target_version_number}` : "-"}
                  </td>
                  <td className="px-3 py-2">{op.actual_rows_affected ?? op.estimated_rows_affected}</td>
                  <td className="px-3 py-2">
                    <span
                      className={`rounded-full px-2 py-0.5 font-semibold capitalize ${
                        op.status === "applied"
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      {op.status}
                    </span>
                  </td>
                  <td className="px-3 py-2">{op.approved_by_username || "-"}</td>
                  <td className="px-3 py-2 text-slate-500">
                    {new Date(op.applied_at || op.created_at).toLocaleString()}
                  </td>
                </tr>
              ))}
              {historyOps.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-4 py-6 text-center text-slate-500">
                    No applied or rejected cleaning operations yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
