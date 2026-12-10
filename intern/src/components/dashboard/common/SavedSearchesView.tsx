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
    <section className="card">
      <div className="card-header">
        <div className="card-title">Saved searches</div>
        <div className="card-subtitle">Save filters and check matches quickly.</div>
      </div>
      <div style={{ padding: 16 }}>
        <form onSubmit={handleCreate} style={{ display: "grid", gap: 10, marginBottom: 16 }}>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            <input
              className="input"
              style={{ flex: "1 1 200px", minWidth: 0 }}
              placeholder="Name (e.g. Remote design internships)"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <select className="input" style={{ width: "auto" }} value={scope} onChange={(e) => setScope(e.target.value as any)}>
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

        {error && <div style={{ color: "var(--red)", fontSize: 13, marginBottom: 12 }}>{error}</div>}
        {loading ? (
          <div style={{ color: "var(--muted)", fontSize: 13 }}>Loading…</div>
        ) : items.length === 0 ? (
          <div className="empty" style={{ padding: 16 }}>
            <div className="empty-title">No saved searches</div>
            <div className="empty-text">Create one above to track filters you use often.</div>
          </div>
        ) : (
          <div style={{ display: "grid", gap: 12 }}>
            {items.map((s) => (
              <div key={s.id} style={{ border: "1px solid var(--rule)", borderRadius: "var(--r-md)", padding: 12 }}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                  <div>
                    <div style={{ fontWeight: 600 }}>{s.name}</div>
                    <div style={{ fontSize: 12, color: "var(--muted)" }}>{s.scope} · {s.alerts_enabled ? "alerts on" : "alerts off"}</div>
                  </div>
                  <div style={{ display: "flex", gap: 6 }}>
                    <button className="btn btn-sm btn-ghost" onClick={() => handleMatches(s.id)} disabled={matchesLoading === s.id}>
                      {matchesLoading === s.id ? "Loading…" : "View matches"}
                    </button>
                    <button className="btn btn-sm btn-ghost" onClick={() => handleDelete(s.id)}>Delete</button>
                  </div>
                </div>
                {matches[s.id] && (
                  <div style={{ marginTop: 10, borderTop: "1px solid var(--rule)", paddingTop: 10 }}>
                    {matches[s.id].length === 0 ? (
                      <div style={{ fontSize: 12, color: "var(--muted)" }}>No matches found.</div>
                    ) : (
                      <ul style={{ margin: 0, paddingLeft: 16, fontSize: 13 }}>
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
    </section>
  );
}
