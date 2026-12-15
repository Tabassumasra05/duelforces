// 6-digit email OTP verification page with a 60-second resend cooldown timer.

import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import Logo from "../components/Logo";
import { useAuth } from "../context/AuthContext";

export default function VerifyOtpPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const { setUser } = useAuth();

  const [email, setEmail] = useState(location.state?.email || "");
  const [otp, setOtp] = useState("");
  const [cooldown, setCooldown] = useState(60);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (cooldown <= 0) return;
    const t = setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => clearTimeout(t);
  }, [cooldown]);

  const handleVerify = async (e) => {
    e.preventDefault();
    setError("");
    setInfo("");
    setSubmitting(true);
    try {
      const res = await api.post("/api/auth/verify-otp", { email, otp });
      setUser(res.user);
      navigate("/arena");
    } catch (err) {
      setError(err.message || "Verification failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleResend = async () => {
    setError("");
    setInfo("");
    try {
      const res = await api.post("/api/auth/resend-otp", { email, purpose: "register" });
      setInfo(res.message);
      setCooldown(60);
    } catch (err) {
      setError(err.message || "Could not resend OTP.");
    }
  };

  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-7">
        <div className="mb-6 flex flex-col items-center text-center">
          <Logo size={38} />
          <h1 className="mt-4 text-xl font-bold text-white">Verify your IIITA email</h1>
          <p className="mt-1 text-xs text-slate-400">
            Enter the 6-digit OTP sent to your email (expires in 10 minutes; max 5 wrong attempts).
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

        <form onSubmit={handleVerify} className="space-y-4">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="iit2025063@iiita.ac.in"
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-slate-100 focus:border-sky-400 focus:outline-none"
            />
          </div>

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

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-sky-500 py-2.5 text-sm font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
          >
            {submitting ? "Verifying..." : "Verify Account"}
          </button>
        </form>

        <div className="mt-4 flex items-center justify-between text-xs text-slate-400">
          <button
            type="button"
            disabled={cooldown > 0 || !email}
            onClick={handleResend}
            className="text-sky-400 hover:underline disabled:text-slate-600 disabled:no-underline"
          >
            {cooldown > 0 ? `Resend OTP in ${cooldown}s` : "Resend OTP"}
          </button>
          <Link to="/login" className="hover:text-slate-200">
            Back to Login
          </Link>
        </div>
      </div>
    </div>
  );
}
