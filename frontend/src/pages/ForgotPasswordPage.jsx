// Forgot password flow: request OTP via IIITA email, then enter OTP + new password.

import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import Logo from "../components/Logo";
import PasswordInput from "../components/PasswordInput";

export default function ForgotPasswordPage() {
  const navigate = useNavigate();
  const [step, setStep] = useState(1);
  const [email, setEmail] = useState("");
  const [otp, setOtp] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleRequestOtp = async (e) => {
    e.preventDefault();
    setError("");
    setInfo("");
    setSubmitting(true);
    try {
      const res = await api.post("/api/auth/forgot-password", { email });
      setInfo(res.message);
      setStep(2);
    } catch (err) {
      setError(err.message || "Could not send reset OTP.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleReset = async (e) => {
    e.preventDefault();
    setError("");
    setInfo("");
    setSubmitting(true);
    try {
      const res = await api.post("/api/auth/reset-password", {
        email,
        otp,
        new_password: newPassword,
      });
      setInfo(res.message);
      setTimeout(() => navigate("/login"), 1200);
    } catch (err) {
      setError(err.message || "Password reset failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-7">
        <div className="mb-6 flex flex-col items-center text-center">
          <Logo size={38} />
          <h1 className="mt-4 text-xl font-bold text-white">Reset your password</h1>
          <p className="mt-1 text-xs text-slate-400">
            {step === 1 ? "We will email a 6-digit OTP to your @iiita.ac.in address." : "Enter the OTP and your new password."}
          </p>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-sm text-red-300">
            {error}
          </div>
        )}
        {info && (
          <div className="mb-4 rounded-lg border border-sky-500/40 bg-sky-500/10 px-3.5 py-2.5 text-sm text-sky-300">
            {info}
          </div>
        )}

        {step === 1 ? (
          <form onSubmit={handleRequestOtp} className="space-y-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Institute Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="iit2025063@iiita.ac.in"
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-slate-100 focus:border-sky-400 focus:outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-sky-500 py-2.5 text-sm font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
            >
              {submitting ? "Sending OTP..." : "Send Reset OTP"}
            </button>
          </form>
        ) : (
          <form onSubmit={handleReset} className="space-y-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">6-Digit OTP</label>
              <input
                type="text"
                required
                maxLength={6}
                value={otp}
                onChange={(e) => setOtp(e.target.value.replace(/\D/g, ""))}
                placeholder="123456"
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-center font-mono text-lg tracking-widest text-slate-100 focus:border-sky-400 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">New Password</label>
              <PasswordInput
                id="reset-new-password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="New password"
                autoComplete="new-password"
              />
              <p className="mt-1.5 text-xs text-slate-400">
                Rules: min 8 chars, at least 1 letter and 1 number, max 72 bytes.
              </p>
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-sky-500 py-2.5 text-sm font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
            >
              {submitting ? "Updating..." : "Reset Password"}
            </button>
          </form>
        )}

        <p className="mt-5 text-center text-xs text-slate-400">
          <Link to="/login" className="text-sky-400 hover:underline">
            Back to Login
          </Link>
        </p>
      </div>
    </div>
  );
}
