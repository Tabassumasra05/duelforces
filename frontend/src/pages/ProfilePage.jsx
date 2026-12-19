// Public profile page (/u/:username): avatar, handle verification, CF & LC stats, duel history, badges, and Solo Practice.

import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  AlertCircle,
  AlertTriangle,
  Award,
  Code2,
  ExternalLink,
  Flag,
  Flame,
  RefreshCw,
  Swords,
  Target,
  Trash2,
  Trophy,
  Upload,
} from "lucide-react";
import { api } from "../api/client";
import Avatar from "../components/Avatar";
import RatingGraph from "../components/RatingGraph";
import RoomForm from "../components/RoomForm";
import Badge from "../components/ui/Badge";
import Button, { buttonClass } from "../components/ui/Button";
import Card from "../components/ui/Card";
import EmptyState from "../components/ui/EmptyState";
import { ProfileSkeleton } from "../components/ui/Skeleton";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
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
  const { refreshMe } = useAuth();
  const toast = useToast();

  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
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
    if (file.size > 1024 * 1024) {
      toast.error("Image must be 1 MB or smaller.");
      return;
    }
    const form = new FormData();
    form.append("file", file);
    try {
      await api.post("/api/users/me/avatar", form);
      setAvatarBust((b) => b + 1);
      await loadProfile();
      await refreshMe();
      toast.success("Profile picture updated.");
    } catch (err) {
      toast.error(err.message);
    }
  };

  const handleAvatarRemove = async () => {
    try {
      await api.del("/api/users/me/avatar");
      setAvatarBust((b) => b + 1);
      await loadProfile();
      await refreshMe();
      toast.info("Reverted to Codeforces avatar / initials.");
    } catch (err) {
      toast.error(err.message);
    }
  };

  const handleStartCfVerify = async (e) => {
    e.preventDefault();
    setCfBusy(true);
    try {
      const res = await api.post("/api/codeforces/verify/start", { handle: cfInput });
      setCfChallenge(res);
    } catch (err) {
      toast.error(err.message);
    } finally {
      setCfBusy(false);
    }
  };

  const handleCheckCfVerify = async () => {
    setCfBusy(true);
    try {
      const res = await api.post("/api/codeforces/verify/check");
      setCfChallenge(null);
      setCfInput("");
      toast.success(res.message);
      await loadProfile();
      await refreshMe();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setCfBusy(false);
    }
  };

  const handleUnlinkCf = async () => {
    if (!window.confirm("Unlink your Codeforces handle?")) return;
    try {
      const res = await api.del("/api/codeforces/unlink");
      toast.info(res.message);
      await loadProfile();
      await refreshMe();
    } catch (err) {
      toast.error(err.message);
    }
  };

  const handleRefreshCf = async () => {
    try {
      const res = await api.post(`/api/codeforces/refresh/${username}`);
      toast.success(res.message);
      await loadProfile();
    } catch (err) {
      toast.error(err.message);
    }
  };

  const handleStartLcVerify = async (e) => {
    e.preventDefault();
    setLcBusy(true);
    try {
      const res = await api.post("/api/leetcode/verify/start", { username: lcInput });
      setLcChallenge(res);
    } catch (err) {
      toast.error(err.message);
    } finally {
      setLcBusy(false);
    }
  };

  const handleCheckLcVerify = async () => {
    setLcBusy(true);
    try {
      const res = await api.post("/api/leetcode/verify/check");
      setLcChallenge(null);
      setLcInput("");
      toast.success(res.message);
      await loadProfile();
      await refreshMe();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setLcBusy(false);
    }
  };

  const handleUnlinkLc = async () => {
    if (!window.confirm("Unlink your LeetCode username?")) return;
    try {
      const res = await api.del("/api/leetcode/unlink");
      toast.info(res.message);
      await loadProfile();
      await refreshMe();
    } catch (err) {
      toast.error(err.message);
    }
  };

  const handleRefreshLc = async () => {
    try {
      const res = await api.post(`/api/leetcode/refresh/${username}`);
      toast.success(res.message);
      await loadProfile();
    } catch (err) {
      toast.error(err.message);
    }
  };

  const handleReportSubmit = async (e) => {
    e.preventDefault();
    try {
      const res = await api.post(`/api/users/${username}/report`, { reason: reportReason });
      toast.success(res.message);
      setReportReason("");
      setReportOpen(false);
    } catch (err) {
      toast.error(err.message);
    }
  };

  if (loading) {
    return <ProfileSkeleton />;
  }

  if (error || !profile) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-12">
        <Card variant="danger" className="flex items-center gap-3 text-sm text-red-300">
          <AlertCircle className="h-5 w-5 shrink-0" aria-hidden="true" />
          <span>{error || "User not found."}</span>
        </Card>
      </div>
    );
  }

  const { user, is_own_profile, codeforces, cf_error, leetcode, lc_error, duel_stats, head_to_head, badges, practice } =
    profile;

  const removeUpsolveItem = async (itemId) => {
    try {
      await api.del(`/api/rooms/upsolve/${itemId}`);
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
      toast.info("Removed from Upsolve List.");
    } catch (err) {
      toast.error(err.message || "Could not remove upsolve item.");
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
      {/* Header card */}
      <Card className="flex flex-col justify-between gap-6 md:flex-row md:items-center">
        <div className="flex items-start gap-4">
          <Avatar user={user} size="lg" cacheBust={avatarBust} />
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-bold text-white">{user.full_name}</h1>
              <Badge tone="neutral">@{user.username}</Badge>
              {user.is_banned && <Badge tone="danger">Banned</Badge>}
            </div>
            <p className="mt-1 text-sm text-slate-400">
              {user.institute || "Independent"} {user.country ? `• ${user.country}` : ""}
            </p>
            {user.bio && <p className="mt-2 max-w-xl text-sm leading-relaxed text-slate-300">{user.bio}</p>}
            <div className="mt-3 flex flex-wrap gap-2 text-xs">
              <Badge tone="neutral">
                CF: {user.cf_handle ? <strong className="text-sky-400">{user.cf_handle}</strong> : "Not linked"}
              </Badge>
              <Badge tone="neutral">
                LC: {user.lc_username ? <strong className="text-sky-400">{user.lc_username}</strong> : "Not linked"}
              </Badge>
              <Badge tone="sky">Duel Elo: {duel_stats.rating}</Badge>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {is_own_profile ? (
            <>
              <label className={`cursor-pointer ${buttonClass("secondary", "sm")}`}>
                <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                Upload Photo
                <input type="file" accept="image/png,image/jpeg,image/webp" className="hidden" onChange={handleAvatarUpload} />
              </label>
              {user.has_avatar && (
                <Button variant="secondary" size="sm" onClick={handleAvatarRemove}>
                  Remove Photo
                </Button>
              )}
            </>
          ) : (
            <>
              <Button variant="primary" size="sm" onClick={() => setChallengeOpen((o) => !o)}>
                <Swords className="h-3.5 w-3.5" aria-hidden="true" />
                Challenge
              </Button>
              <Button variant="dangerOutline" size="sm" onClick={() => setReportOpen((o) => !o)}>
                <Flag className="h-3.5 w-3.5" aria-hidden="true" />
                Report User
              </Button>
            </>
          )}
        </div>
      </Card>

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
        <Card as="form" variant="danger" onSubmit={handleReportSubmit} className="space-y-3">
          <h3 className="text-sm font-semibold text-red-300">Report @{user.username}</h3>
          <textarea
            required
            minLength={5}
            maxLength={500}
            value={reportReason}
            onChange={(e) => setReportReason(e.target.value)}
            placeholder="Describe the issue..."
            className="w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-sm text-slate-100 focus:border-sky-400 focus:outline-none"
          />
          <div className="flex gap-2">
            <Button type="submit" variant="danger" size="sm">
              Submit Report
            </Button>
            <Button variant="secondary" size="sm" onClick={() => setReportOpen(false)}>
              Cancel
            </Button>
          </div>
        </Card>
      )}

      {/* Own profile: Codeforces & LeetCode handle verification cards */}
      {is_own_profile && (
        <div className="grid gap-5 md:grid-cols-2">
          <Card className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-white">Link Codeforces Handle</h2>
                <p className="text-xs text-slate-400">
                  Submit a COMPILATION_ERROR to an assigned easy problem within 3 minutes.
                </p>
              </div>
              {user.cf_handle && (
                <Button variant="dangerOutline" size="xs" onClick={handleUnlinkCf}>
                  Unlink ({user.cf_handle})
                </Button>
              )}
            </div>

            {!user.cf_handle && (
              <div className="space-y-4">
                <form onSubmit={handleStartCfVerify} className="flex flex-wrap gap-2">
                  <input
                    type="text"
                    required
                    value={cfInput}
                    onChange={(e) => setCfInput(e.target.value)}
                    placeholder="Codeforces handle"
                    className="min-w-[180px] flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-slate-100 focus:border-sky-400 focus:outline-none"
                  />
                  <Button type="submit" variant="primary" disabled={cfBusy}>
                    {cfBusy ? "Checking..." : "Start"}
                  </Button>
                </form>

                {cfChallenge && (
                  <Card variant="accent" padding="sm" className="space-y-3 text-sm">
                    <p className="font-semibold text-sky-300">{cfChallenge.instructions}</p>
                    <div className="flex flex-wrap items-center gap-3 text-xs text-slate-300">
                      <a
                        href={cfChallenge.problem.url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-2.5 py-1 font-medium text-sky-400 hover:underline"
                      >
                        Open {cfChallenge.problem.contest_id}
                        {cfChallenge.problem.index}: {cfChallenge.problem.name}
                        <ExternalLink className="h-3 w-3" aria-hidden="true" />
                      </a>
                      <span>Expires {formatIST(cfChallenge.expires_at)}</span>
                    </div>
                    <Button variant="primary" size="sm" onClick={handleCheckCfVerify} disabled={cfBusy}>
                      {cfBusy ? "Verifying..." : "Verify Submission"}
                    </Button>
                  </Card>
                )}
              </div>
            )}
          </Card>

          <Card className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-white">Link LeetCode Username</h2>
                <p className="text-xs text-slate-400">
                  Paste a random verification code into your LeetCode profile Summary/About.
                </p>
              </div>
              {user.lc_username && (
                <Button variant="dangerOutline" size="xs" onClick={handleUnlinkLc}>
                  Unlink ({user.lc_username})
                </Button>
              )}
            </div>

            {!user.lc_username && (
              <div className="space-y-4">
                <form onSubmit={handleStartLcVerify} className="flex flex-wrap gap-2">
                  <input
                    type="text"
                    required
                    value={lcInput}
                    onChange={(e) => setLcInput(e.target.value)}
                    placeholder="LeetCode username"
                    className="min-w-[180px] flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-slate-100 focus:border-sky-400 focus:outline-none"
                  />
                  <Button type="submit" variant="primary" disabled={lcBusy}>
                    {lcBusy ? "Checking..." : "Start"}
                  </Button>
                </form>

                {lcChallenge && (
                  <Card variant="accent" padding="sm" className="space-y-3 text-sm">
                    <p className="font-semibold text-sky-300">{lcChallenge.instructions}</p>
                    <p className="rounded-lg bg-slate-950 px-3 py-1.5 font-mono text-xs text-white">
                      {lcChallenge.token}
                    </p>
                    <Button variant="primary" size="sm" onClick={handleCheckLcVerify} disabled={lcBusy}>
                      {lcBusy ? "Verifying..." : "Verify Bio Token"}
                    </Button>
                  </Card>
                )}
              </div>
            )}
          </Card>
        </div>
      )}

      {/* Codeforces stats */}
      <Card className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
              <Code2 className="h-5 w-5 text-sky-400" aria-hidden="true" />
              Codeforces Stats
            </h2>
            {codeforces?.fetched_at && (
              <p className="text-xs text-slate-400">Last synced: {formatIST(codeforces.fetched_at)}</p>
            )}
          </div>
          {user.cf_handle && (
            <Button variant="secondary" size="sm" onClick={handleRefreshCf}>
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Refresh CF Stats
            </Button>
          )}
        </div>

        {cf_error && (
          <div className="flex items-center gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-300">
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>Could not refresh live Codeforces data ({cf_error}). Showing cached stats if available.</span>
          </div>
        )}

        {!user.cf_handle ? (
          <EmptyState icon={Code2} title="No Codeforces handle linked yet" />
        ) : !codeforces ? (
          <p className="text-sm text-slate-400">Codeforces stats unavailable right now.</p>
        ) : (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs text-slate-400">Current Rating</p>
                <p className={`mt-1 text-2xl font-bold tabular-nums ${getCfRankColor(codeforces.rank)}`}>
                  {codeforces.rating ?? "Unrated"}
                </p>
                <p className={`text-xs capitalize ${getCfRankColor(codeforces.rank)}`}>{codeforces.rank || "unrated"}</p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs text-slate-400">Max Rating</p>
                <p className={`mt-1 text-2xl font-bold tabular-nums ${getCfRankColor(codeforces.max_rank)}`}>
                  {codeforces.max_rating ?? "—"}
                </p>
                <p className={`text-xs capitalize ${getCfRankColor(codeforces.max_rank)}`}>{codeforces.max_rank || "—"}</p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs text-slate-400">Unique Solved</p>
                <p className="mt-1 text-2xl font-bold tabular-nums text-white">{codeforces.unique_solved_count}</p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs text-slate-400">Handle</p>
                <a
                  href={`https://codeforces.com/profile/${codeforces.handle}`}
                  target="_blank"
                  rel="noreferrer"
                  className="mt-1 inline-flex items-center gap-1 text-lg font-bold text-sky-400 hover:underline"
                >
                  <span>{codeforces.handle}</span>
                  <ExternalLink className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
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
                        <span className="w-8 text-right font-mono tabular-nums text-slate-300">{count}</span>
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
                        <Badge key={t.tag} tone="neutral">
                          {t.tag} <span className="text-sky-400">({t.count})</span>
                        </Badge>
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
                          <a href={p.url} target="_blank" rel="noreferrer" className="truncate text-sky-400 hover:underline">
                            {p.contestId ? `${p.contestId}${p.index}` : `${p.problemsetName || "CF"} #${p.index}`}. {p.name}
                          </a>
                          <span className="shrink-0 tabular-nums text-slate-400">{p.rating || "—"}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </div>
          </>
        )}
      </Card>

      {/* LeetCode stats */}
      <Card className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
              <Code2 className="h-5 w-5 text-sky-400" aria-hidden="true" />
              LeetCode Stats
            </h2>
            {leetcode?.fetched_at && (
              <p className="text-xs text-slate-400">Last synced: {formatIST(leetcode.fetched_at)}</p>
            )}
          </div>
          {user.lc_username && (
            <Button variant="secondary" size="sm" onClick={handleRefreshLc}>
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Refresh LC Stats
            </Button>
          )}
        </div>

        {lc_error && (
          <div className="flex items-center gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-300">
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>LeetCode data unavailable right now. Showing last cached values if present.</span>
          </div>
        )}

        {!user.lc_username ? (
          <EmptyState icon={Code2} title="No LeetCode username linked yet" />
        ) : !leetcode ? (
          <p className="text-sm text-slate-400">LeetCode data unavailable.</p>
        ) : (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs text-slate-400">Total Solved</p>
                <p className="mt-1 text-2xl font-bold tabular-nums text-white">{leetcode.total_solved}</p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs text-emerald-400">Easy</p>
                <p className="mt-1 text-2xl font-bold tabular-nums text-emerald-300">{leetcode.easy_solved}</p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs text-amber-400">Medium</p>
                <p className="mt-1 text-2xl font-bold tabular-nums text-amber-300">{leetcode.medium_solved}</p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs text-red-400">Hard</p>
                <p className="mt-1 text-2xl font-bold tabular-nums text-red-300">{leetcode.hard_solved}</p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs text-slate-400">Contest Rating</p>
                <p className="mt-1 text-2xl font-bold tabular-nums text-sky-400">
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
      </Card>

      {/* Duel stats + Head-to-Head + Badges */}
      <Card className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
            <Swords className="h-5 w-5 text-sky-400" aria-hidden="true" />
            Duel Stats &amp; History
          </h2>
          {!is_own_profile && (
            <Badge tone="sky" className="px-3 py-1">
              Head-to-Head vs You: {head_to_head.viewer_wins}W - {head_to_head.target_wins}L - {head_to_head.draws}D
            </Badge>
          )}
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <p className="text-xs text-slate-400">Duel Rating</p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-sky-400">{duel_stats.rating}</p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <p className="text-xs text-slate-400">W / L / D</p>
            <p className="mt-1 text-xl font-bold tabular-nums text-white">
              {duel_stats.wins} / {duel_stats.losses} / {duel_stats.draws}
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <p className="text-xs text-slate-400">Win Rate</p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-white">{duel_stats.win_rate}%</p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <p className="text-xs text-slate-400">Current Streak</p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-white">{duel_stats.current_streak}</p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <p className="text-xs text-slate-400">Best Streak</p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-white">{duel_stats.best_streak}</p>
          </div>
        </div>

        <RatingGraph points={duelRatingPoints} title="Duel Elo Graph" emptyText="Play a rated duel to plot Elo history." />

        {/* Platform breakdown */}
        <div className="grid gap-3 sm:grid-cols-3">
          {["codeforces", "leetcode", "mix"].map((plat) => {
            const st = duel_stats.by_platform?.[plat] || { played: 0, wins: 0, losses: 0, draws: 0 };
            return (
              <div key={plat} className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 text-xs">
                <p className="font-semibold uppercase text-slate-300">{plat}</p>
                <p className="mt-1 text-slate-400">
                  {st.played} played • {st.wins}W / {st.losses}L / {st.draws}D
                </p>
              </div>
            );
          })}
        </div>

        {/* Mode breakdown across all 4 game modes */}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { key: "quick_match", label: "Quick Match" },
            { key: "duel", label: "Duel Room" },
            { key: "battle", label: "Battle Room" },
          ].map(({ key, label }) => {
            const st = duel_stats.by_mode?.[key] || { played: 0, wins: 0, losses: 0, draws: 0 };
            return (
              <div key={key} className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 text-xs">
                <p className="font-semibold uppercase text-sky-400">{label}</p>
                <p className="mt-1 text-slate-400">
                  {st.played} played • {st.wins}W / {st.losses}L / {st.draws}D
                  {key === "battle" && st.best_finish ? ` • Best #${st.best_finish}` : ""}
                </p>
              </div>
            );
          })}
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 text-xs">
            <p className="font-semibold uppercase text-sky-400">Solo Practice</p>
            <p className="mt-1 text-slate-400">
              {practice?.total_sessions || 0} sessions • {practice?.problems_solved || 0} solved • Unrated
            </p>
          </div>
        </div>

        {/* Duel history filters */}
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={platformFilter}
            onChange={(e) => setPlatformFilter(e.target.value)}
            className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-200 focus:border-sky-400 focus:outline-none"
          >
            <option value="all">All Platforms</option>
            <option value="codeforces">Codeforces</option>
            <option value="leetcode">LeetCode</option>
            <option value="mix">Mix</option>
          </select>
          <select
            value={resultFilter}
            onChange={(e) => setResultFilter(e.target.value)}
            className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-200 focus:border-sky-400 focus:outline-none"
          >
            <option value="all">All Outcomes</option>
            <option value="win">Wins</option>
            <option value="loss">Losses</option>
            <option value="draw">Draws</option>
          </select>
        </div>

        {filteredHistory.length === 0 ? (
          <EmptyState
            icon={Swords}
            title="No duels yet"
            description="No completed duels match your selected filters."
            action={
              is_own_profile && (
                <Link to="/arena" className={buttonClass("soft", "sm")}>
                  Start a Quick Match
                </Link>
              )
            }
          />
        ) : (
          <div className="space-y-2">
            {filteredHistory.map((d) => (
              <Link
                key={d.room_code ? `room-${d.room_code}` : d.duel_id}
                to={d.room_code ? `/room/${d.room_code}` : `/duels/${d.duel_id}`}
                className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-950/60 px-4 py-3 text-xs transition duration-150 hover:border-sky-500/40"
              >
                <span className="text-slate-200">
                  {d.mode ? `[${d.mode.replace("_", " ")}] ` : ""}
                  {d.opponent_username?.includes("Battle") ? d.opponent_username : `vs @${d.opponent_username}`} ({d.platform})
                </span>
                <Badge
                  tone={
                    d.outcome === "win"
                      ? "solved"
                      : d.outcome === "loss"
                      ? "danger"
                      : d.outcome === "draw"
                      ? "sky"
                      : "neutral"
                  }
                  className="uppercase"
                >
                  {d.mode === "BATTLE" && d.final_rank ? `#${d.final_rank}` : d.outcome}
                </Badge>
              </Link>
            ))}
          </div>
        )}

        {/* Badges */}
        <div>
          <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
            <Award className="h-4 w-4 text-sky-400" aria-hidden="true" />
            Badges ({badges.length})
          </h3>
          {badges.length === 0 ? (
            <p className="text-xs text-slate-500">No badges earned yet.</p>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2 md:grid-cols-3">
              {badges.map((b) => (
                <div key={b.slug} className="rounded-xl border border-sky-500/30 bg-sky-500/10 p-3.5 text-xs">
                  <p className="font-semibold text-sky-300">{b.name}</p>
                  <p className="mt-0.5 leading-relaxed text-slate-300">{b.description}</p>
                  <p className="mt-1.5 text-[11px] text-slate-400">Earned: {formatIST(b.earned_at)}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </Card>

      {/* SOLO PRACTICE & UPSOLVE LIST */}
      {practice && (
        <Card className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
              <Target className="h-5 w-5 text-sky-400" aria-hidden="true" />
              Solo Practice &amp; Upsolve List
            </h2>
            {is_own_profile && (
              <Link to="/arena" className={buttonClass("soft", "sm")}>
                Start Solo Practice →
              </Link>
            )}
          </div>

          <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
              <p className="text-slate-400">Practice Sessions</p>
              <p className="mt-0.5 text-lg font-bold tabular-nums text-white">{practice.total_sessions || 0}</p>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
              <p className="text-slate-400">Problems Solved</p>
              <p className="mt-0.5 text-lg font-bold tabular-nums text-sky-400">{practice.problems_solved || 0}</p>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
              <p className="flex items-center gap-1 text-slate-400">
                <Flame className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                Practice Streak
              </p>
              <p className="mt-0.5 text-lg font-bold tabular-nums text-emerald-400">
                {practice.current_streak || 0}d{" "}
                <span className="text-xs font-normal text-slate-400">(best {practice.best_streak || 0}d)</span>
              </p>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
              <p className="text-slate-400">Pending Upsolves</p>
              <p className="mt-0.5 text-lg font-bold tabular-nums text-amber-300">
                {(practice.upsolve_list || []).filter((item) => !item.is_solved).length}
              </p>
            </div>
          </div>

          {(practice.personal_bests || []).length > 0 && (
            <div className="space-y-2">
              <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <Trophy className="h-3.5 w-3.5 text-amber-300" aria-hidden="true" />
                Personal Bests (Fastest Solve)
              </h3>
              <div className="grid gap-2.5 text-xs sm:grid-cols-3 lg:grid-cols-4">
                {practice.personal_bests.map((pb) => (
                  <div
                    key={`${pb.platform}-${pb.bucket}`}
                    className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-amber-300">
                        {pb.platform === "codeforces" ? `CF ${pb.bucket}` : `LC ${pb.bucket}`}
                      </span>
                      <span className="font-mono font-bold tabular-nums text-white">
                        {formatMmSs(pb.best_solve_seconds)}
                      </span>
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
                  <Badge key={row.rating} tone="neutral" className="px-3 py-1">
                    <span className="text-sky-400">{row.rating}</span>:{" "}
                    <span className="font-mono">{formatMmSs(row.avg_seconds)}</span>{" "}
                    <span className="text-slate-500">({row.solved_count})</span>
                  </Badge>
                ))}
              </div>
            </div>
          )}

          {(practice.history || []).length > 0 && (
            <div className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Recent Practice Sessions
              </h3>
              <div className="space-y-2">
                {practice.history.map((s) => (
                  <div
                    key={s.room_code}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/60 px-3.5 py-2.5 text-xs"
                  >
                    <div className="flex items-center gap-2">
                      <Badge tone="neutral" className="uppercase">
                        {s.platform}
                      </Badge>
                      <span className="font-semibold text-white">
                        {s.solved_count}/{s.problem_count} solved
                      </span>
                      <span className="text-slate-400">• {s.no_time_limit ? "No limit" : `${s.duration_minutes}m`}</span>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="text-slate-500">{formatIST(s.created_at)}</span>
                      <Link to={`/room/${s.room_code}`} className="font-medium text-sky-400 hover:underline">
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
              <EmptyState
                icon={Target}
                title="Upsolve queue is clear"
                description="Unsolved problems from Solo Practice appear here automatically until you solve them."
              />
            ) : (
              <div className="space-y-2">
                {practice.upsolve_list.map((item) => (
                  <div
                    key={item.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/60 px-3.5 py-2.5 text-xs"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone="neutral" className="uppercase">
                        {item.platform}
                      </Badge>
                      <a
                        href={item.url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 font-medium text-sky-400 hover:underline"
                      >
                        <span>{item.title}</span>
                        <ExternalLink className="h-3 w-3 shrink-0" aria-hidden="true" />
                      </a>
                      <Badge tone="sky">{item.difficulty_label}</Badge>
                      {(item.tags || []).slice(0, 3).map((tag) => (
                        <span key={tag} className="rounded-lg bg-slate-900/90 px-2 py-0.5 text-[11px] text-slate-400">
                          {tag}
                        </span>
                      ))}
                    </div>
                    <div className="flex items-center gap-2.5">
                      <span className="text-slate-500">Added {formatIST(item.added_at)}</span>
                      {item.is_solved ? (
                        <Badge tone="solved">Solved</Badge>
                      ) : (
                        <Badge tone="attempted">Unsolved</Badge>
                      )}
                      {is_own_profile && (
                        <Button variant="ghost" size="xs" onClick={() => removeUpsolveItem(item.id)} aria-label="Remove upsolve item">
                          <Trash2 className="h-3.5 w-3.5 text-slate-400 hover:text-red-300" aria-hidden="true" />
                          Remove
                        </Button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </Card>
      )}
    </div>
  );
}
