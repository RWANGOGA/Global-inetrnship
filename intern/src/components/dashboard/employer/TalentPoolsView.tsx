"use client";

import React, { useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import {
  createTalentPool,
  deleteTalentPool,
  fetchTalentPools,
  isApiEnabled,
  removeTalentPoolMember,
} from "../../../lib/api";
import type { TalentPoolDto } from "../../../types";
import { Icon } from "../../icons/Icons";

export function TalentPoolsView() {
  const { toast } = useApp();
  const [pools, setPools] = useState<TalentPoolDto[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const data = await fetchTalentPools();
      setPools(data.items || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load talent pools");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!isApiEnabled) {
      setLoading(false);
      return;
    }
    load();
  }, []);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    try {
      await createTalentPool({ name: name.trim(), description: description.trim() });
      setName("");
      setDescription("");
      await load();
      toast("Talent pool created");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not create the pool");
    } finally {
      setBusy(false);
    }
  }

  async function removeMember(poolId: string, userId: string) {
    try {
      await removeTalentPoolMember(poolId, userId);
      await load();
      toast("Candidate removed");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not remove the candidate");
    }
  }

  async function removePool(pool: TalentPoolDto) {
    if (!window.confirm(`Delete “${pool.name}”?`)) return;
    try {
      await deleteTalentPool(pool.id);
      setPools((prev) => prev.filter((p) => p.id !== pool.id));
      toast("Talent pool deleted");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not delete the pool");
    }
  }

  return (
    <>
      <div className="dpane-h">
        <div>
          <h2>Talent pools</h2>
          <p>Keep strong candidates warm for future openings.</p>
        </div>
        <span className="lbl">{pools.length} pools</span>
      </div>

      <div style={{ display: "grid", gap: 16 }}>
        <div className="panel">
          <div className="ph">
            <span className="lbl">New pool</span>
            <span className="lbl">Name required</span>
          </div>
          <form className="pb" onSubmit={create} style={{ display: "grid", gap: 10 }}>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              <input
                className="input"
                style={{ flex: "1 1 240px" }}
                placeholder="e.g. Design bench 2027"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
              <input
                className="input"
                style={{ flex: "2 1 280px" }}
                placeholder="What is this pool for? (optional)"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
              <button className="btn btn-sm btn-blue" type="submit" disabled={busy || !name.trim()}>
                <Icon name="plus" size={13} /> Create
              </button>
            </div>
            <p style={{ margin: 0, fontSize: "var(--fs-xs)", color: "var(--muted)" }}>
              Add candidates from an applicant's detail view, or from the shortlist.
            </p>
          </form>
        </div>

        {error && (
          <div className="panel">
            <div className="pb" style={{ color: "var(--red)" }}>{error}</div>
          </div>
        )}

        {loading ? (
          <div className="panel">
            <div className="pb" style={{ color: "var(--muted)" }}>Loading…</div>
          </div>
        ) : pools.length === 0 ? (
          <div className="panel">
            <div className="pb" style={{ textAlign: "center", padding: "34px 20px" }}>
              <div style={{ fontSize: "var(--fs-lg)", fontWeight: 600 }}>No pools yet</div>
              <div style={{ marginTop: 4, color: "var(--muted)" }}>
                Create one above, then add candidates you want to revisit.
              </div>
            </div>
          </div>
        ) : (
          pools.map((pool) => (
            <div className="panel" key={pool.id}>
              <div className="ph">
                <span className="lbl">{pool.name}</span>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <span className="lbl">{pool.members.length} candidates</span>
                  <button
                    type="button"
                    className="btn btn-sm btn-ghost"
                    onClick={() => removePool(pool)}
                  >
                    <Icon name="trash" size={12} /> Delete
                  </button>
                </div>
              </div>
              <div className="pb" style={{ display: "grid", gap: 10 }}>
                {pool.description && (
                  <p style={{ margin: 0, color: "var(--muted)" }}>{pool.description}</p>
                )}
                {pool.members.length === 0 ? (
                  <div style={{ fontSize: "var(--fs-sm)", color: "var(--muted)" }}>
                    No candidates in this pool yet.
                  </div>
                ) : (
                  pool.members.map((member, index) => (
                    <div
                      key={member.user_id}
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        gap: 10,
                        flexWrap: "wrap",
                        alignItems: "center",
                        paddingTop: index === 0 ? 0 : 8,
                        borderTop: index === 0 ? "none" : "1px solid var(--rule-2)",
                      }}
                    >
                      <div>
                        <div style={{ fontWeight: 600 }}>
                          {member.name || member.email}
                        </div>
                        <div style={{ fontSize: "var(--fs-xs)", color: "var(--muted)" }}>
                          {[member.course, member.university].filter(Boolean).join(" · ") ||
                            "Profile not completed"}
                        </div>
                        {member.verified_skills.length > 0 && (
                          <div style={{ display: "flex", gap: 5, flexWrap: "wrap", marginTop: 4 }}>
                            {member.verified_skills.map((skill) => (
                              <span key={skill} className="tg green">
                                <Icon name="check" size={9} /> {skill}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                      <button
                        type="button"
                        className="btn btn-sm btn-ghost"
                        onClick={() => removeMember(pool.id, member.user_id)}
                      >
                        Remove
                      </button>
                    </div>
                  ))
                )}
              </div>
            </div>
          ))
        )}
      </div>
    </>
  );
}
