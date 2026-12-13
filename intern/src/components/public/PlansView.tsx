"use client";

import React from "react";
import { useApp } from "../../context/AppContext";
import { PLANS } from "../../data";
import { Icon } from "../icons/Icons";

export function PlansView() {
  const { planSeg, setPlanSeg, go, session } = useApp();
  // Organisation plans are bought from the employer Billing page, which runs
  // the real checkout (card or mobile money) and owner/admin checks.
  const orgAction = (tier: string) => {
    if (tier === "Enterprise") return go("contact");
    if (session?.role === "employer") {
      window.location.hash = "#dashboard-employer-billing";
    } else {
      go("signin");
    }
  };
  // Candidate plans are bought from the candidate's own billing page.
  const candidateAction = () => {
    if (session && ["student", "jobseeker", "alumni"].includes(session.role)) {
      window.location.hash = `#dashboard-${session.role === "student" ? "student" : "jobseeker"}-billing`;
    } else {
      go("signin");
    }
  };
  const segs = Object.keys(PLANS);
  const data = PLANS[planSeg] || PLANS.candidates;

  return (
    <>
      <div className="phead">
        <div className="wrap">
          <div className="crumb">
            <a
              href="#home"
              onClick={(e) => {
                e.preventDefault();
                go("home");
              }}
              className="lbl"
            >
              Home
            </a>
            <span className="lbl">/</span>
            <span className="lbl ink">Plans</span>
          </div>
          <h1>
            Free where it should be.<br />
            Paid where it costs us.
          </h1>
          <p>
            Browsing is free for everyone. Candidates apply free up to a monthly allowance; organisations post free up to a limit and pay only for unlimited hiring.
          </p>
        </div>
      </div>

      <div className="wrap" style={{ paddingTop: "26px" }}>
        <div className="seg">
          {segs.map((k, i) => (
            <button
              key={k}
              type="button"
              className={k === planSeg ? "on" : ""}
              onClick={() => setPlanSeg(k)}
            >
              <span className="n">0{i + 1}</span>
              {PLANS[k].label}
            </button>
          ))}
        </div>
        <p style={{ fontSize: "13px", color: "var(--ink-2)", marginBottom: "20px" }}>
          {data.intro}
        </p>

        <div className="tiers">
          {data.tiers.map((t) => (
            <div
              key={t.name}
              className={`tier ${t.kind === "dark" ? "dark" : ""}`}
            >
              {t.ribbon && <span className="ribbon">{t.ribbon}</span>}
              <div className="th">
                <span className={`lbl ${t.kind === "dark" ? "" : "ink"}`}>
                  {t.name}
                </span>
                {t.price === "$0" && <span className="tg">Free</span>}
              </div>
              <div className="price">
                {t.price} <small>{t.per}</small>
              </div>
              <p className="desc">{t.desc}</p>
              <ul>
                {t.features.map(([f, on], idx) => (
                  <li key={idx} className={on ? "" : "off"}>
                    <Icon name={on ? "check" : "x"} size={11} />
                    <span>{f}</span>
                  </li>
                ))}
              </ul>
              <div className="tier-cta">
                <button
                  type="button"
                  className={`btn btn-block ${t.kind === "dark" ? "btn-green" : ""}`}
                  onClick={() => (planSeg === "candidates" ? candidateAction() : orgAction(t.name))}
                >
                  {t.cta}
                </button>
              </div>
            </div>
          ))}
        </div>

        <div style={{ marginTop: "22px" }}>
          <div
            className="pt-row head"
            style={{
              display: "grid",
              gridTemplateColumns: "1.6fr 1fr 1fr 1fr",
              border: "1px solid var(--rule)",
            }}
          >
            <div>What changes</div>
            <div>{data.tiers[0].name}</div>
            <div>{data.tiers[1].name}</div>
            <div>{data.tiers[2].name}</div>
          </div>
          <div className="plan-table">
            {data.table.map(([k, a, b, c], idx) => (
              <div key={idx} className="pt-row">
                <div>
                  <b style={{ fontWeight: 600 }}>{k}</b>
                </div>
                <div className={a === "—" ? "no" : "yes"}>{a}</div>
                <div className={b === "—" ? "no" : "yes"}>{b}</div>
                <div className={c === "—" ? "no" : "yes"}>{c}</div>
              </div>
            ))}
          </div>
        </div>

        <div className="offers">
          <div className="offer">
            <span className="big">30</span>
            <b>Free applications a month</b>
            <p>
              For students and job seekers, internships and jobs together. Browsing and eligibility checks are always free.
            </p>
          </div>
          <div className="offer">
            <span className="big">3 + 3</span>
            <b>Free postings at a time</b>
            <p>
              Any organisation can keep three internships and three jobs open or in review without paying.
            </p>
          </div>
          <div className="offer">
            <span className="big">$0</span>
            <b>Staff are never charged</b>
            <p>
              Employees see their organisation&apos;s plan but never pay. Only owners and admins manage billing.
            </p>
          </div>
        </div>

        <div
          style={{
            display: "flex",
            gap: "10px",
            margin: "26px 0 60px",
            flexWrap: "wrap",
          }}
        >
          <button
            type="button"
            className="btn btn-blue"
            onClick={() => go("signin")}
          >
            Create an account
          </button>
          <button
            type="button"
            className="btn"
            onClick={() => go("contact")}
          >
            Ask about procurement
          </button>
        </div>
      </div>
    </>
  );
}
