import React, { useState } from "react";
import { KeyRound, Save, UserCheck } from "lucide-react";
import { authApi, extractApiError } from "../api/client";
import { AlertBanner } from "../components/UiStates";
import { useAuth } from "../context/AuthContext";

export function UserProfilePage() {
  const { user, setUser } = useAuth();
  const [profileForm, setProfileForm] = useState({
    first_name: user?.first_name || "",
    last_name: user?.last_name || "",
    email: user?.email || "",
    organization: user?.organization || "",
    job_title: user?.job_title || "",
  });
  const [pwForm, setPwForm] = useState({
    current_password: "",
    new_password: "",
    new_password_confirm: "",
  });
  const [savingProfile, setSavingProfile] = useState(false);
  const [savingPw, setSavingPw] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const handleProfileSave = async (e) => {
    e.preventDefault();
    setError("");
    setSuccess("");
    setSavingProfile(true);
    try {
      const res = await authApi.updateProfile(profileForm);
      setUser(res.data);
      setSuccess("Profile updated successfully.");
    } catch (err) {
      setError(extractApiError(err, "Failed to update profile."));
    } finally {
      setSavingProfile(false);
    }
  };

  const handlePasswordChange = async (e) => {
    e.preventDefault();
    setError("");
    setSuccess("");
    if (pwForm.new_password !== pwForm.new_password_confirm) {
      setError("New passwords do not match.");
      return;
    }
    setSavingPw(true);
    try {
      await authApi.changePassword(pwForm);
      setPwForm({ current_password: "", new_password: "", new_password_confirm: "" });
      setSuccess("Password changed successfully.");
    } catch (err) {
      setError(extractApiError(err, "Failed to change password."));
    } finally {
      setSavingPw(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">User Profile</h1>
        <p className="text-sm text-slate-600">
          Manage your account details, organizational metadata, and security credentials.
        </p>
      </div>

      <AlertBanner type="error" message={error} onDismiss={() => setError("")} />
      <AlertBanner type="success" message={success} onDismiss={() => setSuccess("")} />

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div className="mb-4 flex items-center justify-between border-b border-slate-100 pb-4">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-full bg-indigo-100 text-indigo-700">
              <UserCheck className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-slate-900">{user?.username}</h2>
              <p className="text-xs text-slate-500 capitalize">Role: {user?.role}</p>
            </div>
          </div>
          <span className="text-xs text-slate-400">
            Joined {user?.created_at ? new Date(user.created_at).toLocaleDateString() : ""}
          </span>
        </div>

        <form onSubmit={handleProfileSave} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="prof-first" className="block text-sm font-medium text-slate-700">
                First Name
              </label>
              <input
                id="prof-first"
                type="text"
                value={profileForm.first_name}
                onChange={(e) => setProfileForm((p) => ({ ...p, first_name: e.target.value }))}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="prof-last" className="block text-sm font-medium text-slate-700">
                Last Name
              </label>
              <input
                id="prof-last"
                type="text"
                value={profileForm.last_name}
                onChange={(e) => setProfileForm((p) => ({ ...p, last_name: e.target.value }))}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div>
            <label htmlFor="prof-email" className="block text-sm font-medium text-slate-700">
              Email Address
            </label>
            <input
              id="prof-email"
              type="email"
              required
              value={profileForm.email}
              onChange={(e) => setProfileForm((p) => ({ ...p, email: e.target.value }))}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="prof-org" className="block text-sm font-medium text-slate-700">
                Organization
              </label>
              <input
                id="prof-org"
                type="text"
                value={profileForm.organization}
                onChange={(e) => setProfileForm((p) => ({ ...p, organization: e.target.value }))}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="prof-title" className="block text-sm font-medium text-slate-700">
                Job Title
              </label>
              <input
                id="prof-title"
                type="text"
                value={profileForm.job_title}
                onChange={(e) => setProfileForm((p) => ({ ...p, job_title: e.target.value }))}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={savingProfile}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              <Save className="h-4 w-4" aria-hidden="true" />
              {savingProfile ? "Saving..." : "Save Profile"}
            </button>
          </div>
        </form>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
          <KeyRound className="h-4 w-4 text-indigo-600" aria-hidden="true" />
          Change Password
        </h2>
        <form onSubmit={handlePasswordChange} className="mt-4 space-y-4">
          <div>
            <label htmlFor="pw-curr" className="block text-sm font-medium text-slate-700">
              Current Password
            </label>
            <input
              id="pw-curr"
              type="password"
              autoComplete="current-password"
              required
              value={pwForm.current_password}
              onChange={(e) => setPwForm((p) => ({ ...p, current_password: e.target.value }))}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="pw-new" className="block text-sm font-medium text-slate-700">
                New Password
              </label>
              <input
                id="pw-new"
                type="password"
                autoComplete="new-password"
                minLength={8}
                required
                value={pwForm.new_password}
                onChange={(e) => setPwForm((p) => ({ ...p, new_password: e.target.value }))}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="pw-conf" className="block text-sm font-medium text-slate-700">
                Confirm New Password
              </label>
              <input
                id="pw-conf"
                type="password"
                autoComplete="new-password"
                minLength={8}
                required
                value={pwForm.new_password_confirm}
                onChange={(e) => setPwForm((p) => ({ ...p, new_password_confirm: e.target.value }))}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div className="flex justify-end">
            <button
              type="submit"
              disabled={savingPw}
              className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
            >
              {savingPw ? "Updating..." : "Update Password"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
