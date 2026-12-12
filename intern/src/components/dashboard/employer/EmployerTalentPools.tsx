"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import {
  PoolMember,
  TalentPool,
  createPool,
  deletePool,
  errorText,
  fetchPoolMembers,
  fetchPools,
  formatDate,
  removePoolMember,
  updatePool,
} from "../../../lib/talent";
import { sendDirectMessage } from "../../../lib/chat";

const SOURCE_LABEL: Record<string, string> = {
  applicant: "Applicant",
  talent_search: "Talent search",
  referral: "Referral",
  manual: "Added",
};

export function EmployerTalentPools() {
  const { session, toast, dashGo, openModal, isApiEnabled } = useApp();
  const [pools, setPools] = useState<TalentPool[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState("");
  const [activeId, setActiveId] = useState<string>("");
  const [members, setMembers] = useState<PoolMember[]>([]);
  const [membersState, setMembersState] = useState<"idle" | "loading" | "ready">("idle");
  const [form, setForm] = useState({ name: "", description: "" });
  const [creating, setCreating] = useState(false);
  const [query, setQuery] = useState("");

  const load = useCallback(async () => {
    setState("loading");
    try {
      const data = await fetchPools();
      setPools(data.items);
      // Open the busiest pool first: an empty list is the least useful landing.
      const busiest = [...data.items].sort((a, b) => b.member_count - a.member_count)[0];
      setActiveId((cur) => cur || busiest?.id || "");
      setState("ready");
    } catch (e) {
      setError(errorText(e, "Could not load talent pools."));
      setState("error");
    }
  }, []);

  useEffect(() => {
    if (isApiEnabled && session?.role === "employer") void load();
  }, [isApiEnabled, session, load]);

  useEffect(() => {
    if (!activeId) {
      setMembers([]);
      return;
    }
    let alive = true;
    setMembersState("loading");
    fetchPoolMembers(activeId)
      .then((data) => {
        if (!alive) return;
        setMembers(data.items);
        setMembersState("ready");
      })
      .catch((e) => {
        if (!alive) return;
        toast(errorText(e, "Could not load pool members."));
        setMembersState("ready");
      });
    return () => {
      alive = false;
    };
  }, [activeId, toast]);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    if (!form.name.trim()) return;
    setCreating(true);
    try {
      const pool = await createPool(form.name.trim(), form.description.trim());
      setPools((list) => [...list, pool].sort((a, b) => a.name.localeCompare(b.name)));
      setActiveId(pool.id);
      setForm({ name: "", description: "" });
      toast(`Created ${pool.name}`);
    } catch (err) {
      toast(errorText(err, "Could not create the pool."));
    } finally {
      setCreating(false);
    }
  }

  const active = pools.find((p) => p.id === activeId) || null;

  function edit(pool: TalentPool) {
    let name = pool.name;
    let description = pool.description;
    openModal(
      "Edit pool",
      <div className="form">
        <div className="field">
          <label htmlFor="poolName">Name</label>
          <input id="poolName" defaultValue={pool.name} maxLength={80} onChange={(e) => { name = e.target.value; }} />
        </div>
        <div className="field">
          <label htmlFor="poolDesc">Description</label>
          <textarea id="poolDesc" defaultValue={pool.description} maxLength={500} onChange={(e) => { description = e.target.value; }} />
        </div>
      </div>,
      "Save",
      async () => {
        try {
          const updated = await updatePool(pool.id, name.trim() || pool.name, description.trim());
          setPools((list) => list.map((p) => (p.id === updated.id ? updated : p)));
          toast("Pool updated");
        } catch (err) {
          toast(errorText(err, "Could not update the pool."));
        }
      }
    );
  }

  function remove(pool: TalentPool) {
    openModal(
      `Delete ${pool.name}?`,
      <p style={{ fontSize: "var(--fs-md)", lineHeight: 1.6 }}>
        The pool and its {pool.member_count} saved candidate{pool.member_count === 1 ? "" : "s"} will be removed from your list. Candidates are not notified.
      </p>,
      "Delete pool",
      async () => {
        try {
          await deletePool(pool.id);
          setPools((list) => list.filter((p) => p.id !== pool.id));
          setActiveId((cur) => (cur === pool.id ? "" : cur));
          toast("Pool deleted");
        } catch (err) {
          toast(errorText(err, "Could not delete the pool."));
        }
      }
    );
  }

  async function removeMember(member: PoolMember) {
    if (!active) return;
    try {
      await removePoolMember(active.id, member.candidate_id);
      setMembers((list) => list.filter((m) => m.candidate_id !== member.candidate_id));
      setPools((list) => list.map((p) => (p.id === active.id ? { ...p, member_count: Math.max(0, p.member_count - 1) } : p)));
      toast(`Removed ${member.name || "candidate"}`);
    } catch (err) {
      toast(errorText(err, "Could not remove the candidate."));
    }
  }

  function message(member: PoolMember) {
    let text = `Hi ${member.name.split(" ")[0] || "there"}, `;
    openModal(
      `Message ${member.name || "candidate"}`,
      <div className="field">
        <label htmlFor="poolMsg">Message</label>
        <textarea id="poolMsg" defaultValue={text} maxLength={2000} onChange={(e) => { text = e.target.value; }} />
      </div>,
      "Send",
      async () => {
        try {
          await sendDirectMessage(member.candidate_id, text);
          toast("Message sent");
        } catch (err) {
          toast(errorText(err, "Could not send the message."));
        }
      }
    );
  }

  const q = query.trim().toLowerCase();
  const shown = q
    ? members.filter((m) => [m.name, m.email, m.course, m.university, ...m.skills].join(" ").toLowerCase().includes(q))
    : members;

  if (!isApiEnabled) {
    return (
      <div>
        <div className="dpane-h"><div><h2>Talent pools</h2><p>Save strong candidates for roles you haven't posted yet.</p></div></div>
        <div className="catalog-state">Talent pools need the BrighterWorks API. Connect the backend to use them.</div>
      </div>
    );
  }

  return (
    <div>
      <div className="dpane-h">
        <div>
          <h2>Talent pools</h2>
          <p>Keep promising candidates in named lists for future roles. Add people from an applicant's Evaluation tab or from referrals.</p>
        </div>
        <button type="button" className="btn btn-sm" onClick={() => dashGo("talent-search")}>
          <Icon name="search" size={13} /> Talent search
        </button>
      </div>

      {state === "loading" && <div className="catalog-state">Loading talent pools…</div>}
      {state === "error" && (
        <div className="catalog-state catalog-state-error">{error} <button type="button" className="btn btn-sm" onClick={load}>Retry</button></div>
      )}

      {state === "ready" && (
        <div className="dsplit lead">
          <div className="tstack">
            <div className="panel">
              <div className="ph"><span className="lbl ink">Pools · {pools.length}</span></div>
              <div className="pb" style={{ display: "grid", gap: "6px" }}>
                {pools.length === 0 && <p className="muted">No pools yet. Create one below — for example “Data interns 2027”.</p>}
                {pools.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => setActiveId(p.id)}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: "8px",
                      padding: "10px 12px",
                      textAlign: "left",
                      borderRadius: "var(--r-sm)",
                      border: `1px solid ${p.id === activeId ? "var(--blue)" : "var(--rule)"}`,
                      background: p.id === activeId ? "var(--blue-tint)" : "var(--white)",
                    }}
                  >
                    <span style={{ minWidth: 0 }}>
                      <b style={{ display: "block", fontSize: "var(--fs-md)" }}>{p.name}</b>
                      {p.description && <span className="tsub" style={{ display: "block", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{p.description}</span>}
                    </span>
                    <span className="tg">{p.member_count}</span>
                  </button>
                ))}
              </div>
            </div>
            <form className="panel" onSubmit={create}>
              <div className="ph"><span className="lbl ink">New pool</span></div>
              <div className="pb form">
                <div className="field">
                  <label htmlFor="npName">Name</label>
                  <input id="npName" value={form.name} maxLength={80} placeholder="Design interns 2027" onChange={(e) => setForm({ ...form, name: e.target.value })} />
                </div>
                <div className="field">
                  <label htmlFor="npDesc">Description</label>
                  <textarea id="npDesc" value={form.description} maxLength={500} placeholder="Strong portfolios to contact when the summer cohort opens." onChange={(e) => setForm({ ...form, description: e.target.value })} />
                </div>
                <button type="submit" className="btn btn-sm btn-blue" disabled={creating || !form.name.trim()}>
                  <Icon name="plus" size={13} /> {creating ? "Creating…" : "Create pool"}
                </button>
              </div>
            </form>
          </div>

          <div className="panel">
            {!active ? (
              <div className="pb" style={{ padding: "48px", textAlign: "center" }}>
                <Icon name="user-check" size={28} />
                <p className="muted" style={{ marginTop: "8px" }}>Select or create a pool to see its candidates.</p>
              </div>
            ) : (
              <>
                <div className="ph">
                  <div>
                    <b style={{ fontSize: "var(--fs-lg)" }}>{active.name}</b>
                    <div className="tsub">{active.member_count} candidate{active.member_count === 1 ? "" : "s"} · updated {formatDate(active.updated_at)}</div>
                  </div>
                  <div className="trow">
                    <input className="input" value={query} placeholder="Filter by name or skill" onChange={(e) => setQuery(e.target.value)} style={{ width: "200px" }} />
                    <button type="button" className="btn btn-sm btn-ghost" onClick={() => edit(active)}>Edit</button>
                    <button type="button" className="btn btn-sm btn-ghost" onClick={() => remove(active)}><Icon name="trash" size={13} /></button>
                  </div>
                </div>
                {membersState === "loading" ? (
                  <div className="pb muted" style={{ padding: "40px", textAlign: "center" }}>Loading candidates…</div>
                ) : shown.length === 0 ? (
                  <div className="pb" style={{ padding: "40px", textAlign: "center" }}>
                    <p className="muted">{members.length ? "No candidates match this filter." : "This pool is empty. Open an applicant and tick this pool under “Talent pools”."}</p>
                  </div>
                ) : (
                  <div style={{ overflowX: "auto" }}>
                    <table className="dtable" style={{ width: "100%", borderCollapse: "collapse" }}>
                      <thead>
                        <tr>
                          <th>Candidate</th>
                          <th>Study</th>
                          <th>Skills</th>
                          <th>Note</th>
                          <th>Added</th>
                          <th className="act" />
                        </tr>
                      </thead>
                      <tbody>
                        {shown.map((m) => {
                          const verified = new Set(m.verified_skills.map((v) => v.skill));
                          return (
                            <tr key={m.candidate_id}>
                              <td className="who"><b>{m.name || "Candidate"}</b><span>{m.email}</span></td>
                              <td className="who"><b style={{ fontWeight: 500 }}>{m.course || "—"}</b><span>{[m.university, m.year].filter(Boolean).join(" · ")}</span></td>
                              <td>
                                <div className="skill-chips">
                                  {m.verified_skills.map((v) => (
                                    <span key={v.skill} className="tg green" title={`Verified · ${v.score}%`}><Icon name="shield-check" size={10} /> {v.skill}</span>
                                  ))}
                                  {m.skills.filter((s) => !verified.has(s)).slice(0, 4).map((s) => (
                                    <span key={s} className="skill-chip">{s}</span>
                                  ))}
                                </div>
                              </td>
                              <td style={{ maxWidth: "220px", color: "var(--ink-2)" }}>{m.note || <span className="tsub">—</span>}</td>
                              <td className="num">{formatDate(m.added_at)}<div className="tsub">{SOURCE_LABEL[m.source] || m.source}</div></td>
                              <td className="act">
                                <button type="button" className="btn btn-sm btn-ghost" onClick={() => message(m)} title="Message"><Icon name="send" size={13} /></button>
                                <button type="button" className="btn btn-sm btn-ghost" onClick={() => removeMember(m)} title="Remove from pool"><Icon name="x" size={13} /></button>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
