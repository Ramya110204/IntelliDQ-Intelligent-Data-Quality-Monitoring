import React, { useCallback, useEffect, useState } from "react";
import { Info, Plus, RefreshCw, ShieldCheck, Trash2 } from "lucide-react";
import { extractApiError, qualityApi } from "../api/client";
import {
  AlertBanner,
  EmptyState,
  LoadingSpinner,
  PlotlyChart,
  ScoreBadge,
  SeverityBadge,
} from "../components/UiStates";
import { useDatasetContext } from "../context/DatasetContext";

export function DataQualityPage() {
  const { selectedVersion, selectedVersionId } = useDatasetContext();
  const [assessment, setAssessment] = useState(null);
  const [customRules, setCustomRules] = useState([]);
  const [newRule, setNewRule] = useState({
    column: "",
    rule_type: "range",
    min_value: "",
    max_value: "",
    pattern: "",
    values: "",
  });
  const [issueFilter, setIssueFilter] = useState("all");
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");

  const columns = (selectedVersion?.columns_metadata || []).map((c) => c.name);

  const loadQuality = useCallback(async () => {
    if (!selectedVersionId) return;
    setLoading(true);
    setError("");
    try {
      const res = await qualityApi.get(selectedVersionId);
      setAssessment(res.data);
    } catch (err) {
      setError(extractApiError(err, "Failed to load quality assessment."));
    } finally {
      setLoading(false);
    }
  }, [selectedVersionId]);

  useEffect(() => {
    loadQuality();
  }, [loadQuality]);

  const handleRunAssessment = async () => {
    if (!selectedVersionId) return;
    setRunning(true);
    setError("");
    try {
      const res = await qualityApi.run(selectedVersionId, { custom_rules: customRules });
      setAssessment(res.data);
    } catch (err) {
      setError(extractApiError(err, "Quality assessment failed."));
    } finally {
      setRunning(false);
    }
  };

  const handleAddRule = (e) => {
    e.preventDefault();
    if (!newRule.column) return;
    const rule = { column: newRule.column, rule_type: newRule.rule_type };
    if (newRule.rule_type === "range") {
      if (newRule.min_value !== "") rule.min_value = Number(newRule.min_value);
      if (newRule.max_value !== "") rule.max_value = Number(newRule.max_value);
    } else if (newRule.rule_type === "regex") {
      rule.pattern = newRule.pattern;
    } else if (newRule.rule_type === "allowed_values") {
      rule.values = newRule.values.split(",").map((s) => s.trim()).filter(Boolean);
    }
    setCustomRules((prev) => [...prev, rule]);
    setNewRule({ column: "", rule_type: "range", min_value: "", max_value: "", pattern: "", values: "" });
  };

  if (!selectedVersionId) {
    return (
      <EmptyState
        title="No dataset selected"
        description="Select a dataset version to evaluate Completeness, Uniqueness, Validity, Consistency, and Accuracy Validation."
      />
    );
  }

  const filteredIssues = (assessment?.issues || []).filter(
    (iss) => issueFilter === "all" || iss.issue_type === issueFilter
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Data Quality Assessment</h1>
          <p className="text-sm text-slate-600">
            Weighted scoring engine, Great Expectations assertions, and granular issue diagnostics.
          </p>
        </div>
        <button
          type="button"
          onClick={handleRunAssessment}
          disabled={running}
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          <RefreshCw className={`h-4 w-4 ${running ? "animate-spin" : ""}`} aria-hidden="true" />
          {running ? "Evaluating..." : "Run Quality Assessment"}
        </button>
      </div>

      <AlertBanner type="error" message={error} onDismiss={() => setError("")} />

      {loading ? (
        <LoadingSpinner label="Evaluating data quality rules..." />
      ) : assessment ? (
        <>
          {/* Scores Grid */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-6">
            <div className="rounded-2xl border border-indigo-200 bg-indigo-50/70 p-4 lg:col-span-1">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase text-indigo-700">Overall DQ</span>
                <ShieldCheck className="h-4 w-4 text-indigo-600" aria-hidden="true" />
              </div>
              <p className="mt-2 text-3xl font-extrabold text-indigo-950">
                {assessment.overall_dq_score}
              </p>
              <p className="mt-1 text-xs text-indigo-700">out of 100</p>
            </div>

            <DimCard label="Completeness (C)" score={assessment.completeness_score} weight={assessment.weights_used?.completeness} />
            <DimCard label="Uniqueness (U)" score={assessment.uniqueness_score} weight={assessment.weights_used?.uniqueness} />
            <DimCard label="Validity (V)" score={assessment.validity_score} weight={assessment.weights_used?.validity} />
            <DimCard label="Consistency (S)" score={assessment.consistency_score} weight={assessment.weights_used?.consistency} />
            <DimCard label="Accuracy Val. (A)" score={assessment.accuracy_validation_score} weight={assessment.weights_used?.accuracy} />
          </div>

          {/* Methodology & Limitations Callout */}
          <div className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-950">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-hidden="true" />
            <div>
              <strong className="font-semibold">Scoring Formula & Limitations:</strong>{" "}
              {assessment.scoring_methodology_notes}
            </div>
          </div>

          {/* Chart & Custom Validation Rule Builder */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h2 className="text-base font-semibold text-slate-900">Dimension Breakdown</h2>
              <PlotlyChart
                data={[
                  {
                    type: "bar",
                    x: ["Completeness", "Uniqueness", "Validity", "Consistency", "Accuracy Val."],
                    y: [
                      assessment.completeness_score,
                      assessment.uniqueness_score,
                      assessment.validity_score,
                      assessment.consistency_score,
                      assessment.accuracy_validation_score,
                    ],
                    marker: { color: ["#4f46e5", "#0ea5e9", "#10b981", "#f59e0b", "#8b5cf6"] },
                  },
                ]}
                layout={{ yaxis: { range: [0, 105], title: "Score (0-100)" }, margin: { t: 20, r: 16, b: 48, l: 48 } }}
                height={270}
              />
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h2 className="text-base font-semibold text-slate-900">Custom Great Expectations Rules</h2>
              <p className="text-xs text-slate-500">
                Add domain constraints and re-run assessment to validate against Great Expectations.
              </p>

              <form onSubmit={handleAddRule} className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                <select
                  aria-label="Rule column"
                  value={newRule.column}
                  onChange={(e) => setNewRule((r) => ({ ...r, column: e.target.value }))}
                  className="rounded-lg border border-slate-300 px-2.5 py-2 text-xs"
                >
                  <option value="">Select column...</option>
                  {columns.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>

                <select
                  aria-label="Rule type"
                  value={newRule.rule_type}
                  onChange={(e) => setNewRule((r) => ({ ...r, rule_type: e.target.value }))}
                  className="rounded-lg border border-slate-300 px-2.5 py-2 text-xs"
                >
                  <option value="range">Numeric Range</option>
                  <option value="not_null">Not Null</option>
                  <option value="allowed_values">Allowed Values</option>
                  <option value="regex">Regex Pattern</option>
                </select>

                <button
                  type="submit"
                  className="inline-flex items-center justify-center gap-1 rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white hover:bg-slate-800"
                >
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                  Add Rule
                </button>

                {newRule.rule_type === "range" && (
                  <>
                    <input
                      type="number"
                      placeholder="Min value"
                      value={newRule.min_value}
                      onChange={(e) => setNewRule((r) => ({ ...r, min_value: e.target.value }))}
                      className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="number"
                      placeholder="Max value"
                      value={newRule.max_value}
                      onChange={(e) => setNewRule((r) => ({ ...r, max_value: e.target.value }))}
                      className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                    />
                  </>
                )}
                {newRule.rule_type === "regex" && (
                  <input
                    type="text"
                    placeholder="Regex e.g. ^[A-Z]{2}\d+$"
                    value={newRule.pattern}
                    onChange={(e) => setNewRule((r) => ({ ...r, pattern: e.target.value }))}
                    className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs sm:col-span-2"
                  />
                )}
                {newRule.rule_type === "allowed_values" && (
                  <input
                    type="text"
                    placeholder="Comma-separated values"
                    value={newRule.values}
                    onChange={(e) => setNewRule((r) => ({ ...r, values: e.target.value }))}
                    className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs sm:col-span-2"
                  />
                )}
              </form>

              <ul className="mt-3 space-y-1.5 text-xs">
                {customRules.map((r, i) => (
                  <li key={i} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-1.5">
                    <span className="font-mono text-slate-700">
                      {r.column} · {r.rule_type}{" "}
                      {r.min_value !== undefined || r.max_value !== undefined
                        ? `[${r.min_value ?? "-∞"}, ${r.max_value ?? "+∞"}]`
                        : ""}
                      {r.pattern ? `/${r.pattern}/` : ""}
                      {r.values ? `in (${r.values.join(", ")})` : ""}
                    </span>
                    <button
                      type="button"
                      onClick={() => setCustomRules((prev) => prev.filter((_, idx) => idx !== i))}
                      aria-label="Remove rule"
                      className="text-rose-600 hover:text-rose-800"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </li>
                ))}
              </ul>

              <div className="mt-4 border-t border-slate-100 pt-3 text-xs text-slate-600">
                Great Expectations Engine:{" "}
                <strong>
                  {assessment.ge_validation_summary?.passed_expectations ?? 0} /{" "}
                  {assessment.ge_validation_summary?.total_expectations ?? 0}
                </strong>{" "}
                assertions passed ({assessment.ge_validation_summary?.pass_rate_pct ?? 100}%).
              </div>
            </section>
          </div>

          {/* Quality Issues Table */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 id="qa-issues-title" className="text-base font-semibold text-slate-900">
                Detected Quality Issues ({filteredIssues.length})
              </h2>
              <select
                aria-label="Filter issues by type"
                value={issueFilter}
                onChange={(e) => setIssueFilter(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
              >
                <option value="all">All Issue Types</option>
                <option value="missing_value">Missing Values</option>
                <option value="duplicate_record">Duplicate Records</option>
                <option value="invalid_value">Invalid Values</option>
                <option value="inconsistent_format">Inconsistent Formats</option>
                <option value="out_of_range">Out-of-Range Values</option>
                <option value="validation_error">Validation Errors</option>
              </select>
            </div>

            <div
              tabIndex={0}
              role="region"
              aria-labelledby="qa-issues-title"
              className="table-wrapper mt-4 rounded-xl border border-slate-200"
            >
              <table className="w-full border-collapse text-left text-xs">
                <thead className="bg-slate-100 font-semibold text-slate-700">
                  <tr>
                    <th className="px-3 py-2.5">Column</th>
                    <th className="px-3 py-2.5">Issue Type</th>
                    <th className="px-3 py-2.5">Severity</th>
                    <th className="px-3 py-2.5">Affected</th>
                    <th className="px-3 py-2.5">Description</th>
                    <th className="px-3 py-2.5">Recommended Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {filteredIssues.map((iss) => (
                    <tr key={iss.id} className="hover:bg-slate-50">
                      <td className="px-3 py-2.5 font-semibold text-slate-900">{iss.column_name}</td>
                      <td className="px-3 py-2.5 capitalize">{iss.issue_type.replace(/_/g, " ")}</td>
                      <td className="px-3 py-2.5">
                        <SeverityBadge severity={iss.severity} />
                      </td>
                      <td className="px-3 py-2.5 whitespace-nowrap">
                        {iss.affected_rows_count} ({iss.affected_percentage}%)
                      </td>
                      <td className="px-3 py-2.5 text-slate-700">{iss.description}</td>
                      <td className="px-3 py-2.5 text-slate-600">{iss.recommended_action}</td>
                    </tr>
                  ))}
                  {filteredIssues.length === 0 && (
                    <tr>
                      <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                        No issues detected for the selected filter.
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

function DimCard({ label, score, weight }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
      <div className="flex items-center justify-between gap-1">
        <span className="text-xs font-semibold text-slate-500">{label}</span>
        {weight !== undefined && (
          <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-600">
            w={weight}
          </span>
        )}
      </div>
      <div className="mt-2">
        <ScoreBadge score={score} />
      </div>
    </div>
  );
}
