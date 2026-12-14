"use client";

import React, { useCallback, useEffect, useState } from "react";
import type { Placement } from "../../../types";
import { useApp } from "../../../context/AppContext";
import { fetchAdminPlacements, isApiEnabled, updatePlacementRequirementsApi } from "../../../lib/api";

// Courses are left alone: a generic course list would block every student.
const TEMPLATE = {
  grade: "Second Class Upper",
  docs: ["Transcript", "CV", "Recommendation letter"],
  testimonial: false,
};

export function AdminRequirements() {
  const { placements, getOrg, setPlacements, editRequirements, toast, openModal, closeModal, dashGo } = useApp();
  const [applying, setApplying] = useState(false);
  const [rows, setRows] = useState<Placement[] | null>(null);

  // The public catalogue holds approved listings only; the admin list also
  // has those waiting for review, so the bar can be set before approval.
  useEffect(() => {
    if (!isApiEnabled) return;
    let cancelled = false;
    (async () => {
      const all: Placement[] = [];
      for (let page = 1; page <= 20; page++) {
        const res = await fetchAdminPlacements({ page, pageSize: 100 });
        all.push(...res.items);
        if (all.length >= res.total || res.items.length === 0) break;
      }
      if (!cancelled) setRows(all);
    })().catch(() => {
      if (!cancelled) setRows(null);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const list = (rows ?? placements).filter(
    (p) => p.reviewStatus === "approved" || p.reviewStatus === "pending_review"
  );
  const replaceRow = useCallback((updated: Placement) => {
    setRows((prev) => (prev ? prev.map((x) => (x.id === updated.id ? updated : x)) : prev));
  }, []);

  const runTemplate = useCallback(async () => {
    setApplying(true);
    let saved = 0;
    const failed: string[] = [];
    for (const p of list) {
      try {
        const updated = isApiEnabled
          ? await updatePlacementRequirementsApi(p.id, TEMPLATE)
          : { ...p, ...TEMPLATE };
        setPlacements((prev) => prev.map((x) => (x.id === p.id ? updated : x)));
        replaceRow(updated);
        saved += 1;
      } catch {
        failed.push(p.title);
      }
    }
    setApplying(false);
    closeModal();
    toast(
      failed.length
        ? `Template saved on ${saved} placements · failed: ${failed.join(", ")}`
        : `Requirement template saved on ${saved} placements`
    );
  }, [list, setPlacements, replaceRow, toast, closeModal]);

  const applyTemplate = useCallback(() => {
    if (!list.length) {
      toast("No placements to apply a template to");
      return;
    }
    openModal(
      "Apply requirement template",
      <p>
        Sets minimum grade <b>{TEMPLATE.grade}</b>, documents{" "}
        <b>{TEMPLATE.docs.join(", ")}</b> and no testimonial on all {list.length} listed
        placements. Courses are not changed. Students who already applied and no longer
        qualify are flagged for the employer.
      </p>,
      "Apply to all",
      runTemplate
    );
  }, [list, openModal, runTemplate, toast]);

  return (
    <>
      <div className="dpane-h">
        <div>
          <h2>Requirements</h2>
          <p>
            Eligible courses, minimum grade, documents and testimonial rule —
            per placement
          </p>
          <span className="lbl" style={{ display: "block", marginTop: "8px" }}>
            {list.length} placement{list.length === 1 ? "" : "s"} listed · approved and in review
          </span>
        </div>
        <button
          type="button"
          className="btn btn-sm"
          onClick={applyTemplate}
          disabled={!list.length || applying}
        >
          {applying ? "Applying…" : "Apply a template"}
        </button>
      </div>

      {list.length === 0 ? (
        <div className="panel">
          <div className="pb">
            <p className="muted">
              No placements yet. Once an employer submits one it appears here,
              so you can set its requirements before approving it.
            </p>
          </div>
        </div>
      ) : (
        <div className="reqgrid">
          {list.map((p) => {
            const o = getOrg(p.orgId) ?? p.org;
            return (
              <div key={p.id} className="reqcard">
                <div className="rh">
                  <div>
                    <span className="lbl">
                      {[o?.type, p.deadline].filter(Boolean).join(" · ")}
                    </span>
                    <h3 style={{ marginTop: "6px" }}>{p.title}</h3>
                    <div className="org">{o?.name}</div>
                  </div>
                  <div style={{ display: "flex", gap: "6px", flexWrap: "wrap", justifyContent: "flex-end" }}>
                    {p.reviewStatus === "pending_review" && (
                      <button type="button" className="tg gold" style={{ cursor: "pointer", border: 0 }} onClick={() => dashGo("placements")}
                        title="Approve or reject it in Placements">
                        Waiting for approval →
                      </button>
                    )}
                    <span className={`tg${p.testimonial ? " gold" : ""}`}>
                      {p.testimonial ? "Testimonial" : "No testimonial"}
                    </span>
                  </div>
                </div>

                <div style={{ marginTop: "10px" }}>
                  <div className="reqrow">
                    <div className="k">Courses</div>
                    <div className="doclist">
                      {p.courses.length ? (
                        p.courses.map((c) => (
                          <span key={c} className="doc">
                            {c}
                          </span>
                        ))
                      ) : (
                        <span className="muted">None set</span>
                      )}
                    </div>
                  </div>

                  {p.skillsRequired?.length ? (
                    <div className="reqrow">
                      <div className="k">Skills</div>
                      <div className="doclist">
                        {p.skillsRequired.map((s) => (
                          <span key={s} className="doc">
                            {s}
                          </span>
                        ))}
                      </div>
                    </div>
                  ) : null}

                  <div className="reqrow">
                    <div className="k">Minimum grade</div>
                    <div>
                      <b>{p.grade || "—"}</b>
                    </div>
                  </div>

                  <div className="reqrow" style={{ borderBottom: 0 }}>
                    <div className="k">Documents</div>
                    <div className="doclist">
                      {p.docs.length ? (
                        p.docs.map((d) => (
                          <span key={d} className="doc">
                            {d}
                          </span>
                        ))
                      ) : (
                        <span className="muted">None set</span>
                      )}
                    </div>
                  </div>
                </div>

                <div className="reqfoot">
                  <span className="lbl">{p.applicants} applicants</span>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => editRequirements(p.id, p, replaceRow)}
                  >
                    Edit
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </>
  );
}
