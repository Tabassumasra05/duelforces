// Student avatar component: uploaded DB image -> Codeforces avatar -> crisp initials fallback.

import { useState } from "react";

export default function Avatar({ user, size = "md", cacheBust = 0 }) {
  const [imgFailed, setImgFailed] = useState(false);

  const sizes = {
    sm: "h-8 w-8 text-xs",
    md: "h-12 w-12 text-sm",
    lg: "h-20 w-20 text-xl",
  };
  const cls = sizes[size] || sizes.md;

  const initials = (user?.full_name || user?.username || "?")
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0].toUpperCase())
    .join("");

  const src = !imgFailed
    ? user?.has_avatar
      ? `/api/users/${user.username}/avatar?v=${cacheBust}`
      : user?.cf_avatar_url || null
    : null;

  if (src) {
    return (
      <img
        src={src}
        alt={user?.username || "avatar"}
        onError={() => setImgFailed(true)}
        className={`${cls} shrink-0 rounded-full border border-slate-700 object-cover bg-slate-800`}
      />
    );
  }

  return (
    <div
      className={`${cls} flex shrink-0 items-center justify-center rounded-full border border-sky-500/40 bg-sky-500/15 font-bold text-sky-300`}
    >
      {initials}
    </div>
  );
}
