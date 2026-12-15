// Account settings page: edit profile, change password, and delete account.

import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import PasswordInput from "../components/PasswordInput";
import { useAuth } from "../context/AuthContext";
import { formatAcademicYear } from "../utils/iiita";

export default function SettingsPage() {
  const { user, setUser } = useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState(user?.full_name || "");
  const [username, setUsername] = useState(user?.username || "");
  const [branch, setBranch] = useState(user?.branch || "");
  const [admissionYear, setAdmissionYear] = useState(user?.admission_year ? String(user.admission_year) : "");
  const [bio, setBio] = useState(user?.bio || "");

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [deletePassword, setDeletePassword] = useState("");

  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  const saveProfile = async (e) => {
    e.preventDefault();
    setStatusMsg("");
    setErrorMsg("");
    try {
      const updated = await api.put("/api/users/me", {
        full_name: fullName,
        username,
        branch: branch || null,
        admission_year: admissionYear ? Number(admissionYear) : null,
        bio,
      });
      setUser(updated);
      setStatusMsg("Profile updated.");
    } catch (err) {
      setErrorMsg(err.message);
    }
  };

  const changePassword = async (e) => {
    e.preventDefault();
    setStatusMsg("");
    setErrorMsg("");
    try {
      const res = await api.post("/api/users/me/change-password", {
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      setStatusMsg(res.message);
    } catch (err) {
      setErrorMsg(err.message);
    }
  };

  const deleteAccount = async (e) => {
    e.preventDefault();
    if (!window.confirm("Are you sure you want to permanently delete your account? This cannot be undone.")) return;
    setStatusMsg("");
    setErrorMsg("");
    try {
      await api.del("/api/users/me", { password: deletePassword });
      setUser(null);
      navigate("/");
    } catch (err) {
      setErrorMsg(err.message);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6 px-4 py-8">
      <div>
        <h1 className="text-2xl font-bold text-white">Account Settings</h1>
        <p className="text-sm text-slate-400">
          Signed in as <span className="text-slate-200">{user?.email}</span> • {formatAcademicYear(user?.academic_year)}
        </p>
      </div>

      {statusMsg && (
        <div className="rounded-lg border border-sky-500/40 bg-sky-500/10 px-4 py-2.5 text-sm text-sky-300">
          {statusMsg}
        </div>
      )}
      {errorMsg && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-sm text-red-300">
          {errorMsg}
        </div>
      )}

      {/* Edit profile */}
      <form onSubmit={saveProfile} className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/60 p-6">
        <h2 className="text-lg font-semibold text-white">Profile Details</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Full Name</label>
            <input
              type="text"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm text-slate-100 focus:border-sky-400 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Username</label>
            <input
              type="text"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm text-slate-100 focus:border-sky-400 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Branch</label>
            <input
              type="text"
              value={branch}
              onChange={(e) => setBranch(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm text-slate-100 focus:border-sky-400 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Admission Year</label>
            <input
              type="number"
              min="2000"
              max="2100"
              value={admissionYear}
              onChange={(e) => setAdmissionYear(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm text-slate-100 focus:border-sky-400 focus:outline-none"
            />
          </div>
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-300">Bio</label>
          <textarea
            rows={3}
            maxLength={500}
            value={bio}
            onChange={(e) => setBio(e.target.value)}
            placeholder="Tell batchmates what topics or languages you enjoy..."
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm text-slate-100 focus:border-sky-400 focus:outline-none"
          />
        </div>
        <button
          type="submit"
          className="rounded-lg bg-sky-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-sky-400"
        >
          Save Changes
        </button>
      </form>

      {/* Change password */}
      <form onSubmit={changePassword} className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/60 p-6">
        <h2 className="text-lg font-semibold text-white">Change Password</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Current Password</label>
            <PasswordInput
              id="current-pw"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              placeholder="Current password"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">New Password</label>
            <PasswordInput
              id="new-pw"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="New password"
              autoComplete="new-password"
            />
          </div>
        </div>
        <p className="text-xs text-slate-400">Rules: min 8 chars, at least 1 letter and 1 number, max 72 bytes.</p>
        <button
          type="submit"
          className="rounded-lg border border-sky-500/50 bg-sky-500/15 px-4 py-2 text-sm font-semibold text-sky-300 hover:bg-sky-500/25"
        >
          Update Password
        </button>
      </form>

      {/* Delete account */}
      <form onSubmit={deleteAccount} className="space-y-4 rounded-xl border border-red-900/60 bg-red-950/20 p-6">
        <h2 className="text-lg font-semibold text-red-300">Delete Account</h2>
        <p className="text-xs text-slate-400">
          Permanently remove your profile and login credentials. Enter your password to confirm.
        </p>
        <div className="max-w-sm">
          <PasswordInput
            id="delete-pw"
            value={deletePassword}
            onChange={(e) => setDeletePassword(e.target.value)}
            placeholder="Confirm password"
          />
        </div>
        <button
          type="submit"
          className="rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-500"
        >
          Delete My Account
        </button>
      </form>
    </div>
  );
}
