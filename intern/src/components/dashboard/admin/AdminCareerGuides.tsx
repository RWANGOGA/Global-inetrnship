"use client";

// Career guides students and graduates see under "Career guidance".
// Lists are edited one item per line so the office needs no special format.
import React, { useCallback, useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { isApiEnabled } from "../../../lib/api";
import {
  createCareerPath,
  deleteCareerPath,
  errorText,
  fetchAdminCareerPaths,
  updateCareerPath,
  type CareerPath,
  type CareerPathInput,
} from "../../../lib/talent";

type Form = { title: string; summary: string; courses: string; skills: string; roles: string; sectors: string; steps: string; published: boolean };
const EMPTY: Form = { title: "", summary: "", courses: "", skills: "", roles: "", sectors: "", steps: "", published: true };
const lines = (v: string) => v.split("\n").map((x) => x.trim()).filter(Boolean);
const toForm = (p: CareerPath): Form => ({
  title: p.title, summary: p.summary, courses: p.courses.join("\n"), skills: p.skills.join("\n"),
  roles: p.roles.join("\n"), sectors: p.sectors.join("\n"), steps: p.steps.join("\n"), published: p.published,
});
const toInput = (f: Form): CareerPathInput => ({
  title: f.title.trim(), summary: f.summary.trim(), courses: lines(f.courses), skills: lines(f.skills),
  roles: lines(f.roles), sectors: lines(f.sectors), steps: lines(f.steps), published: f.published,
});

export function AdminCareerGuides() {
  const { toast, openModal, closeModal } = useApp();
  const [rows, setRows] = useState<CareerPath[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [editing, setEditing] = useState<string | "new" | null>(null);
  const [form, setForm] = useState<Form>(EMPTY);
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setRows(await fetchAdminCareerPaths());
      setState("ready");
    } catch {
      setState("error");
    }
  }, []);

  useEffect(() => {
    if (isApiEnabled) void load();
  }, [load]);

  function start(p?: CareerPath) {
    setEditing(p ? p.id : "new");
    setForm(p ? toForm(p) : EMPTY);
    setFormError("");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (form.title.trim().length < 3) return setFormError("Give the guide a title, e.g. “Data analyst”.");
    setBusy(true);
    setFormError("");
    try {
      if (editing === "new") await createCareerPath(toInput(form));
      else if (editing) await updateCareerPath(editing, toInput(form));
      toast(editing === "new" ? "Career guide added" : "Career guide saved");
      setEditing(null);
      await load();
    } catch (err) {
      setFormError(errorText(err, "Could not save the guide."));
    } finally {
      setBusy(false);
    }
  }

  async function toggle(p: CareerPath) {
    try {
      await updateCareerPath(p.id, { published: !p.published });
      toast(p.published ? `${p.title} hidden` : `${p.title} is visible`);
      await load();
    } catch (e) {
      toast(errorText(e, "Could not update."));
    }
  }

  function remove(p: CareerPath) {
    openModal(`Delete “${p.title}”?`,
      <p className="tsub" style={{ fontSize: "var(--fs-sm)" }}>Students and graduates will no longer see it. To take it down for a while, use Hide instead.</p>,
      "Delete guide",
      async () => {
        try {
          await deleteCareerPath(p.id);
          closeModal();
          toast("Guide deleted");
          await load();
        } catch (e) {
          toast(errorText(e, "Could not delete."));
        }
      });
  }

  const area = (key: keyof Form, label: string, rowsN: number, hint: string) => (
    <div className="field">
      <label htmlFor={`cg-${key}`}>{label}</label>
      <textarea id={`cg-${key}`} rows={rowsN} value={form[key] as string} placeholder={hint}
        onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
    </div>
  );

  const header = (
    <div className="dpane-h">
      <div>
        <h2>Career guides</h2>
        <p>Career paths students and graduates see under “Career guidance”, matched to their course.</p>
      </div>
      {state === "ready" && !editing && (
        <button type="button" className="btn btn-sm btn-blue" onClick={() => start()}>
          <Icon name="plus" size={13} /> New guide
        </button>
      )}
    </div>
  );

  if (!isApiEnabled) return <div>{header}<div className="catalog-state">Career guides need the BrighterWorks API.</div></div>;

  return (
    <div>
      {header}
      {editing && (
        <div className="panel" style={{ marginBottom: "18px" }}>
          <div className="ph">
            <span className="lbl">{editing === "new" ? "New career guide" : "Edit career guide"}</span>
            <button type="button" className="btn btn-sm btn-ghost" onClick={() => setEditing(null)}>Cancel</button>
          </div>
          <form className="pb form" onSubmit={save}>
            <div className="row2" style={{ gridTemplateColumns: "1fr 2fr", gap: "12px" }}>
              <div className="field">
                <label htmlFor="cg-title">Title</label>
                <input id="cg-title" value={form.title} maxLength={80} placeholder="Data analyst" onChange={(e) => setForm({ ...form, title: e.target.value })} />
              </div>
              <div className="field">
                <label htmlFor="cg-summary">One-line summary</label>
                <input id="cg-summary" value={form.summary} maxLength={600} placeholder="What people in this career do" onChange={(e) => setForm({ ...form, summary: e.target.value })} />
              </div>
            </div>
            <p className="tsub" style={{ fontSize: "var(--fs-xs)", margin: "10px 0 0" }}>Lists below: one item per line.</p>
            <div className="row2" style={{ gridTemplateColumns: "repeat(4, 1fr)", gap: "12px", marginTop: "8px" }}>
              {area("courses", "Courses", 5, "Statistics\nEconomics")}
              {area("skills", "Skills", 5, "SQL\nExcel")}
              {area("roles", "Typical first jobs", 5, "Data analyst")}
              {area("sectors", "Sectors", 5, "Government")}
            </div>
            <div style={{ marginTop: "12px" }}>{area("steps", "How to get there (one step per line)", 5, "Years 1–2: …")}</div>
            <div className="trow" style={{ justifyContent: "space-between", marginTop: "12px", gap: "10px", flexWrap: "wrap" }}>
              <div className="checks">
                <label htmlFor="cg-pub">
                  <input id="cg-pub" type="checkbox" checked={form.published} onChange={() => setForm({ ...form, published: !form.published })} />
                  Visible to students and graduates
                </label>
              </div>
              <button type="submit" className="btn btn-sm btn-blue" disabled={busy}>{busy ? "Saving…" : "Save guide"}</button>
            </div>
            {formError && <div className="tnote err" style={{ marginTop: "10px" }}>{formError}</div>}
          </form>
        </div>
      )}

      {state === "loading" && <div className="catalog-state">Loading…</div>}
      {state === "error" && <div className="catalog-state catalog-state-error">Could not load guides. <button type="button" className="btn btn-sm" onClick={load}>Retry</button></div>}
      {state === "ready" && (
        <div className="panel">
          <div className="ph"><span className="lbl">Guides</span><span className="lbl">{rows.filter((r) => r.published).length} visible · {rows.length} total</span></div>
          {rows.length === 0 ? (
            <div className="catalog-state" style={{ border: 0 }}>No career guides yet.</div>
          ) : (
            <table className="dtable">
              <thead><tr><th>Guide</th><th>Courses</th><th>Skills</th><th>Status</th><th /></tr></thead>
              <tbody>
                {rows.map((p) => (
                  <tr key={p.id}>
                    <td className="who"><b>{p.title}</b><span>{p.summary.slice(0, 90)}{p.summary.length > 90 ? "…" : ""}</span></td>
                    <td>{p.courses.join(", ") || "Any"}</td>
                    <td>{p.skills.length}</td>
                    <td><span className={`tg ${p.published ? "green" : ""}`}>{p.published ? "Visible" : "Hidden"}</span></td>
                    <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                      <button type="button" className="btn btn-sm btn-ghost" onClick={() => start(p)}>Edit</button>
                      <button type="button" className="btn btn-sm btn-ghost" onClick={() => toggle(p)}>{p.published ? "Hide" : "Show"}</button>
                      <button type="button" className="btn btn-sm btn-ghost" aria-label={`Delete ${p.title}`} onClick={() => remove(p)}><Icon name="trash" size={13} /></button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  );
}

export default AdminCareerGuides;
