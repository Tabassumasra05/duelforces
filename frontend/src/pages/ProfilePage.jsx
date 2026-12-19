// Public student profile page (/u/:username): avatar, CF verification & stats, duel stats, H2H, badges.

import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api/client";
import Avatar from "../components/Avatar";
import RatingGraph from "../components/RatingGraph";
import RoomForm from "../components/RoomForm";
import { useAuth } from "../context/AuthContext";
import { formatIST } from "../utils/time";

function getCfRankColor(rank) {
  const r = (rank || "").toLowerCase();
  if (r.includes("grandmaster")) return "text-red-400";
  if (r.includes("master") && !r.includes("candidate")) return "text-orange-400";
  if (r.includes("candidate master")) return "text-violet-400";
  if (r.includes("expert")) return "text-blue-400";
  if (r.includes("specialist")) return "text-cyan-400";
  if (r.includes("pupil")) return "text-emerald-400";
  return "text-slate-400";
}

export default function ProfilePage() {
  const { username } = useParams();
  const navigate = useNavigate();
  const { user: viewerUser, refreshMe } = useAuth();

  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionMsg, setActionMsg] = useState("");
  const [actionErr, setActionErr] = useState("");
  const [avatarBust, setAvatarBust] = useState(0);

  // Codeforces verification state
  const [cfInput, setCfInput] = useState("");
  const [cfChallenge, setCfChallenge] = useState(null);
  const [cfBusy, setCfBusy] = useState(false);

  // LeetCode verification state
  const [lcInput, setLcInput] = useState("");
  const [lcChallenge, setLcChallenge] = useState(null);
  const [lcBusy, setLcBusy] = useState(false);

  // Duel history filters
  const [platformFilter, setPlatformFilter] = useState("all");
  const [resultFilter, setResultFilter] = useState("all");

  // Report modal/form state
  const [reportOpen, setReportOpen] = useState(false);
  const [reportReason, setReportReason] = useState("");
  const [challengeOpen, setChallengeOpen] = useState(false);

  const loadProfile = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await api.get(`/api/users/${username}/profile`);
      setProfile(data);
    } catch (err) {
      setError(err.message || "Could not load profile.");
    } finally {
      setLoading(false);
    }
  }, [username]);

  useEffect(() => {
    loadProfile();
  }, [loadProfile]);

  const handleAvatarUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setActionErr("");
    setActionMsg("");
    if (file.size > 1024 * 1024) {
      setActionErr("Image must be 1 MB or smaller.");
      return;
    }
    const form = new FormData();
    form.append("file", file);
    try {
      await api.post("/api/users/me/avatar", form);
      setAvatarBust((b) => b + 1);
      await loadProfile();
      await refreshMe();
      setActionMsg("Profile picture updated.");
    } catch (err) {
      setActionErr(err.message);
    }
  };

  const handleAvatarRemove = async () => {
    setActionErr("");
    setActionMsg("");
    try {
      await api.del("/api/users/me/avatar");
      setAvatarBust((b) => b + 1);
      await loadProfile();
      await refreshMe();
      setActionMsg("Reverted to Codeforces avatar / initials.");
    } catch (err) {
      setActionErr(err.message);
    }
  };

  const handleStartCfVerify = async (e) => {
    e.preventDefault();
    setActionErr("");
    setActionMsg("");
    setCfBusy(true);
    try {
      const res = await api.post("/api/codeforces/verify/start", { handle: cfInput });
      setCfChallenge(res);
    } catch (err) {
      setActionErr(err.message);
    } finally {
      setCfBusy(false);
    }
  };

  const handleCheckCfVerify = async () => {
    setActionErr("");
    setActionMsg("");
    setCfBusy(true);
    try {
      const res = await api.post("/api/codeforces/verify/check");
      setCfChallenge(null);
      setCfInput("");
      setActionMsg(res.message);
      await loadProfile();
      await refreshMe();
    } catch (err) {
      setActionErr(err.message);
    } finally {
      setCfBusy(false);
    }
  };

  const handleUnlinkCf = async () => {
    if (!window.confirm("Unlink your Codeforces handle?")) return;
    setActionErr("");
    setActionMsg("");
    try {
      const res = await api.del("/api/codeforces/unlink");
      setActionMsg(res.message);
      await loadProfile();
      await refreshMe();
    } catch (err) {
      setActionErr(err.message);
    }
  };

  const handleRefreshCf = async () => {
    setActionErr("");
    setActionMsg("");
    try {
      const res = await api.post(`/api/codeforces/refresh/${username}`);
      setActionMsg(res.message);
      await loadProfile();
    } catch (err) {
      setActionErr(err.message);
    }
  };

  const handleStartLcVerify = async (e) => {
    e.preventDefault();
    setActionErr("");
    setActionMsg("");
    setLcBusy(true);
    try {
      const res = await api.post("/api/leetcode/verify/start", { username: lcInput });
      setLcChallenge(res);
    } catch (err) {
      setActionErr(err.message);
    } finally {
      setLcBusy(false);
    }
  };

  const handleCheckLcVerify = async () => {
    setActionErr("");
    setActionMsg("");
    setLcBusy(true);
    try {
      const res = await api.post("/api/leetcode/verify/check");
      setLcChallenge(null);
      setLcInput("");
      setActionMsg(res.message);
      await loadProfile();
      await refreshMe();
    } catch (err) {
      setActionErr(err.message);
    } finally {
      setLcBusy(false);
    }
  };

  const handleUnlinkLc = async () => {
    if (!window.confirm("Unlink your LeetCode username?")) return;
    setActionErr("");
    setActionMsg("");
    try {
      const res = await api.del("/api/leetcode/unlink");
      setActionMsg(res.message);
      await loadProfile();
      await refreshMe();
    } catch (err) {
      setActionErr(err.message);
    }
  };

  const handleRefreshLc = async () => {
    setActionErr("");
    setActionMsg("");
    try {
      const res = await api.post(`/api/leetcode/refresh/${username}`);
      setActionMsg(res.message);
      await loadProfile();
    } catch (err) {
      setActionErr(err.message);
    }
  };

  const handleReportSubmit = async (e) => {
    e.preventDefault();
    setActionErr("");
    setActionMsg("");
    try {
      const res = await api.post(`/api/users/${username}/report`, { reason: reportReason });
      setActionMsg(res.message);
      setReportReason("");
      setReportOpen(false);
    } catch (err) {
      setActionErr(err.message);
    }
  };

  if (loading) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-12 text-center text-sm text-slate-400">
        Loading student profile...
      </div>
    );
  }

  if (error || !profile) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-12">
        <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-6 text-sm text-red-300">
          {error || "Student not found."}
        </div>
      </div>
    );
  }

  const { user, is_own_profile, codeforces, cf_error, leetcode, lc_error, duel_stats, head_to_head, badges, practice } =
    profile;

  const removeUpsolveItem = async (itemId) => {
    try {
      await api.delete(`/api/rooms/upsolve/${itemId}`);
      setProfile((prev) =>
        prev && prev.practice
          ? {
              ...prev,
              practice: {
                ...prev.practice,
                upsolve_list: (prev.practice.upsolve_list || []).filter((item) => item.id !== itemId),
              },
            }
          : prev
      );
    } catch (err) {
      setActionErr(err.message || "Could not remove upsolve item.");
    }
  };

  const formatMmSs = (sec) => {
    if (sec == null) return "—";
    const s = Math.max(0, Math.round(sec));
    const m = Math.floor(s / 60);
    const r = s % 60;
    return `${m}:${String(r).padStart(2, "0")}`;
  };
  const cfRatingPoints = (codeforces?.rating_history || []).map((r) => ({
    rating: r.newRating,
    label: r.contestName,
  }));
  const duelRatingPoints = (duel_stats?.rating_history || []).map((r) => ({
    rating: r.rating,
    label: `Duel #${r.duel_id}`,
  }));

  const filteredHistory = (duel_stats?.history || []).filter((d) => {
    if (platformFilter !== "all" && d.platform !== platformFilter) return false;
    if (resultFilter !== "all" && d.outcome !== resultFilter) return false;
    return true;
  });

  const bucketEntries = Object.entries(codeforces?.solved_by_rating || {});
  const maxBucketVal = Math.max(1, ...bucketEntries.map(([, v]) => v));

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      {actionMsg && (
        <div className="rounded-lg border border-sky-500/40 bg-sky-500/10 px-4 py-2.5 text-sm text-sky-300">
          {actionMsg}
        </div>
      )}
      {actionErr && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-sm text-red-300">
          {actionErr}
        </div>
      )}

      {/* Header card */}
      <div className="flex flex-col justify-between gap-6 rounded-2xl border border-slate-800 bg-slate-900/70 p-6 md:flex-row md:items-center">
        <div className="flex items-start gap-4">
          <Avatar user={user} size="lg" cacheBust={avatarBust} />
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-bold text-white">{user.full_name}</h1>
              <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-300">@{user.username}</span>
              {user.is_banned && (
                <span className="rounded bg-red-500/20 px-2 py-0.5 text-xs text-red-300">Banned</span>
              )}
            </div>
            <p className="mt-1 text-sm text-slate-400">
              {user.institute || "Independent"} {user.country ? `• ${user.country}` : ""}
            </p>
            {user.bio && <p className="mt-2 max-w-xl text-sm text-slate-300">{user.bio}</p>}
            <div className="mt-3 flex flex-wrap gap-2 text-xs">
              <span className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-300">
                CF: {user.cf_handle ? <strong className="text-sky-400">{user.cf_handle}</strong> : "Not linked"}
              </span>
              <span className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-300">
                LC: {user.lc_username ? <strong className="text-sky-400">{user.lc_username}</strong> : "Not linked"}
              </span>
              <span className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-300">
                Duel Elo: <strong className="text-sky-400">{duel_stats.rating}</strong>
              </span>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {is_own_profile ? (
            <>
              <label className="cursor-pointer rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-sky-400">
                Upload Photo
                <input type="file" accept="image/png,image/jpeg,image/webp" className="hidden" onChange={handleAvatarUpload} />
              </label>
              {user.has_avatar && (
                <button
                  onClick={handleAvatarRemove}
                  className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-400 hover:text-white"
                >
                  Remove Photo
                </button>
              )}
            </>
          ) : (
            <>
              <button
                onClick={() => setChallengeOpen((o) => !o)}
                className="rounded-lg bg-sky-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-sky-400"
              >
                Challenge
              </button>
              <button
                onClick={() => setReportOpen((o) => !o)}
                className="rounded-lg border border-red-500/40 px-3 py-1.5 text-xs text-red-300 hover:bg-red-500/10"
              >
                Report User
              </button>
            </>
          )}
        </div>
      </div>

      {challengeOpen && !is_own_profile && (
        <RoomForm
          mode="DUEL"
          initialInvitedUsername={user.username}
          onSuccess={(r) => navigate(`/room/${r.code}`)}
          onCancel={() => setChallengeOpen(false)}
        />
      )}

      {/* Report user form */}
      {reportOpen && !is_own_profile && (
        <form onSubmit={handleReportSubmit} className="rounded-xl border border-red-500/30 bg-slate-900/70 p-4 space-y-3">
          <h3 className="text-sm font-semibold text-red-300">Report @{user.username}</h3>
          <textarea
            required
            minLength={5}
            maxLength={500}
            value={reportReason}
            onChange={(e) => setReportReason(e.target.value)}
            placeholder="Describe the issue (e.g. suspected cheating in duel #12)..."
            className="w-full rounded-lg border border-slate-700 bg-slate-950 p-2.5 text-sm text-slate-100 focus:border-sky-400 focus:outline-none"
          />
          <div className="flex gap-2">
            <button type="submit" className="rounded-lg bg-red-600 px-3.5 py-1.5 text-xs font-semibold text-white">
              Submit Report
            </button>
            <button
              type="button"
              onClick={() => setReportOpen(false)}
              className="rounded-lg border border-slate-700 px-3.5 py-1.5 text-xs text-slate-300"
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {/* Own profile: Codeforces & LeetCode handle verification cards */}
      {is_own_profile && (
        <div className="grid gap-5 md:grid-cols-2">
          <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-white">Link Codeforces Handle</h2>
                <p className="text-xs text-slate-400">
                  Submit a COMPILATION_ERROR to an assigned easy problem within 3 minutes.
                </p>
              </div>
              {user.cf_handle && (
                <button
                  onClick={handleUnlinkCf}
                  className="rounded-lg border border-red-500/40 px-3 py-1.5 text-xs text-red-300 hover:bg-red-500/10"
                >
                  Unlink ({user.cf_handle})
                </button>
              )}
            </div>

            {!user.cf_handle && (
              <div className="mt-4 space-y-4">
                <form onSubmit={handleStartCfVerify} className="flex flex-wrap gap-2">
                  <input
                    type="text"
                    required
                    value={cfInput}
                    onChange={(e) => setCfInput(e.target.value)}
                    placeholder="Codeforces handle"
                    className="flex-1 min-w-[180px] rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-slate-100 focus:border-sky-400 focus:outline-none"
                  />
                  <button
                    type="submit"
                    disabled={cfBusy}
                    className="rounded-lg bg-sky-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
                  >
                    {cfBusy ? "Checking..." : "Start"}
                  </button>
                </form>

                {cfChallenge && (
                  <div className="rounded-xl border border-sky-500/40 bg-sky-500/10 p-4 text-sm">
                    <p className="font-semibold text-sky-300">{cfChallenge.instructions}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-slate-300">
                      <a
                        href={cfChallenge.problem.url}
                        target="_blank"
                        rel="noreferrer"
                        className="rounded bg-slate-900 px-2.5 py-1 font-medium text-sky-400 hover:underline"
                      >
                        Open {cfChallenge.problem.contest_id}
                        {cfChallenge.problem.index}: {cfChallenge.problem.name} ↗
                      </a>
                      <span>Expires {formatIST(cfChallenge.expires_at)}</span>
                    </div>
                    <button
                      onClick={handleCheckCfVerify}
                      disabled={cfBusy}
                      className="mt-3 rounded-lg bg-sky-500 px-4 py-1.5 text-xs font-semibold text-slate-950 hover:bg-sky-400"
                    >
                      {cfBusy ? "Verifying..." : "Verify Submission"}
                    </button>
                  </div>
                )}
              </div>
            )}
          </section>

          <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-white">Link LeetCode Username</h2>
                <p className="text-xs text-slate-400">
                  Paste a random verification code into your LeetCode profile Summary/About.
                </p>
              </div>
              {user.lc_username && (
                <button
                  onClick={handleUnlinkLc}
                  className="rounded-lg border border-red-500/40 px-3 py-1.5 text-xs text-red-300 hover:bg-red-500/10"
                >
                  Unlink ({user.lc_username})
                </button>
              )}
            </div>

            {!user.lc_username && (
              <div className="mt-4 space-y-4">
                <form onSubmit={handleStartLcVerify} className="flex flex-wrap gap-2">
                  <input
                    type="text"
                    required
                    value={lcInput}
                    onChange={(e) => setLcInput(e.target.value)}
                    placeholder="LeetCode username"
                    className="flex-1 min-w-[180px] rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-slate-100 focus:border-sky-400 focus:outline-none"
                  />
                  <button
                    type="submit"
                    disabled={lcBusy}
                    className="rounded-lg bg-sky-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
                  >
                    {lcBusy ? "Checking..." : "Start"}
                  </button>
                </form>

                {lcChallenge && (
                  <div className="rounded-xl border border-sky-500/40 bg-sky-500/10 p-4 text-sm">
                    <p className="font-semibold text-sky-300">{lcChallenge.instructions}</p>
                    <p className="mt-2 rounded bg-slate-950 px-3 py-1.5 font-mono text-xs text-white">
                      {lcChallenge.token}
                    </p>
                    <button
                      onClick={handleCheckLcVerify}
                      disabled={lcBusy}
                      className="mt-3 rounded-lg bg-sky-500 px-4 py-1.5 text-xs font-semibold text-slate-950 hover:bg-sky-400"
                    >
                      {lcBusy ? "Verifying..." : "Verify Bio Token"}
                    </button>
                  </div>
                )}
              </div>
            )}
          </section>
        </div>
      )}

      {/* Codeforces stats */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-white">Codeforces Stats</h2>
            {codeforces?.fetched_at && (
              <p className="text-xs text-slate-400">Last synced: {formatIST(codeforces.fetched_at)}</p>
            )}
          </div>
          {user.cf_handle && (
            <button
              onClick={handleRefreshCf}
              className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-sky-400"
            >
              Refresh CF Stats
            </button>
          )}
        </div>

        {cf_error && (
          <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-300">
            Could not refresh live Codeforces data ({cf_error}). Showing cached stats if available.
          </div>
        )}

        {!user.cf_handle ? (
          <p className="text-sm text-slate-400">No Codeforces handle linked yet.</p>
        ) : !codeforces ? (
          <p className="text-sm text-slate-400">Codeforces stats unavailable right now.</p>
        ) : (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs text-slate-400">Current Rating</p>
                <p className={`mt-1 text-2xl font-bold ${getCfRankColor(codeforces.rank)}`}>
                  {codeforces.rating ?? "Unrated"}
                </p>
                <p className={`text-xs capitalize ${getCfRankColor(codeforces.rank)}`}>
                  {codeforces.rank || "unrated"}
                </p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs text-slate-400">Max Rating</p>
                <p className={`mt-1 text-2xl font-bold ${getCfRankColor(codeforces.max_rank)}`}>
                  {codeforces.max_rating ?? "—"}
                </p>
                <p className={`text-xs capitalize ${getCfRankColor(codeforces.max_rank)}`}>
                  {codeforces.max_rank || "—"}
                </p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs text-slate-400">Unique Solved</p>
                <p className="mt-1 text-2xl font-bold text-white">{codeforces.unique_solved_count}</p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs text-slate-400">Handle</p>
                <a
                  href={`https://codeforces.com/profile/${codeforces.handle}`}
                  target="_blank"
                  rel="noreferrer"
                  className="mt-1 inline-block text-lg font-bold text-sky-400 hover:underline"
                >
                  {codeforces.handle} ↗
                </a>
              </div>
            </div>

            <RatingGraph points={cfRatingPoints} title="Codeforces Rating Graph" emptyText="No rated contests yet." />

            <div className="grid gap-5 md:grid-cols-2">
              {/* Solved by rating bucket */}
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <h3 className="mb-3 text-sm font-semibold text-white">Solved by Problem Rating</h3>
                {bucketEntries.length === 0 ? (
                  <p className="text-xs text-slate-500">No solved problems yet.</p>
                ) : (
                  <div className="space-y-1.5">
                    {bucketEntries.map(([bucket, count]) => (
                      <div key={bucket} className="flex items-center gap-2 text-xs">
                        <span className="w-14 text-slate-400">{bucket}</span>
                        <div className="h-2.5 flex-1 rounded-full bg-slate-800">
                          <div
                            className="h-2.5 rounded-full bg-sky-400"
                            style={{ width: `${Math.round((count / maxBucketVal) * 100)}%` }}
                          />
                        </div>
                        <span className="w-8 text-right font-mono text-slate-300">{count}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Top tags + recent accepted */}
              <div className="space-y-4">
                <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                  <h3 className="mb-2 text-sm font-semibold text-white">Top Tags</h3>
                  <div className="flex flex-wrap gap-1.5">
                    {(codeforces.top_tags || []).length === 0 ? (
                      <p className="text-xs text-slate-500">No tags yet.</p>
                    ) : (
                      codeforces.top_tags.map((t) => (
                        <span
                          key={t.tag}
                          className="rounded-md border border-slate-700 bg-slate-900 px-2 py-0.5 text-xs text-slate-300"
                        >
                          {t.tag} <span className="text-sky-400">({t.count})</span>
                        </span>
                      ))
                    )}
                  </div>
                </div>

                <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                  <h3 className="mb-2 text-sm font-semibold text-white">Recent Accepted</h3>
                  {(codeforces.recent_accepted || []).length === 0 ? (
                    <p className="text-xs text-slate-500">No recent accepted submissions.</p>
                  ) : (
                    <ul className="space-y-1.5 text-xs">
                      {codeforces.recent_accepted.slice(0, 6).map((p, idx) => (
                        <li key={idx} className="flex items-center justify-between gap-2">
                          <a
                            href={p.url}
                            target="_blank"
                            rel="noreferrer"
                            className="truncate text-sky-400 hover:underline"
                          >
                            {p.contestId ? `${p.contestId}${p.index}` : `${p.problemsetName || "CF"} #${p.index}`}. {p.name}
                          </a>
                          <span className="shrink-0 text-slate-400">{p.rating || "—"}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </div>
          </>
        )}
      </section>

      {/* LeetCode stats */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-white">LeetCode Stats</h2>
            {leetcode?.fetched_at && (
              <p className="text-xs text-slate-400">Last synced: {formatIST(leetcode.fetched_at)}</p>
            )}
          </div>
          {user.lc_username && (
            <button
              onClick={handleRefreshLc}
              className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-sky-400"
            >
              Refresh LC Stats
            </button>
          )}
        </div>

        {lc_error && (
          <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-300">
            LeetCode data unavailable right now. Showing last cached values if present.
          </div>
        )}

        {!user.lc_username ? (
          <p className="text-sm text-slate-400">No LeetCode username linked yet.</p>
        ) : !leetcode ? (
          <p className="text-sm text-slate-400">LeetCode data unavailable.</p>
        ) : (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs text-slate-400">Total Solved</p>
                <p className="mt-1 text-2xl font-bold text-white">{leetcode.total_solved}</p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs text-emerald-400">Easy</p>
                <p className="mt-1 text-2xl font-bold text-emerald-300">{leetcode.easy_solved}</p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs text-amber-400">Medium</p>
                <p className="mt-1 text-2xl font-bold text-amber-300">{leetcode.medium_solved}</p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs text-red-400">Hard</p>
                <p className="mt-1 text-2xl font-bold text-red-300">{leetcode.hard_solved}</p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs text-slate-400">Contest Rating</p>
                <p className="mt-1 text-2xl font-bold text-sky-400">
                  {leetcode.contest_rating ? Math.round(leetcode.contest_rating) : "—"}
                </p>
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
              <h3 className="mb-2 text-sm font-semibold text-white">Recent Accepted Submissions</h3>
              {(leetcode.recent_accepted || []).length === 0 ? (
                <p className="text-xs text-slate-500">No recent public accepted submissions.</p>
              ) : (
                <ul className="space-y-1.5 text-xs">
                  {leetcode.recent_accepted.slice(0, 8).map((item, idx) => (
                    <li key={idx} className="flex items-center justify-between gap-2">
                      <a href={item.url} target="_blank" rel="noreferrer" className="truncate text-sky-400 hover:underline">
                        {item.title}
                      </a>
                      <span className="shrink-0 text-slate-500">
                        {item.timestamp ? formatIST(new Date(item.timestamp * 1000).toISOString()) : ""}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </>
        )}
      </section>

      {/* Duel stats + Head-to-Head + Badges */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold text-white">Duel Stats & History</h2>
          {!is_own_profile && (
            <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-3 py-1.5 text-xs text-sky-300">
              Head-to-Head vs You: {head_to_head.viewer_wins}W - {head_to_head.target_wins}L - {head_to_head.draws}D
            </div>
          )}
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <p className="text-xs text-slate-400">Duel Rating</p>
            <p className="mt-1 text-2xl font-bold text-sky-400">{duel_stats.rating}</p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <p className="text-xs text-slate-400">W / L / D</p>
            <p className="mt-1 text-xl font-bold text-white">
              {duel_stats.wins} / {duel_stats.losses} / {duel_stats.draws}
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <p className="text-xs text-slate-400">Win Rate</p>
            <p className="mt-1 text-2xl font-bold text-white">{duel_stats.win_rate}%</p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <p className="text-xs text-slate-400">Current Streak</p>
            <p className="mt-1 text-2xl font-bold text-white">{duel_stats.current_streak}</p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <p className="text-xs text-slate-400">Best Streak</p>
            <p className="mt-1 text-2xl font-bold text-white">{duel_stats.best_streak}</p>
          </div>
        </div>

        <RatingGraph points={duelRatingPoints} title="Duel Elo Graph" emptyText="Play a rated duel to plot Elo history." />

        {/* Platform breakdown */}
        <div className="grid gap-3 sm:grid-cols-3">
          {["codeforces", "leetcode", "mix"].map((plat) => {
            const st = duel_stats.by_platform?.[plat] || { played: 0, wins: 0, losses: 0, draws: 0 };
            return (
              <div key={plat} className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs">
                <p className="font-semibold uppercase text-slate-300">{plat}</p>
                <p className="mt-1 text-slate-400">
                  {st.played} played • {st.wins}W / {st.losses}L / {st.draws}D
                </p>
              </div>
            );
          })}
        </div>

        {/* Mode breakdown (Quick Match, Duel Room, Battle Room) */}
        <div className="grid gap-3 sm:grid-cols-3">
          {[
            { key: "quick_match", label: "Quick Match" },
            { key: "duel", label: "Duel Room" },
            { key: "battle", label: "Battle Room" },
          ].map(({ key, label }) => {
            const st = duel_stats.by_mode?.[key] || { played: 0, wins: 0, losses: 0, draws: 0 };
            return (
              <div key={key} className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs">
                <p className="font-semibold uppercase text-sky-400">{label}</p>
                <p className="mt-1 text-slate-400">
                  {st.played} played • {st.wins}W / {st.losses}L / {st.draws}D
                  {key === "battle" && st.best_finish ? ` • Best #${st.best_finish}` : ""}
                </p>
              </div>
            );
          })}
        </div>

        {/* Duel history filters */}
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={platformFilter}
            onChange={(e) => setPlatformFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-200"
          >
            <option value="all">All Platforms</option>
            <option value="codeforces">Codeforces</option>
            <option value="leetcode">LeetCode</option>
            <option value="mix">Mix</option>
          </select>
          <select
            value={resultFilter}
            onChange={(e) => setResultFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-200"
          >
            <option value="all">All Outcomes</option>
            <option value="win">Wins</option>
            <option value="loss">Losses</option>
            <option value="draw">Draws</option>
          </select>
        </div>

        {filteredHistory.length === 0 ? (
          <p className="text-xs text-slate-500">No completed duels matching these filters yet.</p>
        ) : (
          <div className="space-y-2 text-xs">
            {filteredHistory.map((d, idx) => (
              <Link
                key={idx}
                to={d.room_code ? `/room/${d.room_code}` : `/duels/${d.duel_id}`}
                className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 hover:border-sky-500/40"
              >
                <span>
                  {d.mode ? `[${d.mode.replace("_", " ")}] ` : ""}
                  {d.opponent_username?.includes("Battle") ? d.opponent_username : `vs @${d.opponent_username}`} ({d.platform})
                </span>
                <span className="font-semibold uppercase text-sky-400">
                  {d.mode === "BATTLE" && d.final_rank ? `#${d.final_rank}` : d.outcome}
                </span>
              </Link>
            ))}
          </div>
        )}

        {/* Badges */}
        <div>
          <h3 className="mb-2 text-sm font-semibold text-white">Badges ({badges.length})</h3>
          {badges.length === 0 ? (
            <p className="text-xs text-slate-500">No badges earned yet.</p>
          ) : (
          <div className="grid gap-2 sm:grid-cols-2 md:grid-cols-3">
            {badges.map((b) => (
              <div key={b.slug} className="rounded-lg border border-sky-500/30 bg-sky-500/10 p-3 text-xs">
                <p className="font-semibold text-sky-300">{b.name}</p>
                <p className="mt-0.5 text-slate-300">{b.description}</p>
                <p className="mt-1 text-[11px] text-slate-400">Earned: {formatIST(b.earned_at)}</p>
              </div>
            ))}
          </div>
          )}
        </div>
      </section>

      {/* SOLO PRACTICE & UPSOLVE LIST */}
      {practice && (
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold text-white">Solo Practice &amp; Upsolve List</h2>
            {is_own_profile && (
              <Link
                to="/arena"
                className="rounded-lg border border-sky-500/40 bg-sky-500/15 px-3 py-1.5 text-xs font-semibold text-sky-300 hover:bg-sky-500/25"
              >
                Start Solo Practice →
              </Link>
            )}
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 text-xs">
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <p className="text-slate-400">Practice Sessions</p>
              <p className="mt-0.5 text-lg font-bold text-white">{practice.total_sessions || 0}</p>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <p className="text-slate-400">Problems Solved</p>
              <p className="mt-0.5 text-lg font-bold text-sky-400">{practice.problems_solved || 0}</p>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <p className="text-slate-400">Practice Streak</p>
              <p className="mt-0.5 text-lg font-bold text-emerald-400">
                {practice.current_streak || 0}d{" "}
                <span className="text-xs font-normal text-slate-400">(best {practice.best_streak || 0}d)</span>
              </p>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <p className="text-slate-400">Pending Upsolves</p>
              <p className="mt-0.5 text-lg font-bold text-amber-300">
                {(practice.upsolve_list || []).filter((item) => !item.is_solved).length}
              </p>
            </div>
          </div>

          {(practice.personal_bests || []).length > 0 && (
            <div className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Personal Bests (Fastest Solve)
              </h3>
              <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-4 text-xs">
                {practice.personal_bests.map((pb) => (
                  <div
                    key={`${pb.platform}-${pb.bucket}`}
                    className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-amber-300">
                        {pb.platform === "codeforces" ? `CF ${pb.bucket}` : `LC ${pb.bucket}`}
                      </span>
                      <span className="font-mono font-bold text-white">{formatMmSs(pb.best_solve_seconds)}</span>
                    </div>
                    <p className="mt-1 truncate text-[11px] text-slate-400">{pb.problem_title}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {(practice.avg_solve_time_by_rating || []).length > 0 && (
            <div className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Average Solve Time by Codeforces Rating
              </h3>
              <div className="flex flex-wrap gap-2 text-xs">
                {practice.avg_solve_time_by_rating.map((row) => (
                  <span
                    key={row.rating}
                    className="rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-1.5 text-slate-200"
                  >
                    <span className="font-semibold text-sky-400">{row.rating}</span>: {formatMmSs(row.avg_seconds)}{" "}
                    <span className="text-slate-500">({row.solved_count})</span>
                  </span>
                ))}
              </div>
            </div>
          )}

          {(practice.history || []).length > 0 && (
            <div className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">Recent Practice Sessions</h3>
              <div className="space-y-2">
                {practice.history.map((s) => (
                  <div
                    key={s.room_code}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs"
                  >
                    <div className="flex items-center gap-2">
                      <span className="rounded bg-slate-800 px-2 py-0.5 uppercase text-slate-300">{s.platform}</span>
                      <span className="font-semibold text-white">
                        {s.solved_count}/{s.problem_count} solved
                      </span>
                      <span className="text-slate-400">
                        • {s.no_time_limit ? "No limit" : `${s.duration_minutes}m`}
                      </span>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="text-slate-500">{formatIST(s.created_at)}</span>
                      <Link to={`/room/${s.room_code}`} className="text-sky-400 hover:underline">
                        View →
                      </Link>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="space-y-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Upsolve List ({(practice.upsolve_list || []).length})
            </h3>
            {(practice.upsolve_list || []).length === 0 ? (
              <p className="text-xs text-slate-400">
                No problems in your Upsolve List yet. Unsolved problems from Solo Practice appear here automatically.
              </p>
            ) : (
              <div className="space-y-2">
                {practice.upsolve_list.map((item) => (
                  <div
                    key={item.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2.5 text-xs"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded bg-slate-800 px-2 py-0.5 uppercase text-slate-300">{item.platform}</span>
                      <a href={item.url} target="_blank" rel="noreferrer" className="font-medium text-sky-400 hover:underline">
                        {item.title} ↗
                      </a>
                      <span className="rounded bg-slate-900 px-2 py-0.5 text-slate-300">{item.difficulty_label}</span>
                      {(item.tags || []).slice(0, 3).map((tag) => (
                        <span key={tag} className="rounded bg-slate-900/90 px-2 py-0.5 text-[11px] text-slate-400">
                          {tag}
                        </span>
                      ))}
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="text-slate-500">Added {formatIST(item.added_at)}</span>
                      {item.is_solved ? (
                        <span className="rounded bg-emerald-500/15 px-2 py-0.5 font-semibold text-emerald-300">
                          Solved ✓
                        </span>
                      ) : (
                        <span className="rounded bg-amber-500/15 px-2 py-0.5 text-amber-300">Unsolved</span>
                      )}
                      {is_own_profile && (
                        <button
                          type="button"
                          onClick={() => removeUpsolveItem(item.id)}
                          className="rounded border border-slate-700 px-2 py-0.5 text-slate-400 hover:border-red-500/40 hover:text-red-300"
                        >
                          Remove
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
