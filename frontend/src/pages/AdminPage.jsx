// Admin moderation dashboard: list users, ban/unban, cancel duels, and inspect user reports.

import { useEffect, useState } from "react";
import { api } from "../api/client";
import { formatIST } from "../utils/time";

export default function AdminPage() {
  const [users, setUsers] = useState([]);
  const [reports, setReports] = useState([]);
  const [duelIdToCancel, setDuelIdToCancel] = useState("");
  const [roomCodeToCancel, setRoomCodeToCancel] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const loadData = async () => {
    try {
      const [u, r] = await Promise.all([api.get("/api/admin/users"), api.get("/api/admin/reports")]);
      setUsers(u);
      setReports(r);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const toggleBan = async (userId) => {
    setError("");
    setMessage("");
    try {
      const res = await api.post(`/api/admin/users/${userId}/ban`);
      setMessage(res.message);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const setReportStatus = async (reportId, statusValue) => {
    setError("");
    setMessage("");
    try {
      await api.post(`/api/admin/reports/${reportId}/status?status_value=${statusValue}`);
      setMessage(`Report #${reportId} marked ${statusValue}.`);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCancelDuel = async (e) => {
    e.preventDefault();
    if (!duelIdToCancel) return;
    setError("");
    setMessage("");
    try {
      const res = await api.post(`/api/admin/duels/${duelIdToCancel}/cancel`);
      setMessage(res.message || "Duel cancelled.");
      setDuelIdToCancel("");
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCancelRoom = async (e) => {
    e.preventDefault();
    if (!roomCodeToCancel.trim()) return;
    setError("");
    setMessage("");
    try {
      const res = await api.post(`/api/admin/rooms/${roomCodeToCancel.trim().toUpperCase()}/cancel`);
      setMessage(res.message || "Room cancelled.");
      setRoomCodeToCancel("");
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-8 px-4 py-8">
      <div>
        <h1 className="text-2xl font-bold text-white">Admin Moderation Panel</h1>
        <p className="text-sm text-slate-400">Manage registered students, ban abusers, cancel duels, and review reports.</p>
      </div>

      {message && (
        <div className="rounded-lg border border-sky-500/40 bg-sky-500/10 px-4 py-2.5 text-sm text-sky-300">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-sm text-red-300">
          {error}
        </div>
      )}

      {/* Cancel duel or room */}
      <div className="grid gap-4 sm:grid-cols-2">
        <form onSubmit={handleCancelDuel} className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Cancel Duel by ID</label>
            <input
              type="number"
              min="1"
              value={duelIdToCancel}
              onChange={(e) => setDuelIdToCancel(e.target.value)}
              placeholder="Duel ID (e.g. 42)"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm text-slate-100 focus:border-sky-400 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            className="rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-500"
          >
            Cancel Duel
          </button>
        </form>
        <form onSubmit={handleCancelRoom} className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Cancel Room by Code</label>
            <input
              type="text"
              maxLength={8}
              value={roomCodeToCancel}
              onChange={(e) => setRoomCodeToCancel(e.target.value.toUpperCase())}
              placeholder="Room Code (e.g. K7M2XP)"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 font-mono text-sm uppercase text-slate-100 focus:border-sky-400 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            className="rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-500"
          >
            Cancel Room
          </button>
        </form>
      </div>

      {/* Users table */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
        <h2 className="mb-4 text-lg font-semibold text-white">Students ({users.length})</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="py-2 pr-4">User</th>
                <th className="py-2 pr-4">Email</th>
                <th className="py-2 pr-4">Institute / Country</th>
                <th className="py-2 pr-4">Status</th>
                <th className="py-2">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="py-2.5 pr-4">
                    <div className="font-medium text-white">{u.full_name}</div>
                    <div className="text-xs text-slate-400">@{u.username}</div>
                  </td>
                  <td className="py-2.5 pr-4 text-slate-300">{u.email}</td>
                  <td className="py-2.5 pr-4 text-slate-300">
                    {u.institute || "—"} {u.country ? `(${u.country})` : ""}
                  </td>
                  <td className="py-2.5 pr-4">
                    {u.is_banned ? (
                      <span className="rounded bg-red-500/20 px-2 py-0.5 text-xs text-red-300">Banned</span>
                    ) : u.is_verified ? (
                      <span className="rounded bg-sky-500/20 px-2 py-0.5 text-xs text-sky-300">Active</span>
                    ) : (
                      <span className="rounded bg-slate-700 px-2 py-0.5 text-xs text-slate-300">Unverified</span>
                    )}
                  </td>
                  <td className="py-2.5">
                    {!u.is_admin && (
                      <button
                        onClick={() => toggleBan(u.id)}
                        className={`rounded-md px-3 py-1 text-xs font-semibold ${
                          u.is_banned
                            ? "bg-slate-700 text-white hover:bg-slate-600"
                            : "bg-red-600/80 text-white hover:bg-red-500"
                        }`}
                      >
                        {u.is_banned ? "Unban" : "Ban"}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Reports */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
        <h2 className="mb-4 text-lg font-semibold text-white">User Reports ({reports.length})</h2>
        {reports.length === 0 ? (
          <p className="text-sm text-slate-400">No reports submitted yet.</p>
        ) : (
          <div className="space-y-3">
            {reports.map((r) => (
              <div
                key={r.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 bg-slate-950/60 p-4"
              >
                <div>
                  <div className="text-sm text-white">
                    <span className="font-semibold text-sky-400">@{r.reporter_username}</span> reported{" "}
                    <span className="font-semibold text-red-300">@{r.reported_username}</span>
                  </div>
                  <p className="mt-1 text-sm text-slate-300">{r.reason}</p>
                  <p className="mt-1 text-xs text-slate-500">
                    {formatIST(r.created_at)} • Status: {r.status}
                  </p>
                </div>
                <div className="flex gap-2">
                  <button
                    onClick={() => setReportStatus(r.id, "reviewed")}
                    className="rounded border border-sky-500/40 px-2.5 py-1 text-xs text-sky-300 hover:bg-sky-500/15"
                  >
                    Mark Reviewed
                  </button>
                  <button
                    onClick={() => setReportStatus(r.id, "dismissed")}
                    className="rounded border border-slate-700 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-800"
                  >
                    Dismiss
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
