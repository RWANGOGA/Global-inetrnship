"use client";

// Billing for staff members: a read-only view of their organisation's plan.
// Employees never pay; the organisation's owner or admins manage billing.
import React, { useCallback, useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import {
  fetchEmployerBillingUsage,
  fetchSubscription,
  isApiEnabled,
  type EmployerBillingUsage,
} from "../../../lib/api";

const STATUS: Record<string, { label: string; tone: string }> = {
  active: { label: "Active", tone: "green" },
  trialing: { label: "Trial", tone: "green" },
  past_due: { label: "Payment due", tone: "gold" },
  expired: { label: "Ended", tone: "gold" },
  cancelled: { label: "Cancelled", tone: "" },
};

function fmt(iso?: string | null) {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export function EmployeeBilling() {
  const { session, dashGo } = useApp();
  const [sub, setSub] = useState<any>(null);
  const [usage, setUsage] = useState<EmployerBillingUsage | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "none" | "error">("loading");

  const load = useCallback(async () => {
    if (!session?.org_id) {
      setState("none");
      return;
    }
    setState("loading");
    try {
      const [s, u] = await Promise.all([fetchSubscription(), fetchEmployerBillingUsage()]);
      setSub(s);
      setUsage(u);
      setState("ready");
    } catch {
      setState("error");
    }
  }, [session?.org_id]);

  useEffect(() => {
    if (isApiEnabled) void load();
    else setState("none");
  }, [load]);

  const plan = sub?.plan || "Free";
  const status = STATUS[usage?.status || sub?.status || "active"] || { label: usage?.status || "—", tone: "" };
  const limit = (n?: number) => (n === -1 ? "Unlimited" : n ?? "—");

  return (
    <div>
      <div className="dpane-h">
        <div>
          <h2>Billing</h2>
          <p>Your organisation&apos;s plan. Staff accounts are never charged.</p>
        </div>
        {state === "ready" && (
          <button type="button" className="btn btn-sm" onClick={load}>
            <Icon name="arrow" size={13} /> Refresh
          </button>
        )}
      </div>

      {state === "loading" && <div className="catalog-state">Loading your organisation&apos;s plan…</div>}
      {state === "error" && (
        <div className="catalog-state catalog-state-error">
          Couldn&apos;t load the plan. <button type="button" className="btn btn-sm" onClick={load}>Retry</button>
        </div>
      )}
      {state === "none" && (
        <div className="panel">
          <div className="pb">
            <div className="tnote">
              You&apos;re not part of an organisation yet, so there is nothing to bill. Accept an invitation from your
              employer on the Overview page to join their organisation.
            </div>
            <div className="trow" style={{ marginTop: "12px" }}>
              <button type="button" className="btn btn-sm btn-blue" onClick={() => dashGo("overview")}>Go to Overview</button>
            </div>
          </div>
        </div>
      )}

      {state === "ready" && (
        <>
          <div className="kpis">
            <div className="kpi"><b>{plan}</b><span className="lbl">Organisation plan</span></div>
            <div className="kpi"><b style={{ fontSize: "22px" }}><span className={`tg ${status.tone}`}>{status.label}</span></b><span className="lbl">Status</span></div>
            <div className="kpi"><b style={{ fontSize: "22px" }}>{plan === "Free" ? "—" : fmt(sub?.current_period_end)}</b><span className="lbl">{sub?.cancel_at_period_end ? "Ends on" : "Paid until"}</span></div>
            <div className="kpi"><b>Free</b><span className="lbl">Your cost as staff</span></div>
          </div>

          <div className="dgrid2">
            <div className="panel">
              <div className="ph"><span className="lbl">What the plan allows</span></div>
              <div className="pb">
                <dl className="kv" style={{ gridTemplateColumns: "1fr 1fr" }}>
                  <div><dt className="lbl">Internships open</dt><dd>{`${usage?.current_placements ?? 0} of ${limit(usage?.placement_limit)}`}</dd></div>
                  <div><dt className="lbl">Jobs open</dt><dd>{`${usage?.current_jobs ?? 0} of ${limit(usage?.job_limit)}`}</dd></div>
                  <div><dt className="lbl">Billing cycle</dt><dd>{plan === "Free" ? "—" : sub?.billing_cycle || "—"}</dd></div>
                  <div><dt className="lbl">Since</dt><dd>{plan === "Free" ? "—" : fmt(sub?.since)}</dd></div>
                </dl>
              </div>
            </div>
            <div className="panel">
              <div className="ph"><span className="lbl">Who manages billing</span></div>
              <div className="pb tstack" style={{ gap: "10px" }}>
                <p className="tsub" style={{ fontSize: "var(--fs-sm)" }}>
                  Upgrades, payments, invoices and cancellations are handled by your organisation&apos;s owner or admins.
                  If postings are hitting the plan limit, ask them to upgrade.
                </p>
                {(usage?.status === "past_due" || usage?.status === "expired") && (
                  <div className="tnote warn">
                    {usage?.status === "past_due"
                      ? "Your organisation's plan is waiting for payment. Let an owner or admin know."
                      : "Your organisation's paid period has ended; Free limits apply until it is renewed."}
                  </div>
                )}
                <button type="button" className="btn btn-sm" onClick={() => dashGo("messages")}>
                  <Icon name="send" size={13} /> Message your team
                </button>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

export default EmployeeBilling;
