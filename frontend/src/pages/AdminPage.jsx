// Admin moderation dashboard: list users, ban/unban, cancel duels/rooms, and inspect user reports.

import { useEffect, useState } from "react";
import { AlertCircle, Flag, ShieldCheck, Users } from "lucide-react";
import { api } from "../api/client";
import Badge from "../components/ui/Badge";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import EmptyState from "../components/ui/EmptyState";
import PageHeader from "../components/ui/PageHeader";
import { TableSkeleton } from "../components/ui/Skeleton";
import { useToast } from "../context/ToastContext";
import { formatIST } from "../utils/time";

export default function AdminPage() {
  const toast = useToast();
  const [users, setUsers] = useState([]);
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [duelIdToCancel, setDuelIdToCancel] = useState("");
  const [roomCodeToCancel, setRoomCodeToCancel] = useState("");
  const [error, setError] = useState("");

  const loadData = async () => {
    try {
      const [u, r] = await Promise.all([api.get("/api/admin/users"), api.get("/api/admin/reports")]);
      setUsers(u);
      setReports(r);
      setError("");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const toggleBan = async (userId) => {
    setError("");
    try {
      const res = await api.post(`/api/admin/users/${userId}/ban`);
      toast.success(res.message);
      await loadData();
    } catch (err) {
      setError(err.message);
      toast.error(err.message);
    }
  };

  const setReportStatus = async (reportId, statusValue) => {
    setError("");
    try {
      await api.post(`/api/admin/reports/${reportId}/status?status_value=${statusValue}`);
      toast.success(`Report #${reportId} marked ${statusValue}.`);
      await loadData();
    } catch (err) {
      setError(err.message);
      toast.error(err.message);
    }
  };

  const handleCancelDuel = async (e) => {
    e.preventDefault();
    if (!duelIdToCancel) return;
    setError("");
    try {
      const res = await api.post(`/api/admin/duels/${duelIdToCancel}/cancel`);
      toast.success(res.message || "Duel cancelled.");
      setDuelIdToCancel("");
    } catch (err) {
      setError(err.message);
      toast.error(err.message);
    }
  };

  const handleCancelRoom = async (e) => {
    e.preventDefault();
    if (!roomCodeToCancel.trim()) return;
    setError("");
    try {
      const res = await api.post(`/api/admin/rooms/${roomCodeToCancel.trim().toUpperCase()}/cancel`);
      toast.success(res.message || "Room cancelled.");
      setRoomCodeToCancel("");
    } catch (err) {
      setError(err.message);
      toast.error(err.message);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <PageHeader
        icon={ShieldCheck}
        title="Admin Moderation Panel"
        subtitle="Manage registered players, ban abusers, cancel duels or rooms, and review user reports."
      />

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-300">
          <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {/* Cancel duel or room */}
      <div className="grid gap-4 sm:grid-cols-2">
        <Card as="form" onSubmit={handleCancelDuel} className="flex flex-wrap items-end gap-3">
          <div className="flex-1 min-w-[160px]">
            <label className="mb-1.5 block text-xs font-medium text-slate-300">Cancel Duel by ID</label>
            <input
              type="number"
              min="1"
              value={duelIdToCancel}
              onChange={(e) => setDuelIdToCancel(e.target.value)}
              placeholder="Duel ID (e.g. 42)"
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-slate-100 focus:border-sky-400 focus:outline-none"
            />
          </div>
          <Button type="submit" variant="danger">
            Cancel Duel
          </Button>
        </Card>
        <Card as="form" onSubmit={handleCancelRoom} className="flex flex-wrap items-end gap-3">
          <div className="flex-1 min-w-[160px]">
            <label className="mb-1.5 block text-xs font-medium text-slate-300">Cancel Room by Code</label>
            <input
              type="text"
              maxLength={8}
              value={roomCodeToCancel}
              onChange={(e) => setRoomCodeToCancel(e.target.value.toUpperCase())}
              placeholder="Room Code (e.g. K7M2XP)"
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 font-mono text-sm uppercase text-slate-100 focus:border-sky-400 focus:outline-none"
            />
          </div>
          <Button type="submit" variant="danger">
            Cancel Room
          </Button>
        </Card>
      </div>

      {/* Users table */}
      <Card className="space-y-4">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
          <Users className="h-5 w-5 text-sky-400" aria-hidden="true" />
          Players ({users.length})
        </h2>
        {loading ? (
          <TableSkeleton rows={5} />
        ) : (
          <div className="max-h-[420px] overflow-auto rounded-xl border border-slate-800">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 z-10 border-b border-slate-800 bg-slate-950 text-xs uppercase text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">User</th>
                  <th className="px-4 py-2.5">Email</th>
                  <th className="px-4 py-2.5">Institute / Country</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {users.map((u) => (
                  <tr key={u.id} className="even:bg-slate-950/40">
                    <td className="px-4 py-3">
                      <div className="font-medium text-white">{u.full_name}</div>
                      <div className="text-xs text-slate-400">@{u.username}</div>
                    </td>
                    <td className="px-4 py-3 text-slate-300">{u.email}</td>
                    <td className="px-4 py-3 text-slate-300">
                      {u.institute || "—"} {u.country ? `(${u.country})` : ""}
                    </td>
                    <td className="px-4 py-3">
                      {u.is_banned ? (
                        <Badge tone="danger">Banned</Badge>
                      ) : u.is_verified ? (
                        <Badge tone="solved">Active</Badge>
                      ) : (
                        <Badge tone="neutral">Unverified</Badge>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {!u.is_admin && (
                        <Button
                          variant={u.is_banned ? "secondary" : "danger"}
                          size="xs"
                          onClick={() => toggleBan(u.id)}
                        >
                          {u.is_banned ? "Unban" : "Ban"}
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Reports */}
      <Card className="space-y-4">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
          <Flag className="h-5 w-5 text-sky-400" aria-hidden="true" />
          User Reports ({reports.length})
        </h2>
        {reports.length === 0 ? (
          <EmptyState icon={Flag} title="No reports submitted yet" description="Player moderation reports will appear here." />
        ) : (
          <div className="space-y-3">
            {reports.map((r) => (
              <div
                key={r.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/60 p-4"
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
                  <Button variant="soft" size="xs" onClick={() => setReportStatus(r.id, "reviewed")}>
                    Mark Reviewed
                  </Button>
                  <Button variant="secondary" size="xs" onClick={() => setReportStatus(r.id, "dismissed")}>
                    Dismiss
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
