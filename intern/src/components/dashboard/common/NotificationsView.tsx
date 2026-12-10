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
    <section className="card">
      <div className="card-header" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div>
          <div className="card-title">Notifications</div>
          <div className="card-subtitle">{unread} unread</div>
        </div>
        {unread > 0 && (
          <button className="btn btn-sm btn-ghost" onClick={handleMarkAllRead}>
            Mark all read
          </button>
        )}
      </div>
      {loading ? (
        <div className="pd" style={{ padding: 16 }}>Loading…</div>
      ) : error ? (
        <div className="pd" style={{ padding: 16, color: "var(--ink-3)" }}>{error}</div>
      ) : items.length === 0 ? (
        <div className="empty" style={{ padding: 16 }}>
          <div className="empty-title">No notifications yet</div>
          <div className="empty-text">Updates about applications, interviews, and documents will appear here.</div>
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column" }}>
          {items.map((n) => (
            <div
              key={n.id}
              onClick={() => handleMarkRead(n)}
              style={{
                padding: "12px 16px",
                borderTop: "1px solid var(--border)",
                background: n.read_at ? "transparent" : "rgba(59,130,246,0.06)",
                cursor: n.read_at ? "default" : "pointer",
              }}
            >
              <div style={{ fontWeight: 600, fontSize: 14 }}>{n.title}</div>
              {n.body && <div style={{ fontSize: 13, color: "var(--ink-2)", marginTop: 4 }}>{n.body}</div>}
              <div style={{ fontSize: 11, color: "var(--ink-3)", marginTop: 6 }}>
                {n.kind} · {n.created_at ? new Date(n.created_at).toLocaleString() : ""}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
