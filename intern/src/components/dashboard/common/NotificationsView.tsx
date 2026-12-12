"use client";

import React, { useEffect, useState } from "react";
import { NotificationDto } from "../../../types";
import {
  fetchNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from "../../../lib/api";

export function NotificationsView() {
  const [items, setItems] = useState<NotificationDto[]>([]);
  const [unread, setUnread] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchNotifications(false);
      setItems(data.items || []);
      setUnread(data.unread || 0);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load notifications");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function handleMarkRead(n: NotificationDto) {
    if (n.read_at) return;
    try {
      await markNotificationRead(n.id);
      setItems((prev) =>
        prev.map((x) => (x.id === n.id ? { ...x, read_at: new Date().toISOString() } : x))
      );
      setUnread((u) => Math.max(0, u - 1));
    } catch {
      // ignore
    }
  }

  async function handleMarkAllRead() {
    try {
      await markAllNotificationsRead();
      setItems((prev) => prev.map((x) => ({ ...x, read_at: x.read_at || new Date().toISOString() })));
      setUnread(0);
    } catch {
      // ignore
    }
  }

  return (
    <>
      <div className="dpane-h">
        <div>
          <h2>Notifications</h2>
          <p>Application updates, interviews and document decisions in one place.</p>
        </div>
        {unread > 0 && (
          <button className="btn btn-sm btn-ghost" onClick={handleMarkAllRead}>
            Mark all read
          </button>
        )}
      </div>
      <div className="panel">
        <div className="ph">
          <span className="lbl">Inbox</span>
          <span className="lbl">{unread} unread</span>
        </div>
        {loading ? (
          <div className="pb" style={{ color: "var(--muted)", fontSize: "var(--fs-sm)" }}>Loading…</div>
        ) : error ? (
          <div className="pb" style={{ color: "var(--red)", fontSize: "var(--fs-sm)" }}>{error}</div>
        ) : items.length === 0 ? (
          <div className="pb" style={{ textAlign: "center", padding: "38px 20px" }}>
            <div style={{ fontSize: "var(--fs-lg)", fontWeight: 600 }}>No notifications yet</div>
            <div style={{ marginTop: 4, fontSize: "var(--fs-sm)", color: "var(--muted)" }}>
              Updates about applications, interviews, and documents will appear here.
            </div>
          </div>
        ) : (
          <div>
            {items.map((n) => (
              <button
                key={n.id}
                type="button"
                onClick={() => handleMarkRead(n)}
                style={{
                  display: "block",
                  width: "100%",
                  textAlign: "left",
                  padding: "11px 14px",
                  border: 0,
                  borderTop: "1px solid var(--rule)",
                  background: n.read_at ? "transparent" : "var(--blue-tint)",
                  cursor: n.read_at ? "default" : "pointer",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 7 }}>
                  <span style={{ fontSize: "var(--fs-base)", fontWeight: 600, color: "var(--ink)" }}>
                    {n.title}
                  </span>
                  {!n.read_at && (
                    <span
                      aria-label="Unread"
                      style={{ width: 6, height: 6, borderRadius: "50%", background: "var(--blue)", flex: "0 0 auto" }}
                    />
                  )}
                </div>
                {n.body && (
                  <div style={{ marginTop: 3, fontSize: "var(--fs-sm)", color: "var(--ink-2)", lineHeight: 1.55 }}>
                    {n.body}
                  </div>
                )}
                <div
                  className="lbl"
                  style={{ marginTop: 5, color: "var(--faint)", letterSpacing: ".12em" }}
                >
                  {n.kind} · {n.created_at ? new Date(n.created_at).toLocaleString() : ""}
                </div>
              </button>
            ))}
          </div>
        )}
      </div>
    </>
  );
}
