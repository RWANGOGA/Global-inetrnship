"use client";

// Private notes on a person or an application. Office notes are shared by
// the placement office; employer notes by that organisation. The person the
// note is about never sees them.
import React, { useCallback, useEffect, useState } from "react";
import { useApp } from "../../context/AppContext";
import { Icon } from "../icons/Icons";
import { isApiEnabled } from "../../lib/api";
import { addNote, deleteNote, editNote, errorText, fetchNotes, type Note, type NoteSubject } from "../../lib/talent";

function when(iso: string): string {
  const d = new Date(iso);
  return isNaN(d.getTime()) ? iso.slice(0, 10) : d.toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function NotesPanel({ subjectType, subjectId, audience, bare = false }: {
  subjectType: NoteSubject;
  subjectId: string;
  /** Who else can read these notes, shown under the box. */
  audience: string;
  /** Without the panel frame (for use inside a modal). */
  bare?: boolean;
}) {
  const { toast } = useApp();
  const [notes, setNotes] = useState<Note[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<string | null>(null);
  const [editText, setEditText] = useState("");

  const load = useCallback(async () => {
    try {
      setNotes(await fetchNotes(subjectType, subjectId));
      setState("ready");
    } catch {
      setState("error");
    }
  }, [subjectType, subjectId]);

  useEffect(() => {
    if (isApiEnabled) void load();
  }, [load]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!draft.trim()) return;
    setBusy(true);
    try {
      await addNote(subjectType, subjectId, draft.trim());
      setDraft("");
      await load();
    } catch (err) {
      toast(errorText(err, "Could not save the note."));
    } finally {
      setBusy(false);
    }
  }

  async function run(action: () => Promise<unknown>, fail: string) {
    try {
      await action();
      await load();
    } catch (err) {
      toast(errorText(err, fail));
    }
  }

  const body = (
    <div className={bare ? "" : "pb"}>
      <form onSubmit={save} className="form">
        <div className="field">
          <label htmlFor={`note-${subjectId}`} className="sr-only">New note</label>
          <textarea id={`note-${subjectId}`} rows={2} maxLength={2000} value={draft}
            placeholder="Add a note — e.g. called today, follow up Friday"
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) void save(e as unknown as React.FormEvent);
            }} />
        </div>
        <div className="trow" style={{ justifyContent: "space-between", marginTop: "8px", gap: "10px", flexWrap: "wrap" }}>
          <span className="tsub" style={{ fontSize: "var(--fs-xs)", display: "inline-flex", alignItems: "center", gap: "6px" }}>
            <Icon name="lock" size={11} /> Private · {audience}. They never see it.
          </span>
          <button type="submit" className="btn btn-sm btn-blue" disabled={busy || !draft.trim()}>
            {busy ? "Saving…" : "Add note"}
          </button>
        </div>
      </form>

      {state === "loading" && <div className="tsub" style={{ marginTop: "12px", fontSize: "var(--fs-sm)" }}>Loading notes…</div>}
      {state === "error" && <div className="tnote err" style={{ marginTop: "12px" }}>Could not load notes. <button type="button" className="linklike" onClick={load}>Retry</button></div>}
      {state === "ready" && notes.length === 0 && (
        <div className="tsub" style={{ marginTop: "12px", fontSize: "var(--fs-sm)" }}>No notes yet.</div>
      )}
      {notes.length > 0 && (
        <ul style={{ listStyle: "none", margin: "14px 0 0", padding: 0, display: "grid", gap: "10px" }}>
          {notes.map((n) => (
            <li key={n.id} style={{ border: "1px solid var(--rule)", borderRadius: "var(--r-md)", padding: "10px 12px", background: n.pinned ? "var(--paper-2)" : "var(--white)" }}>
              <div className="trow" style={{ justifyContent: "space-between", gap: "8px", flexWrap: "wrap" }}>
                <span style={{ fontSize: "var(--fs-xs)", color: "var(--muted)" }}>
                  {n.pinned && <b style={{ color: "var(--red)" }}>Pinned · </b>}
                  <b style={{ color: "var(--ink)" }}>{n.mine ? "You" : n.author_name}</b> · {when(n.created_at)}{n.edited ? " · edited" : ""}
                </span>
                <span className="trow" style={{ gap: "2px" }}>
                  <button type="button" className="btn btn-sm btn-ghost" onClick={() => run(() => editNote(n.id, { pinned: !n.pinned }), "Could not pin.")}>
                    {n.pinned ? "Unpin" : "Pin"}
                  </button>
                  {n.mine && editing !== n.id && (
                    <button type="button" className="btn btn-sm btn-ghost" onClick={() => { setEditing(n.id); setEditText(n.body); }}>Edit</button>
                  )}
                  <button type="button" className="btn btn-sm btn-ghost" aria-label="Delete note"
                    onClick={() => run(() => deleteNote(n.id), "Could not delete.")}>
                    <Icon name="trash" size={12} />
                  </button>
                </span>
              </div>
              {editing === n.id ? (
                <div className="form" style={{ marginTop: "8px" }}>
                  <div className="field">
                    <textarea rows={2} maxLength={2000} value={editText} onChange={(e) => setEditText(e.target.value)} aria-label="Edit note" />
                  </div>
                  <div className="trow" style={{ gap: "6px", marginTop: "6px", justifyContent: "flex-end" }}>
                    <button type="button" className="btn btn-sm" onClick={() => setEditing(null)}>Cancel</button>
                    <button type="button" className="btn btn-sm btn-blue" disabled={!editText.trim()}
                      onClick={() => run(async () => { await editNote(n.id, { body: editText.trim() }); setEditing(null); }, "Could not save.")}>
                      Save
                    </button>
                  </div>
                </div>
              ) : (
                <p style={{ margin: "6px 0 0", whiteSpace: "pre-wrap", fontSize: "var(--fs-sm)" }}>{n.body}</p>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );

  if (bare) return body;
  return (
    <div className="panel">
      <div className="ph">
        <span className="lbl">Notes</span>
        <span className="lbl">{notes.length}</span>
      </div>
      {body}
    </div>
  );
}

export default NotesPanel;
