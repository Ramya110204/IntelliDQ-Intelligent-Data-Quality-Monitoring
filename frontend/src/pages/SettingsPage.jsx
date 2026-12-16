import React, { useEffect, useState } from "react";
import { RotateCcw, Save, Sliders } from "lucide-react";
import { authApi, extractApiError } from "../api/client";
import { AlertBanner } from "../components/UiStates";
import { useAuth } from "../context/AuthContext";

const DEFAULT_WEIGHTS = {
  completeness: 0.25,
  uniqueness: 0.20,
  validity: 0.20,
  consistency: 0.20,
  accuracy: 0.15,
};

export function SettingsPage() {
  const { user, setUser } = useAuth();
  const [weights, setWeights] = useState(user?.default_dq_weights || DEFAULT_WEIGHTS);
  const [contamination, setContamination] = useState(user?.anomaly_contamination || 0.05);
  const [psiThreshold, setPsiThreshold] = useState(user?.drift_psi_threshold || 0.25);
  const [adminUsers, setAdminUsers] = useState([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  useEffect(() => {
    if (user?.role === "admin") {
      authApi
        .listUsers()
        .then((res) => setAdminUsers(res.data.results || res.data || []))
        .catch(() => {});
    }
  }, [user]);

  const weightsSum = Object.values(weights).reduce((acc, v) => acc + (Number(v) || 0), 0);
  const sumValid = Math.abs(weightsSum - 1.0) <= 0.005;

  const handleSave = async (e) => {
    e.preventDefault();
    setError("");
    setSuccess("");
    if (!sumValid) {
      setError(`Scoring weights must sum to 1.00 (currently ${weightsSum.toFixed(2)}).`);
      return;
    }
    setSaving(true);
    try {
      const res = await authApi.updateProfile({
        default_dq_weights: weights,
        anomaly_contamination: Number(contamination),
        drift_psi_threshold: Number(psiThreshold),
      });
      setUser(res.data);
      setSuccess("Scoring weights and algorithm thresholds saved.");
    } catch (err) {
      setError(extractApiError(err, "Failed to save settings."));
    } finally {
      setSaving(false);
    }
  };

  const handleRoleChange = async (targetUserId, newRole) => {
    try {
      await authApi.updateUserRole(targetUserId, { role: newRole });
      setAdminUsers((prev) =>
        prev.map((u) => (u.id === targetUserId ? { ...u, role: newRole } : u))
      );
      setSuccess("Updated user role.");
    } catch (err) {
      setError(extractApiError(err, "Failed to update user role."));
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Platform Settings</h1>
        <p className="text-sm text-slate-600">
          Configure the weighted Data Quality Scoring formula, ML anomaly sensitivity, and drift alert thresholds.
        </p>
      </div>

      <AlertBanner type="error" message={error} onDismiss={() => setError("")} />
      <AlertBanner type="success" message={success} onDismiss={() => setSuccess("")} />

      <form onSubmit={handleSave} className="space-y-6 rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
              <Sliders className="h-4 w-4 text-indigo-600" aria-hidden="true" />
              Data Quality Scoring Weights
            </h2>
            <button
              type="button"
              onClick={() => setWeights(DEFAULT_WEIGHTS)}
              className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:underline"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              Reset to Default (0.25 / 0.20 / 0.20 / 0.20 / 0.15)
            </button>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Formula: <code className="font-mono">DQ = wC·C + wU·U + wV·V + wS·S + wA·A</code>. Weights must sum to 1.00.
          </p>

          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-5">
            {Object.entries(weights).map(([key, val]) => (
              <div key={key}>
                <label htmlFor={`w-${key}`} className="block text-xs font-semibold capitalize text-slate-700">
                  {key}
                </label>
                <input
                  id={`w-${key}`}
                  type="number"
                  step="0.05"
                  min="0"
                  max="1"
                  value={val}
                  onChange={(e) =>
                    setWeights((prev) => ({ ...prev, [key]: Number(e.target.value) }))
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-2 font-mono text-sm"
                />
              </div>
            ))}
          </div>

          <p className={`mt-2 text-xs font-semibold ${sumValid ? "text-emerald-700" : "text-rose-600"}`}>
            Current Weight Sum: {weightsSum.toFixed(2)} {sumValid ? "(Valid)" : "(Must equal 1.00)"}
          </p>
        </div>

        <div className="grid grid-cols-1 gap-4 border-t border-slate-100 pt-5 sm:grid-cols-2">
          <div>
            <label htmlFor="set-contam" className="block text-sm font-medium text-slate-700">
              Default ML Contamination Rate
            </label>
            <input
              id="set-contam"
              type="number"
              step="0.01"
              min="0.005"
              max="0.45"
              value={contamination}
              onChange={(e) => setContamination(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <p className="mt-1 text-xs text-slate-500">
              Expected outlier fraction for Isolation Forest and LOF (0.01–0.45).
            </p>
          </div>
          <div>
            <label htmlFor="set-psi" className="block text-sm font-medium text-slate-700">
              Default Drift PSI Threshold
            </label>
            <input
              id="set-psi"
              type="number"
              step="0.05"
              min="0.05"
              max="1.0"
              value={psiThreshold}
              onChange={(e) => setPsiThreshold(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <p className="mt-1 text-xs text-slate-500">
              PSI ≥ threshold triggers a Significant Drift alert (standard: 0.25).
            </p>
          </div>
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={saving || !sumValid}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            <Save className="h-4 w-4" aria-hidden="true" />
            {saving ? "Saving..." : "Save Settings"}
          </button>
        </div>
      </form>

      {/* Admin RBAC Management */}
      {user?.role === "admin" && adminUsers.length > 0 && (
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
          <h2 className="text-base font-semibold text-slate-900">
            Role-Based Access Control (Admin)
          </h2>
          <div className="table-wrapper mt-3 rounded-xl border border-slate-200">
            <table className="w-full border-collapse text-left text-xs">
              <thead className="bg-slate-100 font-semibold text-slate-700">
                <tr>
                  <th className="px-3 py-2">Username</th>
                  <th className="px-3 py-2">Email</th>
                  <th className="px-3 py-2">Role</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {adminUsers.map((u) => (
                  <tr key={u.id}>
                    <td className="px-3 py-2 font-semibold">{u.username}</td>
                    <td className="px-3 py-2">{u.email}</td>
                    <td className="px-3 py-2">
                      <select
                        aria-label={`Role for ${u.username}`}
                        value={u.role}
                        onChange={(e) => handleRoleChange(u.id, e.target.value)}
                        className="rounded border border-slate-300 px-2 py-1 text-xs"
                      >
                        <option value="admin">Admin</option>
                        <option value="analyst">Analyst</option>
                        <option value="viewer">Viewer</option>
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
