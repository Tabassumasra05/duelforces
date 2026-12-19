// Password reset page reached via the emailed ?token=... link.

import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { AlertCircle, KeyRound } from "lucide-react";
import { api } from "../api/client";
import Logo from "../components/Logo";
import PasswordInput from "../components/PasswordInput";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import { useToast } from "../context/ToastContext";

export default function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const toast = useToast();

  const [token, setToken] = useState(searchParams.get("token") || "");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setInfo("");
    if (newPassword !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.post("/api/auth/reset-password", {
        token,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      setInfo(res.message);
      toast.success("Password updated! Redirecting to login...");
      setTimeout(() => navigate("/login"), 1200);
    } catch (err) {
      setError(err.message || "Reset failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <Card padding="lg">
        <div className="mb-6 flex flex-col items-center text-center">
          <Logo size={38} />
          <h1 className="mt-4 text-xl font-bold text-white">Choose a new password</h1>
          <p className="mt-1 text-xs text-slate-400">One-time reset links expire after 30 minutes.</p>
        </div>

        {error && (
          <div className="mb-4 flex items-start gap-2 rounded-xl border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-sm text-red-300">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}
        {info && (
          <div className="mb-4 rounded-xl border border-sky-500/40 bg-sky-500/10 px-3.5 py-2.5 text-sm text-sky-300">
            {info}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {!searchParams.get("token") && (
            <div>
              <label htmlFor="reset-token" className="mb-1.5 block text-xs font-medium text-slate-300">
                Reset Token
              </label>
              <input
                id="reset-token"
                type="text"
                required
                value={token}
                onChange={(e) => setToken(e.target.value)}
                placeholder="Paste reset token"
                className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 transition duration-150 focus:border-sky-400 focus:outline-none"
              />
            </div>
          )}

          <div>
            <label htmlFor="reset-pw" className="mb-1.5 block text-xs font-medium text-slate-300">
              New Password
            </label>
            <PasswordInput
              id="reset-pw"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="New password"
              autoComplete="new-password"
            />
            <p className="mt-1.5 text-xs text-slate-400">
              Rules: min 8 chars, at least 1 letter and 1 number, max 72 bytes.
            </p>
          </div>

          <div>
            <label htmlFor="reset-confirm-pw" className="mb-1.5 block text-xs font-medium text-slate-300">
              Confirm New Password
            </label>
            <PasswordInput
              id="reset-confirm-pw"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Confirm new password"
              autoComplete="new-password"
            />
          </div>

          <Button type="submit" disabled={submitting} size="lg" className="w-full">
            <KeyRound className="h-4 w-4" aria-hidden="true" />
            {submitting ? "Updating..." : "Reset Password"}
          </Button>
        </form>

        <p className="mt-5 text-center text-xs text-slate-400">
          <Link to="/login" className="font-medium text-sky-400 hover:underline">
            Back to Login
          </Link>
        </p>
      </Card>
    </div>
  );
}
