// Dev-only mock simulator UI for Quick Match, Duel Room, Battle Room, and Solo Practice (requires MOCK_MODE=true).

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, ExternalLink, FlaskConical, RefreshCw } from "lucide-react";
import { api } from "../api/client";
import Badge from "../components/ui/Badge";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import EmptyState from "../components/ui/EmptyState";
import PageHeader from "../components/ui/PageHeader";
import { useToast } from "../context/ToastContext";

export default function MockDevPage() {
  const toast = useToast();
  const [state, setState] = useState({ rooms: [], duels: [], queue: [], recent_events: [] });
  const [platform, setPlatform] = useState("codeforces");
  const [handle, setHandle] = useState("");
  const [problemKey, setProblemKey] = useState("");
  const [verdict, setVerdict] = useState("OK");

  const [bioUser, setBioUser] = useState("");
  const [bioToken, setBioToken] = useState("");

  const [err, setErr] = useState("");

  const loadState = async () => {
    try {
      const res = await api.get("/api/dev/mock/state");
      setState(res);
      setErr("");
    } catch (e) {
      setErr(e.message || "Mock mode is disabled.");
    }
  };

  useEffect(() => {
    loadState();
  }, []);

  const simulateSolve = async (e) => {
    e.preventDefault();
    setErr("");
    try {
      const res = await api.post("/api/dev/mock/simulate-submission", {
        platform,
        handle,
        problem_key: problemKey,
        verdict,
      });
      toast.success(res.message);
      await loadState();
    } catch (e2) {
      setErr(e2.message);
    }
  };

  const quickSolve = async (plat, h, pKey) => {
    setErr("");
    try {
      const res = await api.post("/api/dev/mock/simulate-submission", {
        platform: plat,
        handle: h,
        problem_key: pKey,
        verdict: "OK",
      });
      toast.success(res.message);
      await loadState();
    } catch (e2) {
      setErr(e2.message);
    }
  };

  const simulateBio = async (e) => {
    e.preventDefault();
    setErr("");
    try {
      const res = await api.post("/api/dev/mock/simulate-lc-bio", {
        username: bioUser,
        token: bioToken,
      });
      toast.success(res.message);
      await loadState();
    } catch (e2) {
      setErr(e2.message);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6 px-4 py-8">
      <PageHeader
        icon={FlaskConical}
        title="Mock Submission Simulator"
        subtitle={`Test Quick Match, Duel Rooms, Battle Rooms, and Solo Practice offline. Queue size: ${state.queue.length}.`}
        actions={
          <Button variant="secondary" size="sm" onClick={loadState}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Refresh State
          </Button>
        }
      />

      {err && (
        <div className="flex items-center gap-2 rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-300">
          <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{err}</span>
        </div>
      )}

      {/* Rooms (Quick Match, Duel Room, Battle Room, Solo Practice) */}
      <Card className="space-y-4">
        <h2 className="text-lg font-semibold text-white">Active Rooms ({state.rooms.length})</h2>
        {state.rooms.length === 0 ? (
          <EmptyState
            icon={FlaskConical}
            title="No active rooms right now"
            description="Start a Quick Match, Duel Room, Battle Room, or Solo Practice session in Arena."
          />
        ) : (
          <div className="space-y-4">
            {state.rooms.map((r) => (
              <div key={r.id} className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-sm font-semibold text-white">
                    <Badge tone="sky">{r.mode.replace("_", " ")}</Badge>
                    <span className="font-mono text-sky-400">{r.code}</span>
                    <Badge tone="neutral">{r.status}</Badge>
                  </div>
                  <Link to={`/room/${r.code}`} className="inline-flex items-center gap-1 text-xs text-sky-400 hover:underline">
                    Open Room
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </Link>
                </div>
                {r.problems.length === 0 ? (
                  <p className="text-xs text-slate-500">Waiting in lobby (start room to pick problems).</p>
                ) : (
                  <div className="space-y-2">
                    {r.problems.map((p) => (
                      <div key={p.id} className="space-y-2 rounded-xl border border-slate-800 bg-slate-900 px-3 py-2.5 text-xs">
                        <div className="font-medium text-slate-200">
                          [{p.platform}] {p.title} ({p.problem_key})
                        </div>
                        <div className="flex flex-wrap gap-2">
                          {r.players.map((pl) => {
                            const h = p.platform === "codeforces" ? pl.cf_handle : pl.lc_username;
                            if (!h) return null;
                            return (
                              <Button
                                key={pl.username}
                                variant="primary"
                                size="xs"
                                onClick={() => quickSolve(p.platform, h, p.problem_key)}
                              >
                                Solve for @{pl.username}
                              </Button>
                            );
                          })}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </Card>

      <div className="grid gap-5 md:grid-cols-2">
        <Card as="form" onSubmit={simulateSolve} className="space-y-3">
          <h2 className="text-base font-semibold text-white">Custom Submission (OK / COMPILATION_ERROR)</h2>
          <select
            value={platform}
            onChange={(e) => setPlatform(e.target.value)}
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-sky-400 focus:outline-none"
          >
            <option value="codeforces">Codeforces</option>
            <option value="leetcode">LeetCode</option>
          </select>
          <input
            required
            value={handle}
            onChange={(e) => setHandle(e.target.value)}
            placeholder="CF handle or LC username"
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-sky-400 focus:outline-none"
          />
          <input
            required
            value={problemKey}
            onChange={(e) => setProblemKey(e.target.value)}
            placeholder="Problem key (e.g. 1990:B or two-sum)"
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-sky-400 focus:outline-none"
          />
          <select
            value={verdict}
            onChange={(e) => setVerdict(e.target.value)}
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-sky-400 focus:outline-none"
          >
            <option value="OK">OK (Accepted)</option>
            <option value="COMPILATION_ERROR">COMPILATION_ERROR (for CF verify)</option>
          </select>
          <Button type="submit" variant="primary" size="md" className="w-full">
            Simulate Submission Now
          </Button>
        </Card>

        <Card as="form" onSubmit={simulateBio} className="space-y-3">
          <h2 className="text-base font-semibold text-white">Simulate LeetCode Bio Token</h2>
          <input
            required
            value={bioUser}
            onChange={(e) => setBioUser(e.target.value)}
            placeholder="LeetCode username"
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-sky-400 focus:outline-none"
          />
          <input
            required
            value={bioToken}
            onChange={(e) => setBioToken(e.target.value)}
            placeholder="Verification token (e.g. duelforces-abcd1234)"
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-sky-400 focus:outline-none"
          />
          <Button type="submit" variant="primary" size="md" className="w-full">
            Inject Token into Mock LC Bio
          </Button>
        </Card>
      </div>
    </div>
  );
}
