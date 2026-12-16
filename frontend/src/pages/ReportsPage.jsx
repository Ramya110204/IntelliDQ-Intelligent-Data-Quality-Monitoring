import React, { useCallback, useEffect, useState } from "react";
import { Download, FileSpreadsheet, FileText, Trash2 } from "lucide-react";
import { driftApi, extractApiError, reportsApi } from "../api/client";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { AlertBanner, EmptyState, LoadingSpinner } from "../components/UiStates";
import { useDatasetContext } from "../context/DatasetContext";

const REPORT_TYPES = [
  { value: "profiling", label: "Dataset Profiling Report" },
  { value: "quality", label: "Data Quality Assessment Report" },
  { value: "anomaly", label: "Anomaly Detection Report" },
  { value: "drift", label: "Data Drift Report" },
  { value: "cleaning_history", label: "Cleaning History Report" },
  { value: "before_after", label: "Before-and-After Comparison Report" },
];

export function ReportsPage() {
  const { versions, selectedVersionId } = useDatasetContext();
  const [reports, setReports] = useState([]);
  const [driftRuns, setDriftRuns] = useState([]);

  const [reportType, setReportType] = useState("quality");
  const [reportFormat, setReportFormat] = useState("pdf");
  const [targetVersionId, setTargetVersionId] = useState("");
  const [compareVersionId, setCompareVersionId] = useState("");
  const [driftResultId, setDriftResultId] = useState("");

  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [deleteTarget, setDeleteTarget] = useState(null);

  useEffect(() => {
    if (selectedVersionId) {
      setTargetVersionId(selectedVersionId);
    }
    if (versions.length > 0) {
      const orig = versions.find((v) => v.is_original) || versions[versions.length - 1];
      setCompareVersionId(orig.id);
    }
  }, [selectedVersionId, versions]);

  const fetchReportsAndDrift = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [repRes, driftRes] = await Promise.all([reportsApi.list(), driftApi.list()]);
      setReports(repRes.data || []);
      const drifts = driftRes.data || [];
      setDriftRuns(drifts);
      if (drifts.length > 0 && !driftResultId) {
        setDriftResultId(drifts[0].id);
      }
    } catch (err) {
      setError(extractApiError(err, "Failed to load reports."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchReportsAndDrift();
  }, [fetchReportsAndDrift]);

  const handleGenerate = async (e) => {
    e.preventDefault();
    setGenerating(true);
    setError("");
    setSuccess("");
    try {
      const payload = {
        report_type: reportType,
        report_format: reportFormat,
      };
      if (reportType === "drift") {
        if (!driftResultId) {
          setError("Run a Data Drift comparison first before generating a Drift report.");
          setGenerating(false);
          return;
        }
        payload.drift_result_id = driftResultId;
      } else {
        if (!targetVersionId) {
          setError("Select a dataset version first.");
          setGenerating(false);
          return;
        }
        payload.dataset_version_id = targetVersionId;
        if (reportType === "before_after" && compareVersionId) {
          payload.compare_version_id = compareVersionId;
        }
      }

      const res = await reportsApi.generate(payload);
      setSuccess(`Generated '${res.data.title}' (${res.data.report_format.toUpperCase()}).`);
      await fetchReportsAndDrift();
    } catch (err) {
      setError(extractApiError(err, "Failed to generate report."));
    } finally {
      setGenerating(false);
    }
  };

  const handleDownload = async (report) => {
    try {
      const res = await reportsApi.download(report.id);
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${report.report_type}_report.${report.report_format}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(extractApiError(err, "Download failed."));
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    const target = deleteTarget;
    setDeleteTarget(null);
    try {
      await reportsApi.remove(target.id);
      setSuccess("Deleted report.");
      await fetchReportsAndDrift();
    } catch (err) {
      setError(extractApiError(err, "Failed to delete report."));
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Analytical Reports</h1>
        <p className="text-sm text-slate-600">
          Generate and download executive PDF, Excel (.xlsx), and CSV reports across profiling, quality, anomalies, drift, and cleaning history.
        </p>
      </div>

      <AlertBanner type="error" message={error} onDismiss={() => setError("")} />
      <AlertBanner type="success" message={success} onDismiss={() => setSuccess("")} />

      <form
        onSubmit={handleGenerate}
        className="grid grid-cols-1 gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs lg:grid-cols-4"
      >
        <div>
          <label htmlFor="rep-type" className="block text-xs font-semibold text-slate-600">
            Report Type
          </label>
          <select
            id="rep-type"
            value={reportType}
            onChange={(e) => setReportType(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          >
            {REPORT_TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="rep-format" className="block text-xs font-semibold text-slate-600">
            Export Format
          </label>
          <select
            id="rep-format"
            value={reportFormat}
            onChange={(e) => setReportFormat(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          >
            <option value="pdf">PDF Document (.pdf)</option>
            <option value="xlsx">Excel Workbook (.xlsx)</option>
            <option value="csv">CSV File (.csv)</option>
          </select>
        </div>

        {reportType === "drift" ? (
          <div>
            <label htmlFor="rep-drift" className="block text-xs font-semibold text-slate-600">
              Drift Comparison Run
            </label>
            <select
              id="rep-drift"
              value={driftResultId}
              onChange={(e) => setDriftResultId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            >
              {driftRuns.length === 0 && <option value="">No drift comparisons yet</option>}
              {driftRuns.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.reference_label} vs {d.target_label} ({d.overall_drift_status})
                </option>
              ))}
            </select>
          </div>
        ) : (
          <div>
            <label htmlFor="rep-ver" className="block text-xs font-semibold text-slate-600">
              Target Dataset Version
            </label>
            <select
              id="rep-ver"
              value={targetVersionId}
              onChange={(e) => setTargetVersionId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            >
              {versions.length === 0 && <option value="">Select a dataset first</option>}
              {versions.map((v) => (
                <option key={v.id} value={v.id}>
                  v{v.version_number} ({v.is_original ? "Original" : "Cleaned"} · {v.row_count} rows)
                </option>
              ))}
            </select>
          </div>
        )}

        <div className="flex items-end">
          <button
            type="submit"
            disabled={generating}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            <FileText className="h-4 w-4" aria-hidden="true" />
            {generating ? "Generating..." : "Generate Report"}
          </button>
        </div>

        {reportType === "before_after" && versions.length > 0 && (
          <div className="lg:col-span-2">
            <label htmlFor="rep-compare-ver" className="block text-xs font-semibold text-slate-600">
              Baseline ("Before") Version for Comparison
            </label>
            <select
              id="rep-compare-ver"
              value={compareVersionId}
              onChange={(e) => setCompareVersionId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            >
              {versions.map((v) => (
                <option key={v.id} value={v.id}>
                  v{v.version_number} ({v.is_original ? "Original" : "Cleaned"})
                </option>
              ))}
            </select>
          </div>
        )}
      </form>

      {loading ? (
        <LoadingSpinner label="Loading generated reports..." />
      ) : reports.length === 0 ? (
        <EmptyState
          title="No reports generated yet"
          description="Select a report type and format above to export PDF, Excel, or CSV analytics."
        />
      ) : (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 id="reports-table-title" className="text-base font-semibold text-slate-900">
            Generated Reports ({reports.length})
          </h2>
          <div
            tabIndex={0}
            role="region"
            aria-labelledby="reports-table-title"
            className="table-wrapper mt-4 rounded-xl border border-slate-200"
          >
            <table className="w-full border-collapse text-left text-xs">
              <thead className="bg-slate-100 font-semibold text-slate-700">
                <tr>
                  <th className="px-3 py-2.5">Title</th>
                  <th className="px-3 py-2.5">Type</th>
                  <th className="px-3 py-2.5">Format</th>
                  <th className="px-3 py-2.5">Generated By</th>
                  <th className="px-3 py-2.5">Created</th>
                  <th className="px-3 py-2.5">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {reports.map((rep) => (
                  <tr key={rep.id} className="hover:bg-slate-50">
                    <td className="px-3 py-2.5 font-semibold text-slate-900">{rep.title}</td>
                    <td className="px-3 py-2.5 capitalize">{rep.report_type.replace(/_/g, " ")}</td>
                    <td className="px-3 py-2.5">
                      <span className="inline-flex items-center gap-1 rounded bg-indigo-50 px-2 py-0.5 font-mono font-semibold uppercase text-indigo-700">
                        <FileSpreadsheet className="h-3 w-3" aria-hidden="true" />
                        {rep.report_format}
                      </span>
                    </td>
                    <td className="px-3 py-2.5">{rep.generated_by_username || "-"}</td>
                    <td className="px-3 py-2.5 text-slate-500">
                      {new Date(rep.created_at).toLocaleString()}
                    </td>
                    <td className="px-3 py-2.5">
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => handleDownload(rep)}
                          className="inline-flex items-center gap-1 rounded bg-indigo-600 px-2.5 py-1 font-semibold text-white hover:bg-indigo-700"
                        >
                          <Download className="h-3 w-3" aria-hidden="true" />
                          Download
                        </button>
                        <button
                          type="button"
                          onClick={() => setDeleteTarget(rep)}
                          aria-label={`Delete report ${rep.title}`}
                          className="inline-flex items-center gap-1 rounded border border-rose-200 bg-rose-50 px-2 py-1 text-rose-700 hover:bg-rose-100"
                        >
                          <Trash2 className="h-3 w-3" aria-hidden="true" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Report?"
        message={`Remove generated report '${deleteTarget?.title}'?`}
        confirmLabel="Delete Report"
        onConfirm={handleConfirmDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
