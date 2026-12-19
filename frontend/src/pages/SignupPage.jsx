// Open registration page: username (3-20), email, password + confirm, optional institute & country.

import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlertCircle, UserPlus } from "lucide-react";
import { api } from "../api/client";
import Logo from "../components/Logo";
import PasswordInput from "../components/PasswordInput";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";

export default function SignupPage() {
  const navigate = useNavigate();
  const { setUser } = useAuth();
  const toast = useToast();

  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [institute, setInstitute] = useState("");
  const [country, setCountry] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.post("/api/auth/register", {
        username,
        email,
        password,
        confirm_password: confirmPassword,
        institute: institute || null,
        country: country || null,
      });
      setUser(res.user);
      toast.success("Account created! Welcome to DuelForces.");
      navigate("/arena");
    } catch (err) {
      setError(err.message || "Registration failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <Card padding="lg">
        <div className="mb-6 flex flex-col items-center text-center">
          <Logo size={38} />
          <h1 className="mt-4 text-xl font-bold text-white">Create your DuelForces account</h1>
          <p className="mt-1 text-xs text-slate-400">1v1 coding duels on Codeforces &amp; LeetCode problems.</p>
        </div>

        {error && (
          <div className="mb-4 flex items-start gap-2 rounded-xl border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-sm text-red-300">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="signup-username" className="mb-1.5 block text-xs font-medium text-slate-300">
              Username
            </label>
            <input
              id="signup-username"
              type="text"
              required
              minLength={3}
              maxLength={20}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="3–20 chars (letters, numbers, _)"
              className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 transition duration-150 focus:border-sky-400 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="signup-email" className="mb-1.5 block text-xs font-medium text-slate-300">
              Email
            </label>
            <input
              id="signup-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 transition duration-150 focus:border-sky-400 focus:outline-none"
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="signup-institute" className="mb-1.5 block text-xs font-medium text-slate-300">
                Institute (optional)
              </label>
              <input
                id="signup-institute"
                type="text"
                value={institute}
                onChange={(e) => setInstitute(e.target.value)}
                placeholder="e.g. IIIT Allahabad"
                className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 transition duration-150 focus:border-sky-400 focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="signup-country" className="mb-1.5 block text-xs font-medium text-slate-300">
                Country (optional)
              </label>
              <input
                id="signup-country"
                type="text"
                value={country}
                onChange={(e) => setCountry(e.target.value)}
                placeholder="e.g. India"
                className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 transition duration-150 focus:border-sky-400 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label htmlFor="signup-password" className="mb-1.5 block text-xs font-medium text-slate-300">
              Password
            </label>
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

          <div>
            <label htmlFor="signup-confirm-password" className="mb-1.5 block text-xs font-medium text-slate-300">
              Confirm Password
            </label>
            <PasswordInput
              id="signup-confirm-password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Re-enter your password"
              autoComplete="new-password"
            />
          </div>

          <Button type="submit" disabled={submitting} size="lg" className="w-full">
            <UserPlus className="h-4 w-4" aria-hidden="true" />
            {submitting ? "Creating Account..." : "Sign Up & Start Dueling"}
          </Button>
        </form>

        <p className="mt-5 text-center text-xs text-slate-400">
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-sky-400 hover:underline">
            Log in
          </Link>
        </p>
      </Card>
    </div>
  );
}
