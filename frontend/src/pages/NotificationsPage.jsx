// Notifications center page: displays duel invites, ready alerts, results, and earned badges.

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { formatIST } from "../utils/time";

export default function NotificationsPage() {
  const [data, setData] = useState({ unread_count: 0, items: [] });
  const [loading, setLoading] = useState(true);

  const load = async () => {
    try {
      const res = await api.get("/api/notifications");
      setData(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const markAllRead = async () => {
    await api.post("/api/notifications/read-all");
    await load();
  };

  const markOneRead = async (id) => {
    await api.post(`/api/notifications/${id}/read`);
    await load();
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6 px-4 py-8">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Notifications</h1>
          <p className="text-xs text-slate-400">{data.unread_count} unread notification(s)</p>
        </div>
        {data.unread_count > 0 && (
          <button
            onClick={markAllRead}
            className="rounded-lg border border-sky-500/40 px-3 py-1.5 text-xs font-semibold text-sky-300 hover:bg-sky-500/15"
          >
            Mark All Read
          </button>
        )}
      </div>

      {loading ? (
        <p className="text-sm text-slate-400">Loading notifications...</p>
      ) : data.items.length === 0 ? (
        <p className="text-sm text-slate-400">No notifications yet.</p>
      ) : (
        <div className="space-y-3">
          {data.items.map((n) => (
            <div
              key={n.id}
              className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border p-4 ${
                n.is_read ? "border-slate-800 bg-slate-900/40" : "border-sky-500/40 bg-sky-500/10"
              }`}
            >
              <div>
                <p className="text-sm font-semibold text-white">{n.title}</p>
                <p className="text-xs text-slate-300">{n.body}</p>
                <p className="mt-1 text-[11px] text-slate-500">{formatIST(n.created_at)}</p>
              </div>
              <div className="flex gap-2">
                {n.link && (
                  <Link
                    to={n.link}
                    onClick={() => {
                      if (!n.is_read) markOneRead(n.id);
                    }}
                    className="rounded-lg bg-sky-500 px-3 py-1.5 text-xs font-semibold text-slate-950"
                  >
                    Open
                  </Link>
                )}
                {!n.is_read && (
                  <button
                    onClick={() => markOneRead(n.id)}
                    className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300"
                  >
                    Mark Read
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
