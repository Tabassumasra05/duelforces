// Reusable room creation & lobby settings editor for Duel Room (1v1), Battle Room (3-10), and Solo Practice (1 player).

import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { formatISTTimeOnly } from "../utils/time";

const QUICK_DURATIONS = [15, 30, 45, 60, 90, 120];
const RATINGS = Array.from({ length: 28 }, (_, i) => 800 + i * 100);

function roundTo100(val) {
  return Math.max(800, Math.min(3500, Math.round(val / 100) * 100));
}

export default function RoomForm({
  mode = "DUEL", // DUEL, BATTLE, or SOLO
  existingRoom = null, // pass room object when editing settings in lobby
  initialInvitedUsername = "",
  myCfRating = null,
  onSuccess,
  onCancel,
}) {
  const isEditing = Boolean(existingRoom);
  const effectiveMode = existingRoom?.mode || mode;
  const isSolo = effectiveMode === "SOLO";

  const [maxPlayers, setMaxPlayers] = useState(
    existingRoom?.max_players || (effectiveMode === "BATTLE" ? 6 : isSolo ? 1 : 2)
  );
  const [isPublic, setIsPublic] = useState(existingRoom ? existingRoom.is_public : false);
  const [invitedUsername, setInvitedUsername] = useState(initialInvitedUsername);
  const [platform, setPlatform] = useState(existingRoom?.platform || "codeforces");
  const [problemCount, setProblemCount] = useState(existingRoom?.problem_count || 1);
  const [cfCount, setCfCount] = useState(existingRoom?.cf_count || 2);
  const [lcCount, setLcCount] = useState(existingRoom?.lc_count || 1);

  const defaultMid = roundTo100(myCfRating || 1200);
  const [cfMinRating, setCfMinRating] = useState(
    existingRoom?.cf_min_rating || roundTo100(defaultMid - 200)
  );
  const [cfMaxRating, setCfMaxRating] = useState(
    existingRoom?.cf_max_rating || roundTo100(defaultMid + 200)
  );
  const [cfIncreasing, setCfIncreasing] = useState(existingRoom?.cf_increasing_difficulty || false);
  const [cfMinYear, setCfMinYear] = useState(existingRoom?.cf_min_year ? String(existingRoom.cf_min_year) : "");
  const [lcDiffs, setLcDiffs] = useState(
    existingRoom?.lc_difficulties?.length
      ? [...existingRoom.lc_difficulties, "Medium", "Medium", "Medium", "Medium", "Medium"].slice(0, 6)
      : ["Easy", "Medium", "Hard", "Medium", "Hard", "Easy"]
  );
  const [includeTagsText, setIncludeTagsText] = useState((existingRoom?.include_tags || []).join(", "));
  const [excludeTagsText, setExcludeTagsText] = useState((existingRoom?.exclude_tags || []).join(", "));
  const [durationStr, setDurationStr] = useState(String(existingRoom?.duration_minutes || 30));
  const [noTimeLimit, setNoTimeLimit] = useState(Boolean(existingRoom?.no_time_limit));
  const [isRated, setIsRated] = useState(isSolo ? false : existingRoom ? existingRoom.is_rated : true);

  // Smart-default metadata fetched from the user's profile when starting Solo Practice.
  const [soloDefaults, setSoloDefaults] = useState(null);
  const [soloReasons, setSoloReasons] = useState({});
  const [soloAuto, setSoloAuto] = useState({
    rating: false,
    topics: false,
    leetcode: false,
    duration: false,
  });

  const [error, setError] = useState("");
  const [missingPlatform, setMissingPlatform] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const effectiveLcCount = platform === "leetcode" ? problemCount : platform === "mix" ? lcCount : 0;
  const effectiveCfCount = platform === "codeforces" ? problemCount : platform === "mix" ? cfCount : 0;

  const parsedDuration = Number(durationStr);
  const isDurationValid =
    (isSolo && noTimeLimit) ||
    (Number.isInteger(parsedDuration) && parsedDuration >= 10 && parsedDuration <= 180 && durationStr.trim() !== "");

  const applySoloRecommended = useCallback((data, weakOnlyMode = false) => {
    if (!data) return;
    const nextPlat = weakOnlyMode ? "codeforces" : data.platform || "codeforces";
    const cnt = Math.max(1, Math.min(6, Number(data.problem_count) || 2));
    setPlatform(nextPlat);
    setProblemCount(cnt);
    if (nextPlat === "mix") {
      const cf = Math.ceil(cnt / 2);
      setCfCount(cf);
      setLcCount(cnt - cf);
    }
    setCfMinRating(data.cf_min_rating || 800);
    setCfMaxRating(data.cf_max_rating || 1000);
    setCfIncreasing(Boolean(data.cf_increasing_difficulty));
    const tags = weakOnlyMode ? data.weak_topics || [] : data.include_tags || [];
    setIncludeTagsText(tags.join(", "));
    setExcludeTagsText("");
    if (Array.isArray(data.lc_difficulties) && data.lc_difficulties.length > 0) {
      setLcDiffs([...data.lc_difficulties, "Medium", "Medium", "Medium", "Medium", "Medium"].slice(0, 6));
    }
    setDurationStr(String(data.duration_minutes || 40));
    setNoTimeLimit(false);
    setIsRated(false);
    setSoloReasons({
      ...(data.reasons || {}),
      topics: weakOnlyMode ? data.reasons?.weak_topics || data.reasons?.topics : data.reasons?.topics,
    });
    setSoloAuto({ rating: true, topics: true, leetcode: true, duration: true });
  }, []);

  useEffect(() => {
    if (!isSolo || isEditing) return;
    let active = true;
    api
      .get("/api/rooms/solo/defaults")
      .then((data) => {
        if (!active) return;
        setSoloDefaults(data);
        applySoloRecommended(data, false);
      })
      .catch(() => {
        // Fallback silently to standard local defaults if smart defaults fail to load.
      });
    return () => {
      active = false;
    };
  }, [isSolo, isEditing, applySoloRecommended]);

  const endTimePreview = useMemo(() => {
    if (!isDurationValid || (isSolo && noTimeLimit)) return null;
    return formatISTTimeOnly(new Date(Date.now() + parsedDuration * 60 * 1000));
  }, [isDurationValid, parsedDuration, isSolo, noTimeLimit]);

  const applyPreset = (preset) => {
    if (preset === "recommended") {
      applySoloRecommended(soloDefaults, false);
      return;
    }
    if (preset === "weak_topics") {
      applySoloRecommended(soloDefaults, true);
      return;
    }
    setSoloAuto({ rating: false, topics: false, leetcode: false, duration: false });
    if (preset === "quick") {
      setPlatform("codeforces");
      setProblemCount(1);
      setCfMinRating(roundTo100((myCfRating || 1200) - 200));
      setCfMaxRating(roundTo100((myCfRating || 1200) + 200));
      setCfIncreasing(false);
      setNoTimeLimit(false);
      setDurationStr("30");
      setIsRated(!isSolo);
    } else if (preset === "lc_sprint") {
      setPlatform("leetcode");
      setProblemCount(3);
      setLcDiffs(["Easy", "Medium", "Hard", "Medium", "Hard", "Easy"]);
      setNoTimeLimit(false);
      setDurationStr("45");
      setIsRated(!isSolo);
    } else if (preset === "mix") {
      setPlatform("mix");
      setProblemCount(4);
      setCfCount(2);
      setLcCount(2);
      setLcDiffs(["Easy", "Medium", "Hard", "Medium", "Hard", "Easy"]);
      setNoTimeLimit(false);
      setDurationStr("60");
      setIsRated(!isSolo);
    }
  };

  const handlePlatformChange = (nextPlat) => {
    setPlatform(nextPlat);
    if (nextPlat === "mix") {
      const total = problemCount < 2 ? 2 : problemCount;
      setProblemCount(total);
      const cf = Math.ceil(total / 2);
      setCfCount(cf);
      setLcCount(total - cf);
    }
  };

  const handleCountChange = (count) => {
    const valid = Math.max(1, Math.min(6, Number(count) || 1));
    setProblemCount(valid);
    if (platform === "mix") {
      const total = valid < 2 ? 2 : valid;
      setProblemCount(total);
      const cf = Math.ceil(total / 2);
      setCfCount(cf);
      setLcCount(total - cf);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setMissingPlatform(null);
    if (!isDurationValid) {
      setError("Duration must be a whole number between 10 and 180 minutes.");
      return;
    }
    if (effectiveCfCount > 0 && cfMinRating > cfMaxRating) {
      setError("Codeforces minimum rating cannot exceed maximum rating.");
      return;
    }

    setSubmitting(true);
    try {
      const body = {
        is_public: isSolo ? false : isPublic,
        max_players: effectiveMode === "BATTLE" ? Number(maxPlayers) : isSolo ? 1 : 2,
        platform,
        problem_count: problemCount,
        cf_count: effectiveCfCount,
        lc_count: effectiveLcCount,
        cf_min_rating: effectiveCfCount > 0 ? Number(cfMinRating) : null,
        cf_max_rating: effectiveCfCount > 0 ? Number(cfMaxRating) : null,
        cf_increasing_difficulty: effectiveCfCount > 1 ? cfIncreasing : false,
        cf_min_year: effectiveCfCount > 0 && cfMinYear ? Number(cfMinYear) : null,
        lc_difficulties: lcDiffs.slice(0, effectiveLcCount),
        include_tags: includeTagsText.split(",").map((t) => t.trim()).filter(Boolean),
        exclude_tags: excludeTagsText.split(",").map((t) => t.trim()).filter(Boolean),
        duration_minutes: isSolo && noTimeLimit ? null : parsedDuration,
        no_time_limit: isSolo ? noTimeLimit : false,
        is_rated: isSolo ? false : isRated,
      };

      let room;
      if (isEditing) {
        room = await api.put(`/api/rooms/${existingRoom.code}/settings`, body);
      } else {
        room = await api.post("/api/rooms", {
          ...body,
          mode: effectiveMode,
          invited_username: effectiveMode === "DUEL" && invitedUsername.trim() ? invitedUsername.trim() : null,
        });
      }
      if (onSuccess) onSuccess(room);
    } catch (err) {
      setError(err.message || "Could not save room.");
      setMissingPlatform(err.missing_platform || null);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/90 p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-bold text-white">
          {isEditing
            ? `Update Room ${existingRoom.code} Settings`
            : effectiveMode === "BATTLE"
            ? "Create Battle Room (3–10 Players)"
            : isSolo
            ? "Solo Practice Session"
            : "Create Duel Room (1v1)"}
        </h2>
        {onCancel && (
          <button type="button" onClick={onCancel} className="text-xs text-slate-400 hover:text-white">
            Close
          </button>
        )}
      </div>

      {/* Presets */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs text-slate-400">Presets:</span>
        {isSolo && soloDefaults && (
          <>
            <button
              type="button"
              onClick={() => applyPreset("recommended")}
              className="rounded-md border border-emerald-500/50 bg-emerald-500/15 px-2.5 py-1 text-xs font-medium text-emerald-300"
            >
              Recommended
            </button>
            <button
              type="button"
              onClick={() => applyPreset("weak_topics")}
              className="rounded-md border border-amber-500/50 bg-amber-500/15 px-2.5 py-1 text-xs font-medium text-amber-300"
            >
              Weak Topics
            </button>
          </>
        )}
        <button
          type="button"
          onClick={() => applyPreset("quick")}
          className="rounded-md border border-sky-500/40 bg-sky-500/10 px-2.5 py-1 text-xs font-medium text-sky-300"
        >
          Quick Duel
        </button>
        <button
          type="button"
          onClick={() => applyPreset("lc_sprint")}
          className="rounded-md border border-sky-500/40 bg-sky-500/10 px-2.5 py-1 text-xs font-medium text-sky-300"
        >
          LeetCode Sprint
        </button>
        <button
          type="button"
          onClick={() => applyPreset("mix")}
          className="rounded-md border border-sky-500/40 bg-sky-500/10 px-2.5 py-1 text-xs font-medium text-sky-300"
        >
          Mix Battle
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-3.5 py-2 text-xs text-red-300">
          {error}{" "}
          {missingPlatform && (
            <a href="/settings" className="font-semibold underline text-sky-300">
              Verify now on your Profile →
            </a>
          )}
        </div>
      )}

      {!isSolo && (
        <div className="grid gap-4 sm:grid-cols-2">
          {effectiveMode === "BATTLE" && (
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Max Players (3–10)</label>
              <input
                type="number"
                min={3}
                max={10}
                value={maxPlayers}
                onChange={(e) => setMaxPlayers(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
              />
            </div>
          )}

          {!isEditing && effectiveMode === "DUEL" && (
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">
                Invite Username (optional — leave blank for code/link)
              </label>
              <input
                type="text"
                value={invitedUsername}
                onChange={(e) => setInvitedUsername(e.target.value)}
                placeholder="e.g. username"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
              />
            </div>
          )}

          <div className="flex items-center gap-3 pt-4">
            <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-200">
              <input
                type="checkbox"
                checked={isPublic}
                disabled={Boolean(!isEditing && effectiveMode === "DUEL" && invitedUsername.trim())}
                onChange={(e) => setIsPublic(e.target.checked)}
                className="accent-sky-400"
              />
              Public Room (list in Open Rooms)
            </label>
          </div>
        </div>
      )}

      {/* Platform & Problem count */}
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-300">Platform</label>
          <div className="flex gap-2">
            {["codeforces", "leetcode", "mix"].map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => handlePlatformChange(p)}
                className={`flex-1 rounded-lg border px-2.5 py-2 text-xs font-semibold capitalize ${
                  platform === p ? "border-sky-400 bg-sky-500/15 text-sky-300" : "border-slate-700 text-slate-400"
                }`}
              >
                {p}
              </button>
            ))}
          </div>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-300">Problems (1–6)</label>
          <div className="grid grid-cols-6 gap-1.5">
            {[1, 2, 3, 4, 5, 6].map((cnt) => (
              <button
                key={cnt}
                type="button"
                disabled={platform === "mix" && cnt === 1}
                onClick={() => handleCountChange(cnt)}
                className={`rounded-lg border py-2 text-xs font-semibold disabled:opacity-35 ${
                  problemCount === cnt ? "border-sky-400 bg-sky-500/15 text-sky-300" : "border-slate-700 text-slate-400"
                }`}
              >
                {cnt}
              </button>
            ))}
          </div>
        </div>
      </div>

      {platform === "mix" && (
        <div className="grid grid-cols-2 gap-3 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
          <div>
            <label className="mb-1 block text-xs text-slate-300">Codeforces Count</label>
            <input
              type="number"
              min={1}
              max={problemCount - 1}
              value={cfCount}
              onChange={(e) => {
                const v = Math.max(1, Math.min(problemCount - 1, Number(e.target.value) || 1));
                setCfCount(v);
                setLcCount(problemCount - v);
              }}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm text-white"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-300">LeetCode Count</label>
            <input
              type="number"
              readOnly
              value={lcCount}
              className="w-full rounded-lg border border-slate-800 bg-slate-900/50 px-3 py-1.5 text-sm text-slate-400"
            />
          </div>
        </div>
      )}

      {effectiveCfCount > 0 && (
        <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/60 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs font-semibold text-sky-400">Codeforces Settings</div>
            {isSolo && soloAuto.rating && soloReasons.cf_rating && (
              <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-[11px] text-emerald-300">
                Auto-selected from your profile: {soloReasons.cf_rating}
              </span>
            )}
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs text-slate-400">Min Rating</label>
              <select
                value={cfMinRating}
                onChange={(e) => {
                  setCfMinRating(Number(e.target.value));
                  setSoloAuto((prev) => ({ ...prev, rating: false }));
                }}
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white"
              >
                {RATINGS.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Max Rating</label>
              <select
                value={cfMaxRating}
                onChange={(e) => {
                  setCfMaxRating(Number(e.target.value));
                  setSoloAuto((prev) => ({ ...prev, rating: false }));
                }}
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white"
              >
                {RATINGS.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Contests After Year</label>
              <input
                type="number"
                min={2010}
                max={2030}
                value={cfMinYear}
                onChange={(e) => setCfMinYear(e.target.value)}
                placeholder="e.g. 2022"
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white"
              />
            </div>
          </div>
          {effectiveCfCount > 1 && (
            <label className="flex items-center gap-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={cfIncreasing}
                onChange={(e) => {
                  const next = e.target.checked;
                  setCfIncreasing(next);
                  // In Solo mode, enabling increasing difficulty widens upper bound to ~+300 as suggested.
                  if (isSolo && next && soloDefaults?.cf_increasing_max_rating) {
                    setCfMaxRating(soloDefaults.cf_increasing_max_rating);
                  }
                }}
                className="accent-sky-400"
              />
              Increasing difficulty across problems
              {isSolo && cfIncreasing && soloReasons.cf_increasing && (
                <span className="text-[11px] text-emerald-300">({soloReasons.cf_increasing})</span>
              )}
            </label>
          )}
        </div>
      )}

      {effectiveLcCount > 0 && (
        <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/60 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs font-semibold text-sky-400">LeetCode Difficulties</div>
            {isSolo && soloAuto.leetcode && soloReasons.lc_difficulties && (
              <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-[11px] text-emerald-300">
                Auto-selected from your profile: {soloReasons.lc_difficulties}
              </span>
            )}
          </div>
          <div className="grid gap-2 sm:grid-cols-6">
            {Array.from({ length: effectiveLcCount }).map((_, idx) => (
              <div key={idx}>
                <label className="mb-1 block text-xs text-slate-400">LC #{idx + 1}</label>
                <select
                  value={lcDiffs[idx] || "Medium"}
                  onChange={(e) => {
                    const next = [...lcDiffs];
                    next[idx] = e.target.value;
                    setLcDiffs(next);
                    setSoloAuto((prev) => ({ ...prev, leetcode: false }));
                  }}
                  className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                >
                  <option value="Easy">Easy</option>
                  <option value="Medium">Medium</option>
                  <option value="Hard">Hard</option>
                </select>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <div className="mb-1 flex flex-wrap items-center justify-between gap-1">
            <label className="text-xs text-slate-300">Include Tags (comma-separated)</label>
            {isSolo && soloAuto.topics && soloReasons.topics && (
              <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] text-emerald-300">
                Auto-selected from your profile
              </span>
            )}
          </div>
          <input
            type="text"
            value={includeTagsText}
            onChange={(e) => {
              setIncludeTagsText(e.target.value);
              setSoloAuto((prev) => ({ ...prev, topics: false }));
            }}
            placeholder="e.g. dp, greedy"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          />
          {isSolo && soloAuto.topics && soloReasons.topics && (
            <p className="mt-1 text-[11px] text-slate-400">{soloReasons.topics}</p>
          )}
        </div>
        <div>
          <label className="mb-1 block text-xs text-slate-300">Exclude Tags (comma-separated)</label>
          <input
            type="text"
            value={excludeTagsText}
            onChange={(e) => setExcludeTagsText(e.target.value)}
            placeholder="e.g. geometry"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          />
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <div className="mb-1 flex flex-wrap items-center justify-between gap-1">
            <label className="text-xs font-medium text-slate-300">Duration (minutes, 10–180)</label>
            {isSolo && soloAuto.duration && !noTimeLimit && soloReasons.duration && (
              <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] text-emerald-300">
                Auto-selected from your profile
              </span>
            )}
          </div>
          {isSolo && (
            <label className="mb-2 flex cursor-pointer items-center gap-2 text-xs text-slate-200">
              <input
                type="checkbox"
                checked={noTimeLimit}
                onChange={(e) => setNoTimeLimit(e.target.checked)}
                className="accent-sky-400"
              />
              No time limit (practice at your own pace)
            </label>
          )}
          <input
            type="number"
            step={1}
            disabled={isSolo && noTimeLimit}
            value={durationStr}
            onChange={(e) => {
              setDurationStr(e.target.value);
              setSoloAuto((prev) => ({ ...prev, duration: false }));
            }}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white disabled:opacity-40"
          />
          {!isDurationValid && (
            <p className="mt-1 text-xs text-red-400">Enter a whole number between 10 and 180 minutes.</p>
          )}
          <div className="mt-2 flex flex-wrap gap-1.5">
            {QUICK_DURATIONS.map((m) => (
              <button
                key={m}
                type="button"
                disabled={isSolo && noTimeLimit}
                onClick={() => {
                  setDurationStr(String(m));
                  setSoloAuto((prev) => ({ ...prev, duration: false }));
                }}
                className={`rounded border px-2 py-0.5 text-xs disabled:opacity-40 ${
                  !noTimeLimit && durationStr === String(m)
                    ? "border-sky-400 bg-sky-500/15 text-sky-300"
                    : "border-slate-700 text-slate-400 hover:text-white"
                }`}
              >
                {m}m
              </button>
            ))}
          </div>
          {endTimePreview && <p className="mt-1.5 text-xs text-sky-400">Ends at {endTimePreview} if started now</p>}
          {isSolo && soloAuto.duration && !noTimeLimit && soloReasons.duration && (
            <p className="mt-1 text-[11px] text-slate-400">{soloReasons.duration}</p>
          )}
        </div>

        {isSolo ? (
          <div className="flex items-center rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-xs text-slate-300">
            Solo Practice sessions are always unrated. Your Duel Elo is unchanged, and solved problems count in your
            Coding Activity stats and Practice streaks.
          </div>
        ) : (
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Match Mode</label>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setIsRated(true)}
                className={`flex-1 rounded-lg border px-3 py-2 text-xs font-semibold ${
                  isRated ? "border-sky-400 bg-sky-500/15 text-sky-300" : "border-slate-700 text-slate-400"
                }`}
              >
                Rated (Elo)
              </button>
              <button
                type="button"
                onClick={() => setIsRated(false)}
                className={`flex-1 rounded-lg border px-3 py-2 text-xs font-semibold ${
                  !isRated ? "border-sky-400 bg-sky-500/15 text-sky-300" : "border-slate-700 text-slate-400"
                }`}
              >
                Unrated
              </button>
            </div>
          </div>
        )}
      </div>

      <button
        type="submit"
        disabled={submitting || !isDurationValid}
        className="w-full rounded-lg bg-sky-500 py-2.5 text-sm font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
      >
        {submitting
          ? "Picking Problems..."
          : isEditing
          ? "Save Settings"
          : isSolo
          ? "Pick Problems & Preview"
          : `Create ${effectiveMode === "BATTLE" ? "Battle" : "Duel"} Room`}
      </button>
    </form>
  );
}
