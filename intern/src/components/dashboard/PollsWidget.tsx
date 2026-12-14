"use client";

// Polls from the placement office, shown at the top of the overview for the
// groups each poll is aimed at. Renders nothing when there are none.
import React, { useCallback, useEffect, useState } from "react";
import { useApp } from "../../context/AppContext";
import { isApiEnabled } from "../../lib/api";
import { errorText, fetchMyPolls, votePoll, type MyPoll } from "../../lib/talent";

function PollCard({ poll, onVoted }: { poll: MyPoll; onVoted: (p: MyPoll) => void }) {
  const { toast } = useApp();
  const [choice, setChoice] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const voted = !!poll.my_vote;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!choice) return;
    setBusy(true);
    try {
      onVoted(await votePoll(poll.id, choice));
      toast("Thanks — your vote is in");
    } catch (err) {
      toast(errorText(err, "Could not record your vote."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="panel" style={{ marginBottom: "18px" }}>
      <div className="ph">
        <span className="lbl">Quick poll · placement office</span>
        <span className={`tg ${voted ? "green" : poll.status === "open" ? "gold" : ""}`}>
          {voted ? "Voted" : poll.status === "open" ? (poll.closes_at ? `Open until ${poll.closes_at}` : "Open") : "Closed"}
        </span>
      </div>
      <div className="pb">
        <h3 style={{ margin: "0 0 12px", fontSize: "var(--fs-md)" }}>{poll.question}</h3>
        {!voted ? (
          <form onSubmit={submit}>
            <div className="checks" role="radiogroup" aria-label={poll.question}>
              {poll.options.map((o) => (
                <label key={o.id} htmlFor={`poll-${poll.id}-${o.id}`}>
                  <input id={`poll-${poll.id}-${o.id}`} type="radio" name={`poll-${poll.id}`} checked={choice === o.id}
                    onChange={() => setChoice(o.id)} />
                  {o.text}
                </label>
              ))}
            </div>
            <div className="trow" style={{ justifyContent: "space-between", marginTop: "12px", gap: "10px", flexWrap: "wrap" }}>
              <span className="tsub" style={{ fontSize: "var(--fs-xs)" }}>One vote each. You can't change it afterwards.</span>
              <button type="submit" className="btn btn-sm btn-blue" disabled={!choice || busy}>{busy ? "Sending…" : "Vote"}</button>
            </div>
          </form>
        ) : poll.results ? (
          <div style={{ display: "grid", gap: "10px" }}>
            {poll.results.map((r) => (
              <div key={r.id} className="bar-row" style={{ gridTemplateColumns: "minmax(120px, 220px) 1fr 70px" }}>
                <span style={{ fontWeight: r.id === poll.my_vote ? 700 : 400 }}>{r.text}{r.id === poll.my_vote ? " · your vote" : ""}</span>
                <div className="bar-track"><div className="bar-fill" style={{ width: `${r.percent}%` }} /></div>
                <span style={{ textAlign: "right" }}>{r.percent}%</span>
              </div>
            ))}
            <span className="tsub" style={{ fontSize: "var(--fs-xs)" }}>{poll.total_votes} vote{poll.total_votes === 1 ? "" : "s"} so far</span>
          </div>
        ) : (
          <p className="tsub" style={{ margin: 0, fontSize: "var(--fs-sm)" }}>
            Thanks — you voted “{poll.options.find((o) => o.id === poll.my_vote)?.text}”. The placement office will share what it decides.
          </p>
        )}
      </div>
    </div>
  );
}

export function PollsWidget() {
  const { session } = useApp();
  const [polls, setPolls] = useState<MyPoll[]>([]);

  const load = useCallback(async () => {
    try {
      setPolls(await fetchMyPolls());
    } catch {
      setPolls([]);
    }
  }, []);

  useEffect(() => {
    if (isApiEnabled && session) void load();
  }, [load, session]);

  // Unanswered open polls first; at most three on the overview.
  const shown = [...polls]
    .sort((a, b) => Number(!!a.my_vote) - Number(!!b.my_vote))
    .slice(0, 3);
  if (!shown.length) return null;
  return (
    <>
      {shown.map((p) => (
        <PollCard key={p.id} poll={p} onVoted={(u) => setPolls((prev) => prev.map((x) => (x.id === u.id ? u : x)))} />
      ))}
    </>
  );
}

export default PollsWidget;
