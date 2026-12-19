// Dev-only mock simulator UI for Quick Match, Duel Room, and Battle Room (requires MOCK_MODE=true).

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";

export default function MockDevPage() {
  const [state, setState] = useState({ rooms: [], duels: [], queue: [], recent_events: [] });
  const [platform, setPlatform] = useState("codeforces");
  const [handle, setHandle] = useState("");
  const [problemKey, setProblemKey] = useState("");
  const [verdict, setVerdict] = useState("OK");

  const [bioUser, setBioUser] = useState("");
  const [bioToken, setBioToken] = useState("");

  const [msg, setMsg] = useState("");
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
    setMsg("");
    setErr("");
    try {
      const res = await api.post("/api/dev/mock/simulate-submission", {
        platform,
        handle,
        problem_key: problemKey,
        verdict,
      });
      setMsg(res.message);
      await loadState();
    } catch (e2) {
      setErr(e2.message);
    }
  };

  const quickSolve = async (plat, h, pKey) => {
    setMsg("");
    setErr("");
    try {
      const res = await api.post("/api/dev/mock/simulate-submission", {
        platform: plat,
        handle: h,
        problem_key: pKey,
        verdict: "OK",
      });
      setMsg(res.message);
      await loadState();
    } catch (e2) {
      setErr(e2.message);
    }
  };

  const simulateBio = async (e) => {
    e.preventDefault();
    setMsg("");
    setErr("");
    try {
      const res = await api.post("/api/dev/mock/simulate-lc-bio", {
        username: bioUser,
        token: bioToken,
      });
      setMsg(res.message);
      await loadState();
    } catch (e2) {
      setErr(e2.message);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6 px-4 py-8">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-500/40 bg-amber-500/10 p-4">
        <div>
          <h1 className="text-xl font-bold text-amber-300">DEV ONLY — Mock Submission Simulator</h1>
          <p className="text-xs text-amber-200/80">
            Test Quick Match, Duel Rooms, Battle Rooms, and Solo Practice offline. Queue size: {state.queue.length}.
          </p>
        </div>
        <button
          onClick={loadState}
          className="rounded-lg border border-amber-400/50 px-3 py-1.5 text-xs font-semibold text-amber-200 hover:bg-amber-500/20"
        >
          Refresh State
        </button>
      </div>

      {msg && <div className="rounded-lg border border-sky-500/40 bg-sky-500/10 px-4 py-2 text-sm text-sky-300">{msg}</div>}
      {err && <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2 text-sm text-red-300">{err}</div>}

      {/* Rooms (Quick Match, Duel Room, Battle Room) */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <h2 className="text-lg font-semibold text-white">Active Rooms ({state.rooms.length})</h2>
        {state.rooms.length === 0 ? (
          <p className="text-xs text-slate-400">No active rooms right now. Start a Quick Match, Duel Room, Battle Room, or Solo Practice in Arena.</p>
        ) : (
          <div className="space-y-4">
            {state.rooms.map((r) => (
              <div key={r.id} className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-white">
                    {r.mode.replace("_", " ")} • Code <span className="font-mono text-sky-400">{r.code}</span> ({r.status})
                  </span>
                  <Link to={`/room/${r.code}`} className="text-xs text-sky-400 hover:underline">
                    Open Room ↗
                  </Link>
                </div>
                {r.problems.length === 0 ? (
                  <p className="text-xs text-slate-500">Waiting in lobby (start room to pick problems).</p>
                ) : (
                  <div className="space-y-2">
                    {r.problems.map((p) => (
                      <div key={p.id} className="rounded bg-slate-900 px-3 py-2 text-xs space-y-2">
                        <div className="font-medium text-slate-200">
                          [{p.platform}] {p.title} ({p.problem_key})
                        </div>
                        <div className="flex flex-wrap gap-2">
                          {r.players.map((pl) => {
                            const h = p.platform === "codeforces" ? pl.cf_handle : pl.lc_username;
                            if (!h) return null;
                            return (
                              <button
                                key={pl.username}
                                onClick={() => quickSolve(p.platform, h, p.problem_key)}
                                className="rounded bg-sky-500 px-2.5 py-1 font-semibold text-slate-950 hover:bg-sky-400"
                              >
                                Solve for @{pl.username}
                              </button>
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
      </section>

      <div className="grid gap-5 md:grid-cols-2">
        <form onSubmit={simulateSolve} className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <h2 className="text-base font-semibold text-white">Custom Submission (OK / COMPILATION_ERROR)</h2>
          <select
            value={platform}
            onChange={(e) => setPlatform(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          >
            <option value="codeforces">Codeforces</option>
            <option value="leetcode">LeetCode</option>
          </select>
          <input
            required
            value={handle}
            onChange={(e) => setHandle(e.target.value)}
            placeholder="CF handle or LC username"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          />
          <input
            required
            value={problemKey}
            onChange={(e) => setProblemKey(e.target.value)}
            placeholder="Problem key (e.g. 1990:B or two-sum)"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          />
          <select
            value={verdict}
            onChange={(e) => setVerdict(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          >
            <option value="OK">OK (Accepted)</option>
            <option value="COMPILATION_ERROR">COMPILATION_ERROR (for CF verify)</option>
          </select>
          <button type="submit" className="w-full rounded-lg bg-sky-500 py-2 text-xs font-semibold text-slate-950">
            Simulate Submission Now
          </button>
        </form>

        <form onSubmit={simulateBio} className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <h2 className="text-base font-semibold text-white">Simulate LeetCode Bio Token</h2>
          <input
            required
            value={bioUser}
            onChange={(e) => setBioUser(e.target.value)}
            placeholder="LeetCode username"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          />
          <input
            required
            value={bioToken}
            onChange={(e) => setBioToken(e.target.value)}
            placeholder="Verification token (e.g. duelforces-abcd1234)"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          />
          <button type="submit" className="w-full rounded-lg bg-sky-500 py-2 text-xs font-semibold text-slate-950">
            Inject Token into Mock LC Bio
          </button>
        </form>
      </div>
    </div>
  );
}
