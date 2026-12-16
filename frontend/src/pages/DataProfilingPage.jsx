import React, { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { extractApiError, profilingApi } from "../api/client";
import { AlertBanner, EmptyState, LoadingSpinner, PlotlyChart } from "../components/UiStates";
import { useDatasetContext } from "../context/DatasetContext";

export function DataProfilingPage() {
  const { selectedVersionId } = useDatasetContext();
  const [profile, setProfile] = useState(null);
  const [selectedNumCol, setSelectedNumCol] = useState("");
  const [selectedCatCol, setSelectedCatCol] = useState("");
  const [corrMethod, setCorrMethod] = useState("pearson");
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");

  const loadProfile = useCallback(async () => {
    if (!selectedVersionId) return;
    setLoading(true);
    setError("");
    try {
      const res = await profilingApi.get(selectedVersionId);
      setProfile(res.data);
      const numKeys = Object.keys(res.data.numerical_distributions || {});
      const catKeys = Object.keys(res.data.categorical_distributions || {});
      setSelectedNumCol(numKeys[0] || "");
      setSelectedCatCol(catKeys[0] || "");
    } catch (err) {
      setError(extractApiError(err, "Failed to load data profile."));
    } finally {
      setLoading(false);
    }
  }, [selectedVersionId]);

  useEffect(() => {
    loadProfile();
  }, [loadProfile]);

  const handleRecompute = async () => {
    if (!selectedVersionId) return;
    setRunning(true);
    setError("");
    try {
      const res = await profilingApi.run(selectedVersionId, true);
      setProfile(res.data);
    } catch (err) {
      setError(extractApiError(err, "Profiling failed."));
    } finally {
      setRunning(false);
    }
  };

  if (!selectedVersionId) {
    return (
      <EmptyState
        title="No dataset selected"
        description="Select a dataset version to inspect automated column profiling, distributions, and correlations."
      />
    );
  }

  const numKeys = Object.keys(profile?.numerical_distributions || {});
  const catKeys = Object.keys(profile?.categorical_distributions || {});
  const corr = profile?.correlation_matrix;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Automated Data Profiling</h1>
          <p className="text-sm text-slate-600">
            Schema inference, summary statistics, missingness, distributions, and correlation matrices.
          </p>
        </div>
        <button
          type="button"
          onClick={handleRecompute}
          disabled={running}
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          <RefreshCw className={`h-4 w-4 ${running ? "animate-spin" : ""}`} aria-hidden="true" />
          {running ? "Profiling..." : "Re-run Profiling"}
        </button>
      </div>

      <AlertBanner type="error" message={error} onDismiss={() => setError("")} />

      {loading ? (
        <LoadingSpinner label="Profiling dataset columns and distributions..." />
      ) : profile ? (
        <>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
            <StatMini label="Rows" value={profile.row_count.toLocaleString()} />
            <StatMini label="Columns" value={profile.column_count} />
            <StatMini label="Duplicate Rows" value={profile.duplicate_row_count} />
            <StatMini label="Missing Cells" value={profile.missing_cells_count} />
            <StatMini label="Missing %" value={`${profile.missing_cells_pct}%`} />
            <StatMini label="Profile Time" value={`${profile.execution_time_ms} ms`} />
          </div>

          {/* Column Statistics Table */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <h2 id="col-prof-title" className="text-base font-semibold text-slate-900">
              Column-Level Statistical Profile
            </h2>
            <div
              tabIndex={0}
              role="region"
              aria-labelledby="col-prof-title"
              className="table-wrapper mt-4 rounded-xl border border-slate-200"
            >
              <table className="w-full border-collapse text-left text-xs">
                <thead className="bg-slate-100 font-semibold text-slate-700">
                  <tr>
                    <th className="px-3 py-2.5">Column</th>
                    <th className="px-3 py-2.5">Inferred Type</th>
                    <th className="px-3 py-2.5">Missing</th>
                    <th className="px-3 py-2.5">Unique</th>
                    <th className="px-3 py-2.5">Mean</th>
                    <th className="px-3 py-2.5">Median</th>
                    <th className="px-3 py-2.5">Mode</th>
                    <th className="px-3 py-2.5">Std Dev</th>
                    <th className="px-3 py-2.5">Min</th>
                    <th className="px-3 py-2.5">Max</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {profile.column_profiles.map((col) => (
                    <tr key={col.name} className="hover:bg-slate-50">
                      <td className="px-3 py-2.5 font-semibold text-slate-900">{col.name}</td>
                      <td className="px-3 py-2.5">
                        <span className="rounded-full bg-indigo-50 px-2 py-0.5 font-mono text-[11px] font-medium text-indigo-700">
                          {col.inferred_type}
                        </span>
                      </td>
                      <td className="px-3 py-2.5">
                        {col.missing_count} ({col.missing_pct}%)
                      </td>
                      <td className="px-3 py-2.5">
                        {col.unique_count} ({col.unique_pct}%)
                      </td>
                      <td className="px-3 py-2.5 font-mono">{col.mean ?? "-"}</td>
                      <td className="px-3 py-2.5 font-mono">{col.median ?? "-"}</td>
                      <td className="max-w-[120px] truncate px-3 py-2.5 font-mono">{col.mode ?? "-"}</td>
                      <td className="px-3 py-2.5 font-mono">{col.std ?? "-"}</td>
                      <td className="px-3 py-2.5 font-mono">{col.min ?? "-"}</td>
                      <td className="px-3 py-2.5 font-mono">{col.max ?? "-"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Distributions */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-slate-900">Numerical Distribution</h2>
                {numKeys.length > 0 && (
                  <select
                    aria-label="Select numerical column"
                    value={selectedNumCol}
                    onChange={(e) => setSelectedNumCol(e.target.value)}
                    className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs"
                  >
                    {numKeys.map((k) => (
                      <option key={k} value={k}>
                        {k}
                      </option>
                    ))}
                  </select>
                )}
              </div>
              {selectedNumCol && profile.numerical_distributions[selectedNumCol] ? (
                <PlotlyChart
                  data={[
                    {
                      type: "bar",
                      x: profile.numerical_distributions[selectedNumCol].bin_labels,
                      y: profile.numerical_distributions[selectedNumCol].counts,
                      marker: { color: "#4f46e5" },
                    },
                  ]}
                  layout={{
                    yaxis: { title: "Frequency" },
                    margin: { t: 20, r: 16, b: 70, l: 48 },
                  }}
                  height={290}
                />
              ) : (
                <p className="py-12 text-center text-sm text-slate-500">No numerical columns available.</p>
              )}
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-slate-900">Categorical Distribution</h2>
                {catKeys.length > 0 && (
                  <select
                    aria-label="Select categorical column"
                    value={selectedCatCol}
                    onChange={(e) => setSelectedCatCol(e.target.value)}
                    className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs"
                  >
                    {catKeys.map((k) => (
                      <option key={k} value={k}>
                        {k}
                      </option>
                    ))}
                  </select>
                )}
              </div>
              {selectedCatCol && profile.categorical_distributions[selectedCatCol] ? (
                <PlotlyChart
                  data={[
                    {
                      type: "bar",
                      x: profile.categorical_distributions[selectedCatCol].labels,
                      y: profile.categorical_distributions[selectedCatCol].counts,
                      marker: { color: "#0ea5e9" },
                    },
                  ]}
                  layout={{
                    yaxis: { title: "Count" },
                    margin: { t: 20, r: 16, b: 64, l: 48 },
                  }}
                  height={290}
                />
              ) : (
                <p className="py-12 text-center text-sm text-slate-500">No categorical columns available.</p>
              )}
            </section>
          </div>

          {/* Correlation Matrix */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-slate-900">Correlation Analysis</h2>
                <p className="text-xs text-slate-500">Pairwise correlation across numerical features</p>
              </div>
              <select
                aria-label="Select correlation method"
                value={corrMethod}
                onChange={(e) => setCorrMethod(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium"
              >
                <option value="pearson">Pearson Correlation</option>
                <option value="spearman">Spearman Rank Correlation</option>
              </select>
            </div>
            {corr?.columns?.length >= 2 ? (
              <PlotlyChart
                data={[
                  {
                    type: "heatmap",
                    z: corr[corrMethod],
                    x: corr.columns,
                    y: corr.columns,
                    zmin: -1,
                    zmax: 1,
                    colorscale: "RdBu",
                    reversescale: true,
                  },
                ]}
                layout={{ margin: { t: 24, r: 24, b: 70, l: 90 } }}
                height={360}
              />
            ) : (
              <p className="py-10 text-center text-sm text-slate-500">
                At least 2 non-constant numerical columns are needed for correlation analysis.
              </p>
            )}
          </section>
        </>
      ) : null}
    </div>
  );
}

function StatMini({ label, value }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
      <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">{label}</p>
      <p className="mt-1.5 text-xl font-bold text-slate-900">{value}</p>
    </div>
  );
}
