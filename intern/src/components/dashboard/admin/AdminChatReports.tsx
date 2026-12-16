"use client";

// Reported chat messages: the placement office reviews each one with a few
// messages around it, then removes the message or dismisses the report. The
// reporter is told the outcome; the sender is never told who reported them.
import React, { useCallback, useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { ChatReport, REPORT_REASONS, listChatReports, resolveChatReport, timeOf, utc } from "../../../lib/chat";

const TABS = [
  ["open", "Open"],
  ["removed", "Removed"],
  ["dismissed", "Dismissed"],
] as const;

export function AdminChatReports() {
  const { toast } = useApp();
  const [tab, setTab] = useState<"open" | "removed" | "dismissed">("open");
  const [items, setItems] = useState<ChatReport[] | null>(null);
  const [open, setOpen] = useState(0);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(() => {
    setItems(null);
    listChatReports(tab).then((r) => { setItems(r.reports); setOpen(r.open); }).catch(() => setItems([]));
  }, [tab]);
  useEffect(load, [load]);

  async function resolve(r: ChatReport, action: "remove" | "dismiss") {
    if (action === "remove" && !window.confirm("Remove this message for everyone in the chat?")) return;
    setBusy(r.id);
    try {
      await resolveChatReport(r.id, action, notes[r.id] || "");
      toast(action === "remove" ? "Message removed; the reporter was told." : "Report dismissed; the reporter was told.");
      load();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not update the report");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div>
      <div className="dpane-h">
        <div>
          <h2>Chat reports</h2>
          <p>Messages people reported. Review the conversation around each one, then remove the message or dismiss the report.</p>
        </div>
      </div>
      <div className="kpis">
        <div className={`kpi ${open ? "alert" : ""}`}><b>{open}</b><span className="lbl">waiting for review</span></div>
      </div>
      <div className="seg">
        {TABS.map(([id, label]) => (
          <button key={id} type="button" className={tab === id ? "on" : ""} onClick={() => setTab(id)}>{label}{id === "open" && open ? <span className="n">{open}</span> : null}</button>
        ))}
      </div>
      {items === null && <div className="catalog-state"><Icon name="spinner" size={14} /> Loading…</div>}
      {items && items.length === 0 && (
        <div className="panel"><div className="catalog-state">{tab === "open" ? "No reports waiting. 🎉" : "Nothing here yet."}</div></div>
      )}
      <div style={{ display: "grid", gap: 14 }}>
        {items?.map((r) => (
          <div key={r.id} className="panel">
            <div className="ph">
              <span className="lbl ink">{REPORT_REASONS.find((x) => x.value === r.reason)?.label || r.reason} · {r.where}</span>
              <span className="lbl">{new Date(utc(r.created_at)).toLocaleString()}</span>
            </div>
            <div className="pb" style={{ display: "grid", gap: 12 }}>
              <div className="trow" style={{ gap: 8, flexWrap: "wrap" }}>
                <span className="tg red">Reported: {r.reported_user.name}</span>
                {r.reported_user.reports > 1 && <span className="tg gold">{r.reported_user.reports} reports in total</span>}
                <span className="tg">By {r.reporter.name}</span>
                {r.message_removed && <span className="tg">Message removed</span>}
              </div>
              {r.note && <p style={{ margin: 0 }}><b>Reporter says:</b> {r.note}</p>}
              <div className="cr-context">
                {r.context.map((c) => (
                  <div key={c.id} className={`cr-line ${c.reported ? "hot" : ""}`}>
                    <b>{c.sender_name}</b>
                    <span>{c.preview}</span>
                    <time>{timeOf(utc(c.created_at))}</time>
                  </div>
                ))}
              </div>
              {r.status === "open" ? (
                <div className="trow" style={{ gap: 8, flexWrap: "wrap" }}>
                  <input className="cr-note" placeholder="Note for the record (optional)" value={notes[r.id] || ""} maxLength={1000}
                    onChange={(e) => setNotes((n) => ({ ...n, [r.id]: e.target.value }))} />
                  <button type="button" className="btn btn-sm btn-ghost" disabled={busy === r.id} onClick={() => void resolve(r, "dismiss")}>Dismiss</button>
                  <button type="button" className="btn btn-sm btn-blue" disabled={busy === r.id} onClick={() => void resolve(r, "remove")}><Icon name="trash" size={12} /> Remove message</button>
                </div>
              ) : (
                <p className="tsub" style={{ margin: 0 }}>
                  {r.status === "removed" ? "Removed" : "Dismissed"}{r.reviewed_at ? ` on ${new Date(utc(r.reviewed_at)).toLocaleDateString()}` : ""}{r.resolution_note ? ` — ${r.resolution_note}` : ""}
                </p>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export default AdminChatReports;
