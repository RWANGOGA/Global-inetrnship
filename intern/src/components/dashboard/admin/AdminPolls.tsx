"use client";

// Quick polls from the placement office to students, graduates and/or
// employers. People vote from their dashboard overview; results here update
// as votes come in.
import React, { useCallback, useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { isApiEnabled } from "../../../lib/api";
import {
  createPoll,
  deletePoll,
  errorText,
  fetchAdminPolls,
  fetchPollMeta,
  updatePoll,
  type AdminPoll,
  type PollAudience,
} from "../../../lib/talent";

const AUDIENCES: { key: PollAudience; label: string }[] = [
  { key: "student", label: "Students" },
  { key: "jobseeker", label: "Graduates and job seekers" },
  { key: "employer", label: "Employers" },
];
const EMPTY = {
  question: "",
  options: ["", ""],
  audience: ["student"] as PollAudience[],
  courses: [] as string[],
  closes_at: "",
  results_to_voters: true,
  notify: true,
};

export function AdminPolls() {
  const { toast, openModal, closeModal } = useApp();
  const [polls, setPolls] = useState<AdminPoll[]>([]);
  const [courses, setCourses] = useState<string[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(EMPTY);
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [list, meta] = await Promise.all([fetchAdminPolls(), fetchPollMeta()]);
      setPolls(list);
      setCourses(meta.courses);
      setState("ready");
    } catch (e) {
      setError(errorText(e, "Unable to load polls."));
      setState("error");
    }
  }, []);

  useEffect(() => {
    if (isApiEnabled) void load();
  }, [load]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const options = form.options.map((o) => o.trim()).filter(Boolean);
    if (form.question.trim().length < 5) return setFormError("Write the question.");
    if (options.length < 2) return setFormError("Give at least two answers.");
    if (!form.audience.length) return setFormError("Choose who should see the poll.");
    setBusy(true);
    setFormError("");
    try {
      const p = await createPoll({
        question: form.question.trim(),
        options,
        audience_roles: form.audience,
        courses: form.courses,
        closes_at: form.closes_at || null,
        results_to_voters: form.results_to_voters,
        notify: form.notify,
      });
      toast(`Poll is live for ${p.audience_size} ${p.audience_size === 1 ? "person" : "people"}`);
      setForm(EMPTY);
      setShowForm(false);
      await load();
    } catch (err) {
      setFormError(errorText(err, "Could not create the poll."));
    } finally {
      setBusy(false);
    }
  }

  async function setStatus(p: AdminPoll, status: "open" | "closed") {
    try {
      await updatePoll(p.id, { status });
      toast(status === "closed" ? "Poll closed" : "Poll reopened");
      await load();
    } catch (e) {
      toast(errorText(e, "Could not update the poll."));
    }
  }

  function remove(p: AdminPoll) {
    openModal(
      "Delete this poll?",
      <p className="tsub" style={{ fontSize: "var(--fs-sm)" }}>“{p.question}” disappears for everyone. Nobody has voted yet.</p>,
      "Delete poll",
      async () => {
        try {
          await deletePoll(p.id);
          closeModal();
          toast("Poll deleted");
          await load();
        } catch (e) {
          toast(errorText(e, "Could not delete the poll."));
        }
      }
    );
  }

  const header = (
    <div className="dpane-h">
      <div>
        <h2>Polls</h2>
        <p>Ask students, graduates or employers one quick question. It appears on their dashboard overview.</p>
      </div>
      {state === "ready" && (
        <button type="button" className="btn btn-sm btn-blue" onClick={() => setShowForm((v) => !v)}>
          <Icon name={showForm ? "x" : "plus"} size={13} /> {showForm ? "Close form" : "New poll"}
        </button>
      )}
    </div>
  );

  if (!isApiEnabled) {
    return <div>{header}<div className="catalog-state">Polls need the BrighterWorks API.</div></div>;
  }

  const open = polls.filter((p) => p.status === "open");
  const votes = polls.reduce((n, p) => n + p.total_votes, 0);
  const withReach = polls.filter((p) => p.audience_size);
  const turnout = withReach.length ? Math.round(withReach.reduce((n, p) => n + p.turnout, 0) / withReach.length) : 0;
  const showCourses = form.audience.some((a) => a !== "employer");

  return (
    <div>
      {header}

      {state === "ready" && (
        <div className="kpis">
          <div className="kpi"><b>{open.length}</b><span className="lbl">Open polls</span></div>
          <div className="kpi"><b>{polls.length}</b><span className="lbl">Polls run</span></div>
          <div className="kpi"><b>{votes}</b><span className="lbl">Votes</span></div>
          <div className="kpi"><b>{withReach.length ? `${turnout}%` : "—"}</b><span className="lbl">Average turnout</span></div>
        </div>
      )}

      {showForm && (
        <div className="panel" style={{ marginBottom: "18px" }}>
          <div className="ph"><span className="lbl">New poll</span></div>
          <form className="pb form" onSubmit={save}>
            <div className="field">
              <label htmlFor="pollQ">Question</label>
              <input id="pollQ" value={form.question} maxLength={200} placeholder="Which workshop should we run next term?"
                onChange={(e) => setForm({ ...form, question: e.target.value })} />
            </div>
            <div className="field" style={{ marginTop: "12px" }}>
              <label>Answers (2–6)</label>
              <div style={{ display: "grid", gap: "8px" }}>
                {form.options.map((o, i) => (
                  <div key={i} className="trow" style={{ gap: "8px" }}>
                    <input aria-label={`Answer ${i + 1}`} value={o} maxLength={80} placeholder={`Answer ${i + 1}`} style={{ flex: 1 }}
                      onChange={(e) => setForm({ ...form, options: form.options.map((x, j) => (j === i ? e.target.value : x)) })} />
                    {form.options.length > 2 && (
                      <button type="button" className="btn btn-sm btn-ghost" aria-label={`Remove answer ${i + 1}`}
                        onClick={() => setForm({ ...form, options: form.options.filter((_, j) => j !== i) })}>
                        <Icon name="x" size={12} />
                      </button>
                    )}
                  </div>
                ))}
              </div>
              {form.options.length < 6 && (
                <button type="button" className="btn btn-sm" style={{ marginTop: "8px" }}
                  onClick={() => setForm({ ...form, options: [...form.options, ""] })}>
                  <Icon name="plus" size={12} /> Add answer
                </button>
              )}
            </div>
            <div className="field" style={{ marginTop: "12px" }}>
              <label>Who should see it</label>
              <div className="checks">
                {AUDIENCES.map((a) => (
                  <label key={a.key} htmlFor={`pollAud-${a.key}`}>
                    <input id={`pollAud-${a.key}`} type="checkbox" checked={form.audience.includes(a.key)}
                      onChange={() => setForm({ ...form, audience: form.audience.includes(a.key) ? form.audience.filter((x) => x !== a.key) : [...form.audience, a.key] })} />
                    {a.label}
                  </label>
                ))}
              </div>
            </div>
            {showCourses && courses.length > 0 && (
              <div className="field" style={{ marginTop: "12px" }}>
                <label>Only these courses (optional)</label>
                <div className="checks">
                  {courses.map((c) => (
                    <label key={c} htmlFor={`pollCourse-${c}`}>
                      <input id={`pollCourse-${c}`} type="checkbox" checked={form.courses.includes(c)}
                        onChange={() => setForm({ ...form, courses: form.courses.includes(c) ? form.courses.filter((x) => x !== c) : [...form.courses, c] })} />
                      {c}
                    </label>
                  ))}
                </div>
                <p className="tsub" style={{ fontSize: "var(--fs-xs)", margin: "6px 0 0" }}>Applies to students and graduates; employers always see it if chosen.</p>
              </div>
            )}
            <div className="row2" style={{ gap: "12px", marginTop: "12px", alignItems: "end" }}>
              <div className="field">
                <label htmlFor="pollCloses">Closing date (optional)</label>
                <input id="pollCloses" type="date" value={form.closes_at} onChange={(e) => setForm({ ...form, closes_at: e.target.value })} />
              </div>
              <div className="checks">
                <label htmlFor="pollShow">
                  <input id="pollShow" type="checkbox" checked={form.results_to_voters}
                    onChange={() => setForm({ ...form, results_to_voters: !form.results_to_voters })} />
                  Show results to people after they vote
                </label>
                <label htmlFor="pollNotify">
                  <input id="pollNotify" type="checkbox" checked={form.notify} onChange={() => setForm({ ...form, notify: !form.notify })} />
                  Send a notification
                </label>
              </div>
            </div>
            {formError && <div className="tnote err" style={{ marginTop: "10px" }}>{formError}</div>}
            <div className="trow" style={{ justifyContent: "flex-end", marginTop: "14px" }}>
              <button type="submit" className="btn btn-sm btn-blue" disabled={busy}>
                <Icon name="send" size={13} /> {busy ? "Publishing…" : "Publish poll"}
              </button>
            </div>
          </form>
        </div>
      )}

      {state === "loading" && <div className="catalog-state">Loading polls…</div>}
      {state === "error" && <div className="catalog-state catalog-state-error">{error} <button type="button" className="btn btn-sm" onClick={load}>Retry</button></div>}
      {state === "ready" && polls.length === 0 && !showForm && (
        <div className="catalog-state">No polls yet. Ask a quick question to find out what students, graduates or employers think.</div>
      )}

      {state === "ready" && polls.length > 0 && (
        <div className="dgrid2">
          {polls.map((p) => (
            <div className="panel" key={p.id}>
              <div className="ph">
                <span className="lbl">{p.audience_label}{p.courses.length ? ` · ${p.courses.join(", ")}` : ""}</span>
                <span className={`tg ${p.status === "open" ? "green" : "gold"}`}>{p.status}</span>
              </div>
              <div className="pb">
                <h3 style={{ margin: "0 0 12px", fontSize: "var(--fs-md)" }}>{p.question}</h3>
                <div style={{ display: "grid", gap: "10px" }}>
                  {p.results.map((r) => (
                    <div key={r.id} className="bar-row" style={{ gridTemplateColumns: "minmax(110px, 200px) 1fr 80px" }}>
                      <span>{r.text}</span>
                      <div className="bar-track"><div className="bar-fill" style={{ width: `${r.percent}%` }} /></div>
                      <span style={{ textAlign: "right" }}>{r.votes} · {r.percent}%</span>
                    </div>
                  ))}
                </div>
                {p.by_role.length > 1 && (
                  <p className="tsub" style={{ fontSize: "var(--fs-xs)", margin: "10px 0 0" }}>
                    {p.by_role.map((g) => `${g.role}: ${g.votes}`).join(" · ")}
                  </p>
                )}
                <div className="trow" style={{ justifyContent: "space-between", marginTop: "14px", gap: "10px", flexWrap: "wrap" }}>
                  <span className="tsub" style={{ fontSize: "var(--fs-xs)" }}>
                    {p.total_votes} of {p.audience_size} voted ({p.turnout}%){p.closes_at ? ` · closes ${p.closes_at}` : ""}
                    {!p.results_to_voters ? " · results hidden from voters" : ""}
                  </span>
                  <span className="trow" style={{ gap: "4px" }}>
                    {p.status === "open" ? (
                      <button type="button" className="btn btn-sm btn-ghost" onClick={() => setStatus(p, "closed")}>Close</button>
                    ) : (
                      <button type="button" className="btn btn-sm btn-ghost" onClick={() => setStatus(p, "open")}>Reopen</button>
                    )}
                    {p.total_votes === 0 && (
                      <button type="button" className="btn btn-sm btn-ghost" aria-label="Delete poll" onClick={() => remove(p)}>
                        <Icon name="trash" size={13} />
                      </button>
                    )}
                  </span>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default AdminPolls;
