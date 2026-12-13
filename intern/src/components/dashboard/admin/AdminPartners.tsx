"use client";

// Partners shown on the public home page, managed here instead of in code.
// Universities and organisations each have their own ordered list; hidden
// partners stay in the list but are not shown publicly.
import React, { useCallback, useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { isApiEnabled } from "../../../lib/api";
import {
  createPartner,
  errorText,
  fetchAdminPartners,
  removePartner,
  reorderPartners,
  updatePartner,
  type Partner,
} from "../../../lib/talent";

type Kind = Partner["kind"];
const KIND_LABEL: Record<Kind, string> = { university: "Universities", organization: "Organisations" };
const EMPTY = { name: "", kind: "university" as Kind, website: "" };

export function AdminPartners() {
  const { toast, openModal, closeModal } = useApp();
  const [rows, setRows] = useState<Partner[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState("");
  const [form, setForm] = useState(EMPTY);
  const [editing, setEditing] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState("");

  const load = useCallback(async () => {
    try {
      setRows(await fetchAdminPartners());
      setState("ready");
    } catch (e) {
      setError(errorText(e, "Unable to load partners."));
      setState("error");
    }
  }, []);

  useEffect(() => {
    if (isApiEnabled) void load();
  }, [load]);

  const byKind = (kind: Kind) => rows.filter((r) => r.kind === kind).sort((a, b) => a.sort_order - b.sort_order);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (form.name.trim().length < 2) {
      setFormError("Enter the partner's name.");
      return;
    }
    setBusy(true);
    setFormError("");
    try {
      const payload = { name: form.name.trim(), kind: form.kind, website: form.website.trim() || null };
      if (editing) {
        await updatePartner(editing, payload);
        toast(`${payload.name} updated.`);
      } else {
        await createPartner(payload);
        toast(`${payload.name} added — it now shows on the home page.`);
      }
      setForm({ ...EMPTY, kind: form.kind });
      setEditing(null);
      await load();
    } catch (err) {
      setFormError(errorText(err, "Could not save the partner."));
    } finally {
      setBusy(false);
    }
  }

  function startEdit(p: Partner) {
    setEditing(p.id);
    setForm({ name: p.name, kind: p.kind, website: p.website || "" });
    setFormError("");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function toggle(p: Partner) {
    try {
      await updatePartner(p.id, { is_active: !p.is_active });
      toast(p.is_active ? `${p.name} hidden from the home page.` : `${p.name} is shown on the home page.`);
      await load();
    } catch (err) {
      toast(errorText(err, "Could not update the partner."));
    }
  }

  async function move(kind: Kind, index: number, step: number) {
    const list = byKind(kind);
    const target = index + step;
    if (target < 0 || target >= list.length) return;
    const ids = list.map((r) => r.id);
    [ids[index], ids[target]] = [ids[target], ids[index]];
    try {
      setRows(await reorderPartners(ids));
    } catch (err) {
      toast(errorText(err, "Could not reorder."));
    }
  }

  function confirmRemove(p: Partner) {
    openModal(
      `Remove ${p.name}?`,
      <p className="tsub" style={{ fontSize: "var(--fs-sm)" }}>
        It disappears from the home page and this list. To take it down for a while instead, use Hide.
      </p>,
      "Remove partner",
      async () => {
        try {
          await removePartner(p.id);
          toast(`${p.name} removed.`);
          closeModal();
          await load();
        } catch (err) {
          toast(errorText(err, "Could not remove the partner."));
        }
      }
    );
  }

  const header = (
    <div className="dpane-h">
      <div>
        <h2>Partners</h2>
        <p>Universities and organisations shown on the public home page. Changes go live immediately.</p>
      </div>
      {state === "ready" && (
        <button type="button" className="btn btn-sm" onClick={load}>
          <Icon name="arrow" size={13} /> Refresh
        </button>
      )}
    </div>
  );

  if (!isApiEnabled) {
    return (
      <div>
        {header}
        <div className="catalog-state">Partner management needs the BrighterWorks API.</div>
      </div>
    );
  }

  return (
    <div>
      {header}

      <div className="kpis">
        <div className="kpi"><b>{rows.filter((r) => r.is_active).length}</b><span className="lbl">Shown on the home page</span></div>
        <div className="kpi"><b>{byKind("university").length}</b><span className="lbl">Universities</span></div>
        <div className="kpi"><b>{byKind("organization").length}</b><span className="lbl">Organisations</span></div>
        <div className="kpi"><b>{rows.filter((r) => !r.is_active).length}</b><span className="lbl">Hidden</span></div>
      </div>

      <div className="panel" style={{ marginBottom: "18px" }}>
        <div className="ph">
          <span className="lbl">{editing ? "Edit partner" : "Add a partner"}</span>
          {editing && (
            <button type="button" className="btn btn-sm btn-ghost" onClick={() => { setEditing(null); setForm(EMPTY); setFormError(""); }}>
              Cancel edit
            </button>
          )}
        </div>
        <form className="pb form" onSubmit={save}>
          <div className="row2" style={{ gridTemplateColumns: "2fr 1fr 2fr auto", alignItems: "end", gap: "12px" }}>
            <div className="field">
              <label htmlFor="partnerName">Name</label>
              <input id="partnerName" value={form.name} maxLength={120} placeholder="e.g. Kyambogo University"
                onChange={(e) => setForm({ ...form, name: e.target.value })} />
            </div>
            <div className="field">
              <label htmlFor="partnerKind">Type</label>
              <select id="partnerKind" value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value as Kind })}>
                <option value="university">University</option>
                <option value="organization">Organisation</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="partnerSite">Website (optional)</label>
              <input id="partnerSite" value={form.website} placeholder="https://"
                onChange={(e) => setForm({ ...form, website: e.target.value })} />
            </div>
            <button type="submit" className="btn btn-blue" disabled={busy} style={{ height: "40px" }}>
              <Icon name={editing ? "check" : "plus"} size={13} /> {busy ? "Saving…" : editing ? "Save" : "Add partner"}
            </button>
          </div>
          {formError && <div className="tnote err" style={{ marginTop: "10px" }}>{formError}</div>}
        </form>
      </div>

      {state === "loading" && <div className="catalog-state">Loading partners…</div>}
      {state === "error" && <div className="catalog-state catalog-state-error">{error} <button type="button" className="btn btn-sm" onClick={load}>Retry</button></div>}

      {state === "ready" && (
        <div className="dgrid2">
          {(["university", "organization"] as Kind[]).map((kind) => {
            const list = byKind(kind);
            return (
              <div className="panel" key={kind}>
                <div className="ph">
                  <span className="lbl">{KIND_LABEL[kind]}</span>
                  <span className="lbl">{list.length} · shown in this order</span>
                </div>
                {list.length === 0 ? (
                  <div className="catalog-state" style={{ border: 0 }}>No {KIND_LABEL[kind].toLowerCase()} yet.</div>
                ) : (
                  <table className="dtable">
                    <tbody>
                      {list.map((p, i) => (
                        <tr key={p.id}>
                          <td style={{ width: 64 }}>
                            <div className="trow" style={{ gap: "2px" }}>
                              <button type="button" className="btn btn-sm btn-ghost" aria-label={`Move ${p.name} up`} disabled={i === 0} onClick={() => move(kind, i, -1)}>
                                <Icon name="chevron-up" size={12} />
                              </button>
                              <button type="button" className="btn btn-sm btn-ghost" aria-label={`Move ${p.name} down`} disabled={i === list.length - 1} onClick={() => move(kind, i, 1)}>
                                <Icon name="chevron-down" size={12} />
                              </button>
                            </div>
                          </td>
                          <td className="who">
                            <b>{p.name}</b>
                            <span>{p.website ? p.website.replace(/^https:\/\//, "") : "No website"}</span>
                          </td>
                          <td><span className={`tg ${p.is_active ? "green" : ""}`}>{p.is_active ? "Shown" : "Hidden"}</span></td>
                          <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                            <button type="button" className="btn btn-sm btn-ghost" onClick={() => startEdit(p)}>Edit</button>
                            <button type="button" className="btn btn-sm btn-ghost" onClick={() => toggle(p)}>{p.is_active ? "Hide" : "Show"}</button>
                            <button type="button" className="btn btn-sm btn-ghost" aria-label={`Remove ${p.name}`} onClick={() => confirmRemove(p)}>
                              <Icon name="trash" size={13} />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default AdminPartners;
