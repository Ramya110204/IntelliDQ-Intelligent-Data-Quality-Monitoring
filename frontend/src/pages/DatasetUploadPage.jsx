import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { CheckCircle2, FileSpreadsheet, UploadCloud } from "lucide-react";
import { datasetsApi, extractApiError, profilingApi, qualityApi } from "../api/client";
import { AlertBanner } from "../components/UiStates";
import { useAuth } from "../context/AuthContext";
import { useDatasetContext } from "../context/DatasetContext";

export function DatasetUploadPage() {
  const { user } = useAuth();
  const { refreshDatasets } = useDatasetContext();
  const navigate = useNavigate();

  const [file, setFile] = useState(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [notes, setNotes] = useState("");
  const [autoAnalyze, setAutoAnalyze] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [error, setError] = useState("");

  const isViewer = user?.role === "viewer";

  const handleFilePick = (picked) => {
    setError("");
    if (!picked) return;
    const lower = picked.name.toLowerCase();
    if (!lower.endsWith(".csv") && !lower.endsWith(".xlsx")) {
      setError("Unsupported file format. Only .csv and .xlsx files are accepted.");
      return;
    }
    if (picked.size > 50 * 1024 * 1024) {
      setError("File exceeds maximum upload limit of 50 MB.");
      return;
    }
    setFile(picked);
    if (!name) {
      setName(picked.name.replace(/\.(csv|xlsx)$/i, ""));
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!file) {
      setError("Please select a CSV or Excel (.xlsx) file to upload.");
      return;
    }
    setError("");
    setUploading(true);
    setStatusMsg("Validating and securely storing original dataset...");

    try {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("name", name.trim() || file.name);
      formData.append("description", description.trim());
      formData.append("notes", notes.trim() || "Initial original upload");

      const res = await datasetsApi.upload(formData);
      const dataset = res.data.dataset;
      const version = res.data.version;

      if (autoAnalyze) {
        setStatusMsg("Running automated profiling and quality assessment...");
        await Promise.all([
          profilingApi.run(version.id, true),
          qualityApi.run(version.id, {}),
        ]);
      }

      await refreshDatasets(dataset.id, version.id);
      navigate("/quality");
    } catch (err) {
      setError(extractApiError(err, "Upload failed."));
      setStatusMsg("");
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Dataset Upload</h1>
        <p className="text-sm text-slate-600">
          Upload CSV or Excel (.xlsx) datasets. Original files are preserved immutably and stored separately from metadata.
        </p>
      </div>

      {isViewer && (
        <AlertBanner
          type="warning"
          message="Your account has Viewer (read-only) permissions. Uploading new datasets requires Analyst or Administrator role."
        />
      )}

      <AlertBanner type="error" message={error} onDismiss={() => setError("")} />
      {statusMsg && !error && <AlertBanner type="info" message={statusMsg} />}

      <form onSubmit={handleSubmit} className="space-y-5 rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div>
          <label
            htmlFor="dataset-file-input"
            className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-50/70 px-6 py-10 text-center transition hover:border-indigo-400 hover:bg-indigo-50/40"
          >
            <UploadCloud className="h-10 w-10 text-indigo-600" aria-hidden="true" />
            <span className="mt-3 text-sm font-semibold text-slate-900">
              {file ? file.name : "Click to select a CSV or Excel (.xlsx) file"}
            </span>
            <span className="mt-1 text-xs text-slate-500">
              {file
                ? `${(file.size / 1024).toFixed(1)} KB selected`
                : "Maximum file size: 50 MB · Strict extension & MIME validation"}
            </span>
            <input
              id="dataset-file-input"
              name="file"
              type="file"
              accept=".csv,.xlsx"
              disabled={isViewer || uploading}
              onChange={(e) => handleFilePick(e.target.files?.[0])}
              className="sr-only"
            />
          </label>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="ds-name" className="block text-sm font-medium text-slate-700">
              Dataset Name <span aria-hidden="true" className="text-rose-600">*</span>
            </label>
            <input
              id="ds-name"
              type="text"
              required
              disabled={isViewer || uploading}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Customer Transactions Q4"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="ds-notes" className="block text-sm font-medium text-slate-700">
              Version Notes
            </label>
            <input
              id="ds-notes"
              type="text"
              disabled={isViewer || uploading}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="e.g., Raw export from CRM"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
        </div>

        <div>
          <label htmlFor="ds-desc" className="block text-sm font-medium text-slate-700">
            Description
          </label>
          <textarea
            id="ds-desc"
            rows={3}
            disabled={isViewer || uploading}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Describe the source system, business domain, or expected schema..."
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div className="flex items-center gap-2.5">
          <input
            id="auto-analyze-toggle"
            type="checkbox"
            checked={autoAnalyze}
            disabled={isViewer || uploading}
            onChange={(e) => setAutoAnalyze(e.target.checked)}
            className="h-4 w-4 rounded border-slate-300 text-indigo-600"
          />
          <label htmlFor="auto-analyze-toggle" className="text-sm text-slate-700">
            Automatically run Data Profiling & Quality Assessment immediately after upload
          </label>
        </div>

        <div className="flex items-center justify-between border-t border-slate-100 pt-4">
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
            Original dataset is never overwritten
          </div>
          <button
            type="submit"
            disabled={isViewer || uploading || !file}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            <FileSpreadsheet className="h-4 w-4" aria-hidden="true" />
            {uploading ? "Uploading & Analysing..." : "Upload Dataset"}
          </button>
        </div>
      </form>
    </div>
  );
}
