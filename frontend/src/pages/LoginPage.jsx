import React, { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Eye, EyeOff, KeyRound, Lock, Mail, X } from "lucide-react";
import { extractApiError } from "../api/client";
import { AlertBanner } from "../components/UiStates";
import { useAuth } from "../context/AuthContext";

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const forgotDialogRef = useRef(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await login({ username: username.trim(), password });
      navigate("/");
    } catch (err) {
      setError(extractApiError(err, "Invalid email/username or password."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="relative flex min-h-screen flex-col items-center justify-center overflow-hidden bg-[#05050d] px-4 py-10">
      {/* Photorealistic 3D Iridescent Crystal Studio Render */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-cover bg-center bg-no-repeat"
        style={{ backgroundImage: "url('/crystal-bg.jpg')" }}
      />

      {/* Subtle violet ambient vignette to blend edges smoothly on any aspect ratio */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            "radial-gradient(circle at 62% 52%, rgba(88, 28, 135, 0.22) 0%, transparent 52%), radial-gradient(circle at center, transparent 58%, rgba(4, 4, 12, 0.72) 100%)",
        }}
      />

      {/* Top Circular Brand Mark */}
      <div className="relative z-20 mb-6 flex flex-col items-center">
        <div
          className="flex h-12 w-12 items-center justify-center rounded-full border border-white/15 bg-white/[0.08] text-white shadow-[0_0_24px_rgba(56,152,255,0.22)] backdrop-blur-md"
          title="IntelliDQ"
        >
          <svg aria-hidden="true" viewBox="0 0 24 24" className="h-6 w-6">
            <path
              d="M5 6h9v3h-3v9H8V9H5V6zm11 0h3v3h-3V6zm0 5h3v7h-3v-7z"
              fill="currentColor"
            />
            <circle cx="17.5" cy="7.5" r="1.5" fill="#38bdf8" />
          </svg>
        </div>
      </div>

      {/* Frosted Glassmorphism Login Card */}
      <main className="relative z-10 w-full max-w-[480px] rounded-[28px] border border-white/15 bg-[#0a0d1f]/55 px-8 py-11 shadow-[0_32px_90px_rgba(0,0,0,0.85)] backdrop-blur-2xl sm:px-12 sm:py-14">
        {/* Subtle top rim highlight */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-8 top-0 h-px bg-gradient-to-r from-transparent via-white/35 to-transparent"
        />

        <div className="text-center">
          <h1 className="text-[28px] font-semibold tracking-tight text-white">Hello Again</h1>
          <p className="mt-1.5 text-sm text-slate-300/80">Welcome back, you&apos;ve been missed</p>
        </div>

        {error && (
          <div className="mt-6">
            <AlertBanner type="error" message={error} onDismiss={() => setError("")} />
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-8 space-y-5">
          <div>
            <label htmlFor="login-username" className="mb-2 block text-xs font-medium text-slate-300/85">
              Email or Username
            </label>
            <div className="relative">
              <Mail
                className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <input
                id="login-username"
                name="username"
                type="text"
                autoComplete="username"
                autoCapitalize="none"
                spellCheck={false}
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="name@example.com"
                className="w-full rounded-xl border border-white/15 bg-white/[0.05] py-3.5 pl-11 pr-4 text-sm text-white placeholder:text-slate-400/70 transition focus:border-[#2a85ff] focus:bg-white/[0.08] focus:outline-none focus:ring-1 focus:ring-[#2a85ff]/50"
              />
            </div>
          </div>

          <div>
            <label htmlFor="login-password" className="mb-2 block text-xs font-medium text-slate-300/85">
              Password
            </label>
            <div className="relative">
              <Lock
                className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <input
                id="login-password"
                name="password"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Your password"
                className="w-full rounded-xl border border-white/15 bg-white/[0.05] py-3.5 pl-11 pr-11 text-sm text-white placeholder:text-slate-400/70 transition focus:border-[#2a85ff] focus:bg-white/[0.08] focus:outline-none focus:ring-1 focus:ring-[#2a85ff]/50"
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-pressed={showPassword}
                aria-label={showPassword ? "Hide password" : "Show password"}
                className="absolute right-3 top-1/2 -translate-y-1/2 rounded-lg p-1.5 text-slate-400 transition hover:bg-white/10 hover:text-white"
              >
                {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          <div className="flex justify-end pt-0.5">
            <button
              type="button"
              onClick={() => forgotDialogRef.current?.showModal()}
              className="text-xs font-medium text-[#3b96ff] transition hover:text-[#6cb2ff] hover:underline"
            >
              Forgot password ?
            </button>
          </div>

          <div className="pt-2">
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-full border border-sky-300/25 py-3.5 text-base font-medium text-white shadow-[0_8px_24px_rgba(24,119,242,0.35)] transition hover:brightness-110 disabled:opacity-60"
              style={{
                background: "linear-gradient(180deg, #2b82c9 0%, #1c5a99 100%)",
              }}
            >
              {submitting ? "Signing in..." : "Login"}
            </button>
          </div>
        </form>
      </main>

      {/* Bottom Sign Up Link */}
      <p className="relative z-20 mt-8 text-center text-sm text-slate-400">
        Don&apos;t have an account?{" "}
        <Link to="/register" className="font-semibold text-white transition hover:text-[#3b96ff]">
          Sign Up
        </Link>
      </p>

      {/* Functional Forgot Password Guidance Dialog */}
      <dialog
        ref={forgotDialogRef}
        aria-labelledby="forgot-pw-title"
        className="m-auto w-full max-w-md rounded-2xl border border-white/15 bg-[#0f1328] p-6 text-slate-100 shadow-2xl"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-sky-500/15 text-sky-400">
              <KeyRound className="h-4 w-4" aria-hidden="true" />
            </div>
            <h1 id="forgot-pw-title" className="text-base font-semibold text-white">
              Password Reset Instructions
            </h1>
          </div>
          <button
            type="button"
            onClick={() => forgotDialogRef.current?.close()}
            aria-label="Close dialog"
            className="rounded-lg p-1 text-slate-400 hover:bg-white/10 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-4 space-y-3 text-xs leading-relaxed text-slate-300">
          <p>
            IntelliDQ secures accounts with PBKDF2 password hashing locally without an external
            SMTP relay.
          </p>
          <p>To reset your password from the backend terminal, run:</p>
          <pre className="overflow-x-auto rounded-lg border border-white/10 bg-black/50 p-3 font-mono text-[11px] text-sky-300">
            ..\.venv\Scripts\python.exe manage.py changepassword analyst
          </pre>
          <p>
            Or register a new analyst account via{" "}
            <Link
              to="/register"
              onClick={() => forgotDialogRef.current?.close()}
              className="font-semibold text-sky-400 hover:underline"
            >
              Sign Up
            </Link>
            .
          </p>
        </div>

        <form method="dialog" className="mt-5 flex justify-end">
          <button
            type="submit"
            autoFocus
            className="rounded-full bg-[#1c64a8] px-5 py-2 text-xs font-semibold text-white hover:bg-[#2577c4]"
          >
            Got it
          </button>
        </form>
      </dialog>
    </div>
  );
}
