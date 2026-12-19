// Notifications center page: displays duel invites, ready alerts, results, and earned badges.

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Bell, Check, CheckCheck } from "lucide-react";
import { api } from "../api/client";
import Button, { buttonClass } from "../components/ui/Button";
import Card from "../components/ui/Card";
import EmptyState from "../components/ui/EmptyState";
import PageHeader from "../components/ui/PageHeader";
import { CardsSkeleton } from "../components/ui/Skeleton";
import { useToast } from "../context/ToastContext";
import { formatIST } from "../utils/time";

export default function NotificationsPage() {
  const toast = useToast();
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
    toast.success("All notifications marked as read.");
    await load();
  };

  const markOneRead = async (id) => {
    await api.post(`/api/notifications/${id}/read`);
    await load();
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6 px-4 py-8">
      <PageHeader
        icon={Bell}
        title="Notifications"
        subtitle={`${data.unread_count} unread alert(s)`}
        actions={
          data.unread_count > 0 && (
            <Button variant="soft" size="sm" onClick={markAllRead}>
              <CheckCheck className="h-4 w-4" aria-hidden="true" />
              Mark All Read
            </Button>
          )
        }
      />

      {loading ? (
        <CardsSkeleton count={4} cols="grid-cols-1" />
      ) : data.items.length === 0 ? (
        <EmptyState
          icon={Bell}
          title="You're all caught up"
          description="Duel invites, match results, and unlocked badges appear here."
          action={
            <Link to="/arena" className={buttonClass("soft", "sm")}>
              Go to Arena
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          }
        />
      ) : (
        <div className="space-y-3">
          {data.items.map((n) => (
            <Card
              key={n.id}
              variant={n.is_read ? "default" : "accent"}
              padding="sm"
              className="flex flex-wrap items-center justify-between gap-3"
            >
              <div className="space-y-0.5">
                <p className="text-sm font-semibold text-white">{n.title}</p>
                <p className="text-xs leading-relaxed text-slate-300">{n.body}</p>
                <p className="pt-0.5 text-[11px] text-slate-500">{formatIST(n.created_at)}</p>
              </div>
              <div className="flex gap-2">
                {n.link && (
                  <Link
                    to={n.link}
                    onClick={() => {
                      if (!n.is_read) markOneRead(n.id);
                    }}
                    className={buttonClass("primary", "xs")}
                  >
                    Open
                    <ArrowRight className="h-3 w-3" aria-hidden="true" />
                  </Link>
                )}
                {!n.is_read && (
                  <Button variant="secondary" size="xs" onClick={() => markOneRead(n.id)}>
                    <Check className="h-3 w-3" aria-hidden="true" />
                    Mark Read
                  </Button>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
