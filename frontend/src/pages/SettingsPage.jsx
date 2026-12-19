// Account settings page: edit profile, change password, and delete account.

import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertCircle, KeyRound, Save, Settings, Trash2, User } from "lucide-react";
import { api } from "../api/client";
import PasswordInput from "../components/PasswordInput";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import PageHeader from "../components/ui/PageHeader";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";

export default function SettingsPage() {
  const { user, setUser } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();

  const [fullName, setFullName] = useState(user?.full_name || "");
  const [username, setUsername] = useState(user?.username || "");
  const [institute, setInstitute] = useState(user?.institute || "");
  const [country, setCountry] = useState(user?.country || "");
  const [bio, setBio] = useState(user?.bio || "");

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [deletePassword, setDeletePassword] = useState("");

  const [errorMsg, setErrorMsg] = useState("");

  const saveProfile = async (e) => {
    e.preventDefault();
    setErrorMsg("");
    try {
      const updated = await api.put("/api/users/me", {
        full_name: fullName,
        username,
        institute: institute || null,
        country: country || null,
        bio,
      });
      setUser(updated);
      toast.success("Profile updated.");
    } catch (err) {
      setErrorMsg(err.message);
      toast.error(err.message);
    }
  };

  const changePassword = async (e) => {
    e.preventDefault();
    setErrorMsg("");
    try {
      const res = await api.post("/api/users/me/change-password", {
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      toast.success(res.message);
    } catch (err) {
      setErrorMsg(err.message);
      toast.error(err.message);
    }
  };

  const deleteAccount = async (e) => {
    e.preventDefault();
    if (!window.confirm("Are you sure you want to permanently delete your account? This cannot be undone.")) return;
    setErrorMsg("");
    try {
      await api.del("/api/users/me", { password: deletePassword });
      setUser(null);
      toast.info("Account deleted.");
      navigate("/");
    } catch (err) {
      setErrorMsg(err.message);
      toast.error(err.message);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6 px-4 py-8">
      <PageHeader
        icon={Settings}
        title="Account Settings"
        subtitle={
          <>
            Signed in as <span className="text-slate-200">{user?.email}</span>
            {user?.institute ? ` • ${user.institute}` : ""}
            {user?.country ? ` • ${user.country}` : ""}
          </>
        }
      />

      {errorMsg && (
        <div className="flex items-center gap-2 rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-300">
          <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Edit profile */}
      <Card as="form" onSubmit={saveProfile} className="space-y-4">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
          <User className="h-5 w-5 text-sky-400" aria-hidden="true" />
          Profile Details
        </h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="settings-fullname" className="mb-1.5 block text-xs font-medium text-slate-300">
              Full Name
            </label>
            <input
              id="settings-fullname"
              type="text"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm text-slate-100 focus:border-sky-400 focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="settings-username" className="mb-1.5 block text-xs font-medium text-slate-300">
              Username
            </label>
            <input
              id="settings-username"
              type="text"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm text-slate-100 focus:border-sky-400 focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="settings-institute" className="mb-1.5 block text-xs font-medium text-slate-300">
              Institute / College
            </label>
            <input
              id="settings-institute"
              type="text"
              value={institute}
              onChange={(e) => setInstitute(e.target.value)}
              placeholder="Optional"
              className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-400 focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="settings-country" className="mb-1.5 block text-xs font-medium text-slate-300">
              Country
            </label>
            <input
              id="settings-country"
              type="text"
              value={country}
              onChange={(e) => setCountry(e.target.value)}
              placeholder="Optional"
              className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-400 focus:outline-none"
            />
          </div>
        </div>
        <div>
          <label htmlFor="settings-bio" className="mb-1.5 block text-xs font-medium text-slate-300">
            Bio
          </label>
          <textarea
            id="settings-bio"
            rows={3}
            maxLength={500}
            value={bio}
            onChange={(e) => setBio(e.target.value)}
            placeholder="Tell peers what topics or languages you enjoy..."
            className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-400 focus:outline-none"
          />
        </div>
        <Button type="submit" variant="primary">
          <Save className="h-4 w-4" aria-hidden="true" />
          Save Changes
        </Button>
      </Card>

      {/* Change password */}
      <Card as="form" onSubmit={changePassword} className="space-y-4">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
          <KeyRound className="h-5 w-5 text-sky-400" aria-hidden="true" />
          Change Password
        </h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="current-pw" className="mb-1.5 block text-xs font-medium text-slate-300">
              Current Password
            </label>
            <PasswordInput
              id="current-pw"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              placeholder="Current password"
            />
          </div>
          <div>
            <label htmlFor="new-pw" className="mb-1.5 block text-xs font-medium text-slate-300">
              New Password
            </label>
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
        <Button type="submit" variant="soft">
          <KeyRound className="h-4 w-4" aria-hidden="true" />
          Update Password
        </Button>
      </Card>

      {/* Delete account */}
      <Card as="form" variant="danger" onSubmit={deleteAccount} className="space-y-4">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-red-300">
          <Trash2 className="h-5 w-5" aria-hidden="true" />
          Delete Account
        </h2>
        <p className="text-xs leading-relaxed text-slate-400">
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
        <Button type="submit" variant="danger">
          <Trash2 className="h-4 w-4" aria-hidden="true" />
          Delete My Account
        </Button>
      </Card>
    </div>
  );
}
