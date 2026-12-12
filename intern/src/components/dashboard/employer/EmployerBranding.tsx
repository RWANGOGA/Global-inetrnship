"use client";

import React, { useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { Branding, BrandingDraft, errorText, fetchMyBranding, formatDate, saveMyBranding } from "../../../lib/talent";

const SOCIALS: [string, string][] = [
  ["linkedin", "LinkedIn"],
  ["x", "X"],
  ["instagram", "Instagram"],
  ["facebook", "Facebook"],
  ["youtube", "YouTube"],
  ["github", "GitHub"],
];
// Swatches drawn from the platform palette so a brand accent never clashes
// with the dashboard; any hex is still accepted.
const SWATCHES = ["#BC2132", "#36660E", "#18181B", "#6B3FA0", "#8A6D1A", "#1D4ED8", "#0F766E"];

const EMPTY: BrandingDraft = {
  tagline: "",
  accent_color: "",
  logo_url: "",
  cover_url: "",
  website: "",
  headcount: "",
  founded: "",
  mission: "",
  values: [],
  perks: [],
  social: {},
  hiring_process: [],
};

function lines(value: string): string[] {
  return value.split("\n").map((v) => v.trim()).filter(Boolean);
}

export function BrandPreview({ brand, name, sector, loc, about }: { brand: BrandingDraft; name: string; sector?: string; loc?: string; about?: string }) {
  const accent = /^#[0-9A-Fa-f]{6}$/.test(brand.accent_color) ? brand.accent_color : undefined;
  return (
    <div className="panel">
      {brand.cover_url ? (
        <div style={{ height: "96px", background: `var(--paper-2) url(${brand.cover_url}) center/cover` }} />
      ) : null}
      <div className="brand-strip" style={{ borderRadius: 0, background: accent }} />
      <div className="pb tstack" style={{ padding: "18px" }}>
        <div className="trow" style={{ gap: "12px", alignItems: "center" }}>
          <span className="brand-logo" style={brand.logo_url ? { backgroundImage: `url(${brand.logo_url})` } : undefined}>
            {brand.logo_url ? "" : name.slice(0, 2).toUpperCase()}
          </span>
          <div style={{ minWidth: 0 }}>
            <b style={{ fontFamily: "var(--serif)", fontSize: "var(--fs-xl)", fontWeight: 800, letterSpacing: "-.015em", display: "block" }}>{name}</b>
            <span className="tsub">{[sector, loc, brand.headcount && `${brand.headcount} people`, brand.founded && `since ${brand.founded}`].filter(Boolean).join(" · ")}</span>
          </div>
        </div>
        {brand.tagline && <p style={{ fontSize: "var(--fs-lg)", fontWeight: 600, lineHeight: 1.4 }}>{brand.tagline}</p>}
        {(brand.mission || about) && <p style={{ fontSize: "var(--fs-base)", color: "var(--ink-2)", lineHeight: 1.65 }}>{brand.mission || about}</p>}
        {brand.values.length > 0 && (
          <div>
            <div className="lbl" style={{ marginBottom: "6px" }}>What we value</div>
            <div className="skill-chips">
              {brand.values.map((v) => (
                <span key={v} className="skill-chip" style={accent ? { borderColor: accent, color: "var(--ink)" } : undefined}>{v}</span>
              ))}
            </div>
          </div>
        )}
        {brand.perks.length > 0 && (
          <div>
            <div className="lbl" style={{ marginBottom: "6px" }}>Perks</div>
            <ul className="tlist">
              {brand.perks.map((p) => <li key={p}>{p}</li>)}
            </ul>
          </div>
        )}
        {brand.hiring_process.length > 0 && (
          <div>
            <div className="lbl" style={{ marginBottom: "6px" }}>How we hire</div>
            <ol className="steps">{brand.hiring_process.map((s) => <li key={s}><span>{s}</span></li>)}</ol>
          </div>
        )}
        {(brand.website || Object.keys(brand.social).length > 0) && (
          <div className="trow" style={{ borderTop: "1px solid var(--rule)", paddingTop: "10px" }}>
            {brand.website && <a className="btn btn-sm" href={brand.website} target="_blank" rel="noopener noreferrer"><Icon name="arrow" size={12} /> Website</a>}
            {SOCIALS.filter(([k]) => brand.social[k]).map(([k, label]) => (
              <a key={k} className="btn btn-sm btn-ghost" href={brand.social[k]} target="_blank" rel="noopener noreferrer">{label}</a>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export function EmployerBranding() {
  const { session, toast, isApiEnabled } = useApp();
  const [saved, setSaved] = useState<Branding | null>(null);
  const [draft, setDraft] = useState<BrandingDraft>(EMPTY);
  const [text, setText] = useState({ values: "", perks: "", hiring_process: "" });
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState("");

  function adopt(b: Branding) {
    setSaved(b);
    const { org_id, org_name, sector, loc, about, updated_at, completeness, ...rest } = b;
    setDraft(rest);
    setText({ values: b.values.join("\n"), perks: b.perks.join("\n"), hiring_process: b.hiring_process.join("\n") });
  }

  useEffect(() => {
    if (!isApiEnabled || session?.role !== "employer") return;
    fetchMyBranding()
      .then((b) => {
        adopt(b);
        setState("ready");
      })
      .catch((e) => {
        setError(errorText(e, "Could not load your employer brand."));
        setState("error");
      });
  }, [isApiEnabled, session]);

  const set = <K extends keyof BrandingDraft>(key: K, value: BrandingDraft[K]) => setDraft((d) => ({ ...d, [key]: value }));
  const setList = (key: "values" | "perks" | "hiring_process", value: string) => {
    setText((t) => ({ ...t, [key]: value }));
    set(key, lines(value));
  };

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setFormError("");
    try {
      const b = await saveMyBranding(draft);
      adopt(b);
      toast("Employer brand published");
    } catch (err) {
      setFormError(errorText(err, "Could not save. Check the highlighted fields."));
    } finally {
      setSaving(false);
    }
  }

  const dirty = saved ? JSON.stringify({ ...draft }) !== JSON.stringify((({ org_id, org_name, sector, loc, about, updated_at, completeness, ...r }) => r)(saved)) : false;

  if (!isApiEnabled) {
    return (
      <div>
        <div className="dpane-h"><div><h2>Employer brand</h2><p>How your organisation appears to candidates.</p></div></div>
        <div className="catalog-state">Employer branding needs the BrighterWorks API. Connect the backend to use it.</div>
      </div>
    );
  }

  return (
    <div>
      <div className="dpane-h">
        <div>
          <h2>Employer brand</h2>
          <p>Shown on your company page, postings and offer letters. Candidates read this before they apply.</p>
        </div>
        {saved && (
          <div className="trow">
            <div className={`ring ${saved.completeness >= 75 ? "green" : ""}`} style={{ ["--p" as any]: saved.completeness, width: "48px", height: "48px" }}>
              <span style={{ width: "38px", height: "38px", fontSize: "var(--fs-sm)" }}>{saved.completeness}%</span>
            </div>
            <span className="tsub" style={{ maxWidth: "140px" }}>Profile complete{saved.updated_at ? ` · saved ${formatDate(saved.updated_at)}` : ""}</span>
          </div>
        )}
      </div>

      {state === "loading" && <div className="catalog-state">Loading your employer brand…</div>}
      {state === "error" && <div className="catalog-state catalog-state-error">{error}</div>}

      {state === "ready" && saved && (
        <div className="dsplit">
          <form className="tstack" onSubmit={save}>
            <div className="panel">
              <div className="ph"><span className="lbl ink">Identity</span></div>
              <div className="pb form">
                <div className="field">
                  <label htmlFor="brTag">Tagline</label>
                  <input id="brTag" value={draft.tagline} maxLength={120} placeholder="Design tools used by 40,000 teams" onChange={(e) => set("tagline", e.target.value)} />
                </div>
                <div className="row2">
                  <div className="field">
                    <label htmlFor="brLogo">Logo URL</label>
                    <input id="brLogo" value={draft.logo_url} placeholder="https://…/logo.png" onChange={(e) => set("logo_url", e.target.value)} />
                  </div>
                  <div className="field">
                    <label htmlFor="brCover">Cover image URL</label>
                    <input id="brCover" value={draft.cover_url} placeholder="https://…/office.jpg" onChange={(e) => set("cover_url", e.target.value)} />
                  </div>
                </div>
                <div className="field">
                  <label>Accent colour</label>
                  <div className="trow">
                    {SWATCHES.map((c) => (
                      <button
                        key={c}
                        type="button"
                        aria-label={`Use ${c}`}
                        onClick={() => set("accent_color", c)}
                        style={{
                          width: "28px",
                          height: "28px",
                          borderRadius: "50%",
                          background: c,
                          border: draft.accent_color.toUpperCase() === c ? "2px solid var(--ink)" : "2px solid var(--white)",
                          boxShadow: "0 0 0 1px var(--rule-2)",
                        }}
                      />
                    ))}
                    <input
                      className="input"
                      value={draft.accent_color}
                      maxLength={7}
                      placeholder="#BC2132"
                      onChange={(e) => set("accent_color", e.target.value)}
                      style={{ width: "110px", fontFamily: "var(--mono)" }}
                      aria-label="Accent colour hex"
                    />
                    {draft.accent_color && <button type="button" className="btn btn-sm btn-ghost" onClick={() => set("accent_color", "")}>Clear</button>}
                  </div>
                  <span className="tsub">Used as a thin strip and highlights — the page keeps the BrighterWorks layout.</span>
                </div>
                <div className="row3">
                  <div className="field">
                    <label htmlFor="brWeb">Website</label>
                    <input id="brWeb" value={draft.website} placeholder="https://" onChange={(e) => set("website", e.target.value)} />
                  </div>
                  <div className="field">
                    <label htmlFor="brHead">Team size</label>
                    <input id="brHead" value={draft.headcount} maxLength={40} placeholder="11–50" onChange={(e) => set("headcount", e.target.value)} />
                  </div>
                  <div className="field">
                    <label htmlFor="brFounded">Founded</label>
                    <input id="brFounded" value={draft.founded} maxLength={10} placeholder="2019" onChange={(e) => set("founded", e.target.value)} />
                  </div>
                </div>
              </div>
            </div>

            <div className="panel">
              <div className="ph"><span className="lbl ink">Story and culture</span></div>
              <div className="pb form">
                <div className="field">
                  <label htmlFor="brMission">Mission</label>
                  <textarea id="brMission" value={draft.mission} maxLength={1200} placeholder="What you do, for whom, and why it matters — two or three sentences." onChange={(e) => set("mission", e.target.value)} />
                </div>
                <div className="row2">
                  <div className="field">
                    <label htmlFor="brValues">Values (one per line)</label>
                    <textarea id="brValues" value={text.values} placeholder={"Ship weekly\nWrite things down\nMentor generously"} onChange={(e) => setList("values", e.target.value)} />
                  </div>
                  <div className="field">
                    <label htmlFor="brPerks">Perks (one per line)</label>
                    <textarea id="brPerks" value={text.perks} placeholder={"Monthly transport stipend\nLaptop provided\nLearning budget"} onChange={(e) => setList("perks", e.target.value)} />
                  </div>
                </div>
                <div className="field">
                  <label htmlFor="brProcess">Hiring process (one step per line)</label>
                  <textarea id="brProcess" style={{ height: "118px" }} value={text.hiring_process} placeholder={"Application review — 5 working days\n30-minute call\nPaid task\nOffer"} onChange={(e) => setList("hiring_process", e.target.value)} />
                  <span className="tsub">Stating each step and its timing is the single most-requested detail from candidates.</span>
                </div>
              </div>
            </div>

            <div className="panel">
              <div className="ph"><span className="lbl ink">Social links</span></div>
              <div className="pb form">
                <div className="row2">
                  {SOCIALS.map(([key, label]) => (
                    <div className="field" key={key}>
                      <label htmlFor={`brSo-${key}`}>{label}</label>
                      <input
                        id={`brSo-${key}`}
                        value={draft.social[key] || ""}
                        placeholder="https://"
                        onChange={(e) => {
                          const next = { ...draft.social };
                          if (e.target.value) next[key] = e.target.value;
                          else delete next[key];
                          set("social", next);
                        }}
                      />
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {formError && <div className="tnote err" role="alert">{formError}</div>}
            <div className="tbar">
              <button type="button" className="btn btn-sm" disabled={!dirty || saving} onClick={() => adopt(saved)}>Discard changes</button>
              <button type="submit" className="btn btn-sm btn-blue" disabled={saving || !dirty}>
                <Icon name="save" size={13} /> {saving ? "Publishing…" : "Publish brand"}
              </button>
            </div>
          </form>

          <div className="tstack" style={{ position: "sticky", top: "72px" }}>
            <div className="lbl">Live preview</div>
            <BrandPreview brand={draft} name={saved.org_name} sector={saved.sector} loc={saved.loc} about={saved.about} />
          </div>
        </div>
      )}
    </div>
  );
}
