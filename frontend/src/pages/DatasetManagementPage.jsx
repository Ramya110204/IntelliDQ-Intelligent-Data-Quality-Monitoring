import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Archive,
  Download,
  Eye,
  FilePlus2,
  FileUp,
  History,
  Search,
  Trash2,
} from "lucide-react";
import { datasetsApi, extractApiError } from "../api/client";
import { ConfirmDialog } from "../components/ConfirmDialog";
import {
  AlertBanner,
  EmptyState,
  LoadingSpinner,
  ScoreBadge,
} from "../components/UiStates";
import { useAuth } from "../context/AuthContext";
import { useDatasetContext } from "../context/DatasetContext";

export function DatasetManagementPage() {
  const { user } = useAuth();
  const { selectDataset, refreshDatasets } = useDatasetContext();
  const navigate = useNavigate();

  const [datasets, setDatasets] = useState([]);
  const [search, setSearch] = useState("");
  const [formatFilter, setFormatFilter] = useState("");
  const [showArchived, setShowArchived] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const [expandedDatasetId, setExpandedDatasetId] = useState(null);
  const [versionsMap, setVersionsMap] = useState({});
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [uploadingVerFor, setUploadingVerFor] = useState(null);

  const isViewer = user?.role === "viewer";

  const fetchDatasets = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await datasetsApi.list({
        search: search.trim() || undefined,
        format: formatFilter || undefined,
        archived: showArchived ? "true" : "false",
      });
      setDatasets(res.data.results || res.data || []);
    } catch (err) {
      setError(extractApiError(err, "Failed to load datasets."));
    } finally {
      setLoading(false);
    }
  }, [search, formatFilter, showArchived]);

  useEffect(() => {
    fetchDatasets();
  }, [fetchDatasets]);

  const toggleVersions = async (datasetId) => {
    if (expandedDatasetId === datasetId) {
      setExpandedDatasetId(null);
      return;
    }
    setExpandedDatasetId(datasetId);
    try {
      const res = await datasetsApi.listVersions(datasetId);
      setVersionsMap((prev) => ({ ...prev, [datasetId]: res.data.results || res.data || [] }));
    } catch (err) {
      setError(extractApiError(err, "Failed to load version history."));
    }
  };

  const handleDownloadVersion = async (version, fmt) => {
    try {
      const res = await datasetsApi.downloadVersion(version.id, fmt);
      const url = URL.createObjectURL(res.data);
      const link = document.createElement("a");
      link.href = url;
      link.download = `dataset_v${version.version_number}.${fmt}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(extractApiError(err, "Download failed."));
    }
  };

  const handleUploadNewBatch = async (datasetId, file) => {
    if (!file) return;
    setUploadingVerFor(datasetId);
    setError("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("notes", `Uploaded new batch (${file.name})`);
      const res = await datasetsApi.uploadNewVersion(datasetId, fd);
      setSuccess(`Uploaded new version v${res.data.version_number} successfully.`);
      const verRes = await datasetsApi.listVersions(datasetId);
      setVersionsMap((prev) => ({ ...prev, [datasetId]: verRes.data.results || verRes.data || [] }));
      setExpandedDatasetId(datasetId);
      await fetchDatasets();
      await refreshDatasets(datasetId, res.data.id);
    } catch (err) {
      setError(extractApiError(err, "Failed to upload new version."));
    } finally {
      setUploadingVerFor(null);
    }
  };

  const handleToggleArchive = async (ds) => {
    try {
      await datasetsApi.update(ds.id, { is_archived: !ds.is_archived });
      setSuccess(ds.is_archived ? `Restored '${ds.name}'.` : `Archived '${ds.name}'.`);
      await fetchDatasets();
      await refreshDatasets();
    } catch (err) {
      setError(extractApiError(err, "Failed to update dataset status."));
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    const target = deleteTarget;
    setDeleteTarget(null);
    try {
      await datasetsApi.remove(target.id);
      setSuccess(`Deleted dataset '${target.name}' and all its versions.`);
      await fetchDatasets();
      await refreshDatasets();
    } catch (err) {
      setError(extractApiError(err, "Failed to delete dataset."));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Dataset Management</h1>
          <p className="text-sm text-slate-600">
            Manage uploaded datasets, version lineage, new batch uploads, and file exports.
          </p>
        </div>
        <Link
          to="/upload"
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
        >
          <FileUp className="h-4 w-4" aria-hidden="true" />
          Upload New Dataset
        </Link>
      </div>

      <AlertBanner type="error" message={error} onDismiss={() => setError("")} />
      <AlertBanner type="success" message={success} onDismiss={() => setSuccess("")} />

      {/* Search and Filters */}
      <search>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            fetchDatasets();
          }}
          className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
        >
          <div className="relative min-w-[220px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" aria-hidden="true" />
            <label htmlFor="ds-search" className="sr-only">
              Search datasets
            </label>
            <input
              id="ds-search"
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search datasets by name..."
              className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm"
            />
          </div>

          <label htmlFor="ds-format-filter" className="sr-only">
            Filter by format
          </label>
          <select
            id="ds-format-filter"
            value={formatFilter}
            onChange={(e) => setFormatFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value="">All Formats</option>
            <option value="csv">CSV</option>
            <option value="xlsx">Excel (XLSX)</option>
          </select>

          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={showArchived}
              onChange={(e) => setShowArchived(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300"
            />
            Show Archived
          </label>
        </form>
      </search>

      {loading ? (
        <LoadingSpinner label="Loading datasets..." />
      ) : datasets.length === 0 ? (
        <EmptyState
          title="No matching datasets"
          description="Upload a CSV or Excel dataset or adjust your search/archive filters."
        />
      ) : (
        <div className="space-y-4">
          {datasets.map((ds) => {
            const latest = ds.latest_version;
            const isExpanded = expandedDatasetId === ds.id;
            const verList = versionsMap[ds.id] || [];

            return (
              <article
                key={ds.id}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs"
              >
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <h2 className="text-lg font-semibold text-slate-900">{ds.name}</h2>
                      <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-xs font-semibold uppercase text-slate-700">
                        {ds.file_format}
                      </span>
                      <ScoreBadge score={latest?.latest_dq_score} />
                    </div>
                    <p className="text-xs text-slate-500">
                      Original file: <span className="font-mono">{ds.original_filename}</span> ·{" "}
                      {latest ? `${latest.row_count.toLocaleString()} rows × ${latest.column_count} cols` : ""} ·{" "}
                      {ds.versions_count} version(s) · Updated {new Date(ds.updated_at).toLocaleString()}
                    </p>
                    {ds.description && <p className="text-sm text-slate-600">{ds.description}</p>}
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        selectDataset(ds.id, latest?.id);
                        navigate("/preview");
                      }}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                      Preview
                    </button>

                    <button
                      type="button"
                      onClick={() => toggleVersions(ds.id)}
                      aria-expanded={isExpanded}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <History className="h-3.5 w-3.5" aria-hidden="true" />
                      Versions ({ds.versions_count})
                    </button>

                    {!isViewer && (
                      <>
                        <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100">
                          <FilePlus2 className="h-3.5 w-3.5" aria-hidden="true" />
                          {uploadingVerFor === ds.id ? "Uploading..." : "New Version"}
                          <input
                            type="file"
                            accept=".csv,.xlsx"
                            className="sr-only"
                            onChange={(e) => handleUploadNewBatch(ds.id, e.target.files?.[0])}
                          />
                        </label>

                        <button
                          type="button"
                          onClick={() => handleToggleArchive(ds)}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                        >
                          <Archive className="h-3.5 w-3.5" aria-hidden="true" />
                          {ds.is_archived ? "Restore" : "Archive"}
                        </button>

                        <button
                          type="button"
                          onClick={() => setDeleteTarget(ds)}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-100"
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                          Delete
                        </button>
                      </>
                    )}
                  </div>
                </div>

                {isExpanded && (
                  <div className="mt-4 border-t border-slate-200 pt-4">
                    <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Version Lineage & Downloads
                    </h3>
                    <div className="table-wrapper rounded-xl border border-slate-200">
                      <table className="w-full border-collapse text-left text-xs">
                        <thead className="bg-slate-100 font-semibold text-slate-600">
                          <tr>
                            <th className="px-3 py-2">Version</th>
                            <th className="px-3 py-2">Origin</th>
                            <th className="px-3 py-2">Shape</th>
                            <th className="px-3 py-2">DQ Score</th>
                            <th className="px-3 py-2">Notes</th>
                            <th className="px-3 py-2">Actions</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-200">
                          {verList.map((ver) => (
                            <tr key={ver.id} className="hover:bg-slate-50">
                              <td className="px-3 py-2 font-semibold text-slate-900">
                                v{ver.version_number}
                              </td>
                              <td className="px-3 py-2">
                                <span
                                  className={`rounded-full px-2 py-0.5 font-medium ${
                                    ver.is_original
                                      ? "bg-slate-100 text-slate-700"
                                      : "bg-emerald-100 text-emerald-800"
                                  }`}
                                >
                                  {ver.is_original ? "Original Upload" : "Cleaned Version"}
                                </span>
                              </td>
                              <td className="px-3 py-2 text-slate-600">
                                {ver.row_count} × {ver.column_count}
                              </td>
                              <td className="px-3 py-2">
                                <ScoreBadge score={ver.latest_dq_score} />
                              </td>
                              <td className="px-3 py-2 text-slate-600">{ver.notes || "-"}</td>
                              <td className="px-3 py-2">
                                <div className="flex flex-wrap gap-1.5">
                                  <button
                                    type="button"
                                    onClick={() => {
                                      selectDataset(ds.id, ver.id);
                                      navigate("/quality");
                                    }}
                                    className="rounded border border-indigo-200 bg-indigo-50 px-2 py-1 font-medium text-indigo-700 hover:bg-indigo-100"
                                  >
                                    Inspect
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => handleDownloadVersion(ver, "csv")}
                                    className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 text-slate-700 hover:bg-slate-100"
                                  >
                                    <Download className="h-3 w-3" aria-hidden="true" />
                                    CSV
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => handleDownloadVersion(ver, "xlsx")}
                                    className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 text-slate-700 hover:bg-slate-100"
                                  >
                                    <Download className="h-3 w-3" aria-hidden="true" />
                                    XLSX
                                  </button>
                                </div>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Dataset Permanently?"
        message={`Are you sure you want to delete '${deleteTarget?.name}' and all ${deleteTarget?.versions_count || 0} version(s)? This cannot be undone.`}
        confirmLabel="Delete Dataset"
        onConfirm={handleConfirmDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
