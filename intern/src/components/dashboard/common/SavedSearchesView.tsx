"use client";

import React, { useEffect, useState } from "react";
import { SavedSearchDto } from "../../../types";
import {
  fetchSavedSearches,
  createSavedSearch,
  deleteSavedSearch,
  fetchSavedSearchMatches,
} from "../../../lib/api";

export function SavedSearchesView() {
  const [items, setItems] = useState<SavedSearchDto[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [scope, setScope] = useState<"internship" | "job">("internship");
  const [q, setQ] = useState("");
  const [creating, setCreating] = useState(false);
  const [matches, setMatches] = useState<Record<string, any[]>>({});
  const [matchesLoading, setMatchesLoading] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchSavedSearches();
      setItems(data.items || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load saved searches");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setCreating(true);
    try {
      await createSavedSearch({
        name: name.trim(),
        scope,
        filters: q.trim() ? { q: q.trim() } : {},
        alerts_enabled: true,
      });
      setName("");
      setQ("");
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not create saved search");
    } finally {
      setCreating(false);
    }
  }

  async function handleDelete(id: string) {
    try {
      await deleteSavedSearch(id);
      setItems((prev) => prev.filter((x) => x.id !== id));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not delete");
    }
  }

  async function handleMatches(id: string) {
    setMatchesLoading(id);
    try {
      const data = await fetchSavedSearchMatches(id);
      setMatches((m) => ({ ...m, [id]: data.items || [] }));
    } catch {
      setMatches((m) => ({ ...m, [id]: [] }));
    } finally {
      setMatchesLoading(null);
    }
  }

  return (
    <>
      <div className="dpane-h">
        <div>
          <h2>Saved searches</h2>
          <p>Save the filters you use most and check new matches quickly.</p>
        </div>
      </div>
      <div className="panel">
        <div className="ph">
          <span className="lbl">Your searches</span>
          <span className="lbl">{items.length} saved</span>
        </div>
        <div className="pb" style={{ display: "grid", gap: 16 }}>
          <form onSubmit={handleCreate} style={{ display: "grid", gap: 10 }}>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              <input
                className="input"
                style={{ flex: "1 1 220px", minWidth: 0 }}
                placeholder="Name (e.g. Remote design internships)"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
              <select
                className="input"
                style={{ width: "auto", flex: "0 0 auto" }}
                value={scope}
                onChange={(e) => setScope(e.target.value as "internship" | "job")}
              >
                <option value="internship">Internships</option>
                <option value="job">Jobs</option>
              </select>
            </div>
            <input
              className="input"
              placeholder="Keyword (optional)"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
            <div>
              <button className="btn btn-sm btn-blue" type="submit" disabled={creating}>
                {creating ? "Saving…" : "Save search"}
              </button>
            </div>
          </form>

          {error && (
            <div style={{ color: "var(--red)", fontSize: "var(--fs-sm)" }}>{error}</div>
          )}

          {loading ? (
            <div style={{ color: "var(--muted)", fontSize: "var(--fs-sm)" }}>Loading…</div>
          ) : items.length === 0 ? (
            <div style={{ textAlign: "center", padding: "38px 20px" }}>
              <div style={{ fontSize: "var(--fs-lg)", fontWeight: 600 }}>No saved searches</div>
              <div style={{ marginTop: 4, fontSize: "var(--fs-sm)", color: "var(--muted)" }}>
                Create one above to track filters you use often.
              </div>
            </div>
          ) : (
            <div style={{ display: "grid", gap: 10 }}>
              {items.map((s) => (
                <div
                  key={s.id}
                  style={{ border: "1px solid var(--rule)", borderRadius: "var(--r-md)", padding: "12px 14px" }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
                    <div>
                      <div style={{ fontSize: "var(--fs-base)", fontWeight: 600, color: "var(--ink)" }}>{s.name}</div>
                      <div style={{ marginTop: 2, fontSize: "var(--fs-xs)", color: "var(--muted)" }}>
                        {s.scope} · {s.alerts_enabled ? "alerts on" : "alerts off"}
                      </div>
                    </div>
                    <div style={{ display: "flex", gap: 6 }}>
                      <button
                        className="btn btn-sm btn-ghost"
                        onClick={() => handleMatches(s.id)}
                        disabled={matchesLoading === s.id}
                      >
                        {matchesLoading === s.id ? "Loading…" : "View matches"}
                      </button>
                      <button className="btn btn-sm btn-ghost" onClick={() => handleDelete(s.id)}>
                        Delete
                      </button>
                    </div>
                  </div>
                  {matches[s.id] && (
                    <div style={{ marginTop: 10, borderTop: "1px solid var(--rule)", paddingTop: 10 }}>
                      {matches[s.id].length === 0 ? (
                        <div style={{ fontSize: "var(--fs-sm)", color: "var(--muted)" }}>No matches found.</div>
                      ) : (
                        <ul style={{ margin: 0, paddingLeft: 16, fontSize: "var(--fs-sm)", color: "var(--ink-2)", lineHeight: 1.7 }}>
                          {matches[s.id].slice(0, 10).map((m: any, i: number) => (
                            <li key={i}>{m.title || m.name || JSON.stringify(m)}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </>
  );
}
