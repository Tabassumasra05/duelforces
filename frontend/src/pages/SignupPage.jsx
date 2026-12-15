// Student registration page: enforces @iiita.ac.in email, password rules, and auto-fills branch/year.

import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import Logo from "../components/Logo";
import PasswordInput from "../components/PasswordInput";
import { parseIiitaEmail } from "../utils/iiita";

export default function SignupPage() {
  const navigate = useNavigate();
  const [fullName, setFullName] = useState("");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [branch, setBranch] = useState("");
  const [admissionYear, setAdmissionYear] = useState("");
  const [branchEdited, setBranchEdited] = useState(false);
  const [yearEdited, setYearEdited] = useState(false);
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleEmailChange = (val) => {
    setEmail(val);
    const parsed = parseIiitaEmail(val);
    // Auto-fill branch & admission year only if the student has not manually edited them.
    if (!branchEdited && parsed.branch) setBranch(parsed.branch);
    if (!yearEdited && parsed.admissionYear) setAdmissionYear(parsed.admissionYear);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const res = await api.post("/api/auth/register", {
        full_name: fullName,
        username,
        email,
        password,
        branch: branch || null,
        admission_year: admissionYear ? Number(admissionYear) : null,
      });
      navigate("/verify-otp", { state: { email: res.email } });
    } catch (err) {
      setError(err.message || "Registration failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-7">
        <div className="mb-6 flex flex-col items-center text-center">
          <Logo size={38} />
          <h1 className="mt-4 text-xl font-bold text-white">Create your DuelForces account</h1>
          <p className="mt-1 text-xs text-slate-400">Only @iiita.ac.in institute emails are accepted.</p>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-sm text-red-300">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Full Name</label>
            <input
              type="text"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="e.g. Asra Tabassum"
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-400 focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Username</label>
            <input
              type="text"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="3-24 chars (letters, numbers, _)"
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-400 focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">IIITA Institute Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => handleEmailChange(e.target.value)}
              placeholder="iit2025063@iiita.ac.in"
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-400 focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Branch</label>
              <input
                type="text"
                value={branch}
                onChange={(e) => {
                  setBranchEdited(true);
                  setBranch(e.target.value);
                }}
                placeholder="IT / ECE / IT-BI"
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-400 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Admission Year</label>
              <input
                type="number"
                min="2000"
                max="2100"
                value={admissionYear}
                onChange={(e) => {
                  setYearEdited(true);
                  setAdmissionYear(e.target.value);
                }}
                placeholder="2025"
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-400 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Password</label>
            <PasswordInput
              id="signup-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Create a strong password"
              autoComplete="new-password"
            />
            <p className="mt-1.5 text-xs text-slate-400">
              Rules: minimum 8 characters, at least 1 letter and 1 number, maximum 72 bytes.
            </p>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-sky-500 py-2.5 text-sm font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
          >
            {submitting ? "Sending OTP..." : "Sign Up & Send OTP"}
          </button>
        </form>

        <p className="mt-5 text-center text-xs text-slate-400">
          Already verified?{" "}
          <Link to="/login" className="text-sky-400 hover:underline">
            Log in
          </Link>
        </p>
      </div>
    </div>
  );
}
