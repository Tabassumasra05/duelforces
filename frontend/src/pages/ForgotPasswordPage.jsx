// Forgot password page: requests a one-time password reset link emailed to the user (30m expiry).

import { useState } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, Mail } from "lucide-react";
import { api } from "../api/client";
import Logo from "../components/Logo";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import { useToast } from "../context/ToastContext";

export default function ForgotPasswordPage() {
  const toast = useToast();
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleRequestLink = async (e) => {
    e.preventDefault();
    setError("");
    setInfo("");
    setSubmitting(true);
    try {
      const res = await api.post("/api/auth/forgot-password", { email });
      setInfo(res.message);
      toast.success("Check your inbox for the reset link.");
    } catch (err) {
      setError(err.message || "Could not send reset link.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <Card padding="lg">
        <div className="mb-6 flex flex-col items-center text-center">
          <Logo size={38} />
          <h1 className="mt-4 text-xl font-bold text-white">Reset your password</h1>
          <p className="mt-1 text-xs leading-relaxed text-slate-400">
            Enter your email and we will send a one-time reset link (valid for 30 minutes).
          </p>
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

        <form onSubmit={handleRequestLink} className="space-y-4">
          <div>
            <label htmlFor="forgot-email" className="mb-1.5 block text-xs font-medium text-slate-300">
              Account Email
            </label>
            <input
              id="forgot-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 transition duration-150 focus:border-sky-400 focus:outline-none"
            />
          </div>
          <Button type="submit" disabled={submitting} size="lg" className="w-full">
            <Mail className="h-4 w-4" aria-hidden="true" />
            {submitting ? "Sending..." : "Send Reset Link"}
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
