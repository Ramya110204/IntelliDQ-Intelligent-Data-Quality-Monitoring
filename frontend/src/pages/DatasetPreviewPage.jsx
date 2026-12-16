import React, { useCallback, useEffect, useState } from "react";
import { Download, Search } from "lucide-react";
import { datasetsApi, extractApiError } from "../api/client";
import { AlertBanner, EmptyState, LoadingSpinner } from "../components/UiStates";
import { useDatasetContext } from "../context/DatasetContext";

export function DatasetPreviewPage() {
  const { selectedDataset, selectedVersionId } = useDatasetContext();
  const [data, setData] = useState(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const fetchPreview = useCallback(async () => {
    if (!selectedVersionId) return;
    setLoading(true);
    setError("");
    try {
      const res = await datasetsApi.previewVersion(selectedVersionId, {
        page,
        page_size: pageSize,
        search: search.trim() || undefined,
      });
      setData(res.data);
    } catch (err) {
      setError(extractApiError(err, "Failed to load dataset preview."));
    } finally {
      setLoading(false);
    }
  }, [selectedVersionId, page, pageSize, search]);

  useEffect(() => {
    setPage(1);
  }, [selectedVersionId]);

  useEffect(() => {
    fetchPreview();
  }, [fetchPreview]);

  const handleDownload = async (fmt) => {
    if (!selectedVersionId) return;
    try {
      const res = await datasetsApi.downloadVersion(selectedVersionId, fmt);
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${selectedDataset?.name || "dataset"}_v${data?.version?.version_number || 1}.${fmt}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(extractApiError(err, "Download failed."));
    }
  };

  if (!selectedVersionId) {
    return (
      <EmptyState
        title="No dataset selected"
        description="Upload or select a dataset from the header bar to preview its rows and schema."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Dataset Preview</h1>
          <p className="text-sm text-slate-600">
            Inspect raw or cleaned records, column metadata, and export versions.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => handleDownload("csv")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            Export CSV
          </button>
          <button
            type="button"
            onClick={() => handleDownload("xlsx")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            Export Excel
          </button>
        </div>
      </div>

      <AlertBanner type="error" message={error} onDismiss={() => setError("")} />

      <search>
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="relative min-w-[240px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" aria-hidden="true" />
            <label htmlFor="preview-search" className="sr-only">
              Filter rows
            </label>
            <input
              id="preview-search"
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Filter rows by value..."
              className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm"
            />
          </div>

          <div className="flex items-center gap-2 text-sm">
            <label htmlFor="preview-page-size" className="text-slate-600">
              Rows per page:
            </label>
            <select
              id="preview-page-size"
              value={pageSize}
              onChange={(e) => {
                setPageSize(Number(e.target.value));
                setPage(1);
              }}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
            >
              {[25, 50, 100, 200].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </div>
        </div>
      </search>

      {loading ? (
        <LoadingSpinner label="Loading dataset rows..." />
      ) : data ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
            <span id="preview-table-caption">
              Showing <strong>{data.rows.length}</strong> of <strong>{data.total_rows}</strong> matching rows ·{" "}
              {data.columns.length} columns
            </span>
            <span>
              Page {data.page} of {data.total_pages}
            </span>
          </div>

          <div
            tabIndex={0}
            role="region"
            aria-labelledby="preview-table-caption"
            className="table-wrapper rounded-xl border border-slate-200"
          >
            <table className="w-full border-collapse text-left text-xs">
              <thead className="bg-slate-100 font-semibold text-slate-700">
                <tr>
                  <th className="border-b border-slate-200 bg-slate-100 px-3 py-2.5">#</th>
                  {data.columns.map((col) => (
                    <th key={col} className="border-b border-slate-200 bg-slate-100 px-3 py-2.5 whitespace-nowrap">
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {data.rows.map((row, idx) => (
                  <tr key={`${row.__row_index__}-${idx}`} className="hover:bg-slate-50">
                    <td className="px-3 py-2 font-mono text-slate-400">{row.__row_index__}</td>
                    {data.columns.map((col) => {
                      const val = row[col];
                      const isNull = val === null || val === undefined || val === "";
                      return (
                        <td key={col} className="max-w-[240px] truncate px-3 py-2 text-slate-700">
                          {isNull ? (
                            <span className="rounded bg-rose-50 px-1.5 py-0.5 font-mono text-[11px] text-rose-600">
                              NULL
                            </span>
                          ) : (
                            String(val)
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="mt-4 flex items-center justify-between">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={page >= data.total_pages}
              onClick={() => setPage((p) => p + 1)}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
