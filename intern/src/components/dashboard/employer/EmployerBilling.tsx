"use client";

import React, { useCallback, useState, useEffect } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { Checkout } from "../common/checkout/Checkout";
import { InvoicePayment } from "../common/checkout/InvoicePayment";
import { BillingStatusBanner } from "../common/BillingStatusBanner";
import billingStyles from "../common/Billing.module.css";
import {
  fetchInvoices,
  fetchTransactions,
  fetchGateways,
  fetchSubscription,
  fetchEmployerBillingUsage,
  cancelSubscriptionApi,
  resumeSubscriptionApi,
  type InvoiceResponse,
  type TransactionResponse,
  type GatewayOption,
  type EmployerBillingUsage,
} from "../../../lib/api";
import { usePendingPaymentWatcher } from "../../../lib/pendingPayment";

const PLAN_PRICES: Record<string, { monthly: number; annual: number; limit: number }> = {
  Free: { monthly: 0, annual: 0, limit: 3 },
  Pro: { monthly: 3000, annual: 30000, limit: -1 },
  Enterprise: { monthly: 0, annual: 0, limit: -1 },
};

function formatCents(cents: number) {
  return `$${(cents / 100).toFixed(2)}`;
}
function formatDate(iso: string | null) {
  return iso ? new Date(iso).toLocaleDateString() : "—";
}
function getLimit(plan: string) {
  return PLAN_PRICES[plan]?.limit ?? 3;
}

export function EmployerBilling() {
  const { student, isApiEnabled, toast, applySubscription } = useApp();
  const [invoices, setInvoices] = useState<InvoiceResponse[]>([]);
  const [transactions, setTransactions] = useState<TransactionResponse[]>([]);
  const [gateways, setGateways] = useState<GatewayOption[]>([]);
  const [subscription, setSubscription] = useState<any>(null);
  const [placementUsage, setPlacementUsage] = useState<EmployerBillingUsage | null>(null);
  const [loading, setLoading] = useState(true);
  const [checkoutOpen, setCheckoutOpen] = useState(false);
  const [checkoutCycle, setCheckoutCycle] = useState<"monthly" | "annual">("monthly");
  const [selectedInvoice, setSelectedInvoice] = useState<InvoiceResponse | null>(null);
  const [canceling, setCanceling] = useState(false);
  const [resuming, setResuming] = useState(false);

  useEffect(() => {
    if (!isApiEnabled) {
      setInvoices([]);
      setTransactions([]);
      setGateways([]);
      setSubscription({ plan: "Free", billing_cycle: "monthly", status: "active", since: new Date().toISOString() });
      setPlacementUsage({
        plan: "Free",
        billing_cycle: "monthly",
        status: "active",
        current_period_start: null,
        current_period_end: null,
        seats: 1,
        current_placements: 0,
        placement_limit: 3,
        remaining_placements: 3,
      });
      setLoading(false);
      return;
    }
    loadData();
  }, [isApiEnabled, student]);

  const loadData = async () => {
    // Load each panel independently: a slow or failed usage query must not
    // wipe the plan back to Free in the UI.
    const [inv, txn, gw, sub, usage] = await Promise.allSettled([
      fetchInvoices(),
      fetchTransactions(),
      fetchGateways(),
      fetchSubscription(),
      fetchEmployerBillingUsage(),
    ]);
    if (inv.status === "fulfilled") setInvoices(Array.isArray(inv.value) ? inv.value : []);
    if (txn.status === "fulfilled") setTransactions(Array.isArray(txn.value) ? txn.value : []);
    if (gw.status === "fulfilled") setGateways(Array.isArray(gw.value) ? gw.value : []);
    if (sub.status === "fulfilled") {
      setSubscription(sub.value);
      // Keep the shared account plan in step with the authoritative record so
      // placement limits and banners flip as soon as billing loads or an
      // upgrade completes.
      if (sub.value) applySubscription(sub.value);
    }
    if (usage.status === "fulfilled") setPlacementUsage(usage.value);
    if ([inv, txn, gw, sub, usage].some((r) => r.status === "rejected")) {
      toast("Some billing data could not be loaded");
    }
    setLoading(false);
  };

  // Back from Flutterwave: ask the server whether the payment landed.
  const onPaymentResult = useCallback((outcome: "paid" | "pending" | "failed") => {
    if (outcome === "paid") toast("Payment received — your plan is up to date.");
    else if (outcome === "pending") toast("Payment is still being confirmed by Flutterwave. This page updates once it lands.");
    else toast("That invoice was cancelled, so the payment was not applied. Contact the placement office for a refund.");
    void loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  usePendingPaymentWatcher("employer", isApiEnabled, onPaymentResult);

  const handleUpgrade = (billingCycle: "monthly" | "annual") => {
    setCheckoutCycle(billingCycle);
    setCheckoutOpen(true);
  };

  const handleCancel = async () => {
    if (!confirm("Cancel at period end? You'll keep Pro features until then.")) return;
    setCanceling(true);
    try {
      await cancelSubscriptionApi();
      await loadData();
      toast("Cancellation scheduled at period end");
    } catch (e: any) { toast(e?.message || "Cancel failed"); }
    finally { setCanceling(false); }
  };

  const handleResume = async () => {
    setResuming(true);
    try {
      await resumeSubscriptionApi();
      await loadData();
      toast("Subscription resumed");
    } catch (e: any) { toast(e?.message || "Resume failed"); }
    finally { setResuming(false); }
  };

  const handlePayInvoice = (invoice: InvoiceResponse) => {
    setSelectedInvoice(invoice);
  };

  const subPlan = subscription?.plan || "Free";
  const subBilling = subscription?.billing_cycle || "monthly";
  const subStatus = subscription?.status || "active";
  const currentPlacements = placementUsage?.current_placements ?? 0;
  const placementLimit = placementUsage?.placement_limit ?? getLimit(subPlan);
  const remainingPlacements = placementUsage?.remaining_placements
    ?? (placementLimit === -1 ? null : Math.max(0, placementLimit - currentPlacements));
  const overdue = invoices.some((inv) => inv.status === "open" && inv.due_date && new Date(inv.due_date) < new Date());
  // Only the organisation's owner or admins may spend money; others see a read-only page.
  const canManage = placementUsage?.can_manage !== false;
  const openInvoice = invoices.find((invoice) => invoice.status === "open");
  const periodEnd = subscription?.current_period_end ? new Date(subscription.current_period_end) : null;
  const daysLeft = periodEnd ? Math.ceil((periodEnd.getTime() - Date.now()) / 86400000) : null;
  const canRenew = subPlan === "Pro" && subStatus === "active" && daysLeft !== null && daysLeft <= 7;
  const statusTone = subStatus === "active" ? "green" : subStatus === "past_due" || subStatus === "expired" ? "gold" : "";
  const jobLimit = placementUsage?.job_limit ?? placementLimit;
  const currentJobs = placementUsage?.current_jobs ?? 0;

  if (loading) {
    return <div className="dpane-h" style={{ padding: "24px", textAlign: "center" }}><p style={{ fontWeight: 600, color: "var(--ink)" }}>Loading billing…</p></div>;
  }

  if (checkoutOpen) {
    return (
      <Checkout
        initialPlan="Pro"
        initialBillingCycle={checkoutCycle}
        onClose={() => {
          setCheckoutOpen(false);
          void loadData();
        }}
      />
    );
  }

  return (
    <div className={`${billingStyles.page} ${billingStyles.employer}`}>
      <div className={`dpane-h ${billingStyles.header}`}>
      <div>
        <h2 className={billingStyles.title}>Billing</h2>
        <p className={billingStyles.description}>Manage your plan, invoices, and payment methods</p>
      </div>
      <button className="btn btn-sm" onClick={loadData} style={{ fontWeight: 600 }}><Icon name="arrow" size={12} /> Refresh</button>
      </div>

      {/* Billing status banner */}
      <BillingStatusBanner
        plan={subPlan}
        status={subStatus}
        overdue={overdue}
        onUpgrade={canManage ? () => {
          if (openInvoice) {
            handlePayInvoice(openInvoice);
          } else {
            handleUpgrade(subBilling === "annual" ? "annual" : "monthly");
          }
        } : undefined}
      />

      {!canManage && (
        <div className="tnote" style={{ marginBottom: "16px" }}>
          You can see your organisation&apos;s plan and invoices. Only the owner or an admin can upgrade, pay or cancel.
        </div>
      )}
      {subStatus === "past_due" && openInvoice && (
        <div className="tnote warn" style={{ marginBottom: "16px" }}>
          Your {subPlan} plan is waiting for payment of invoice {openInvoice.invoice_number}. Paid features switch on as soon as it is paid.
        </div>
      )}
      {subStatus === "expired" && (
        <div className="tnote warn" style={{ marginBottom: "16px" }}>
          Your {subPlan} period ended{periodEnd ? ` on ${periodEnd.toLocaleDateString()}` : ""}. Free limits apply until you renew; nothing was deleted.
        </div>
      )}

      {/* Current plan */}
      <div className="panel" style={{ marginBottom: "20px", overflow: "hidden" }}>
        <div className="ph"><span className="lbl blue">Current plan</span></div>
        <div className="pb" style={{ padding: "16px 20px 20px" }}>
          <div className={billingStyles.employerPlanGrid} style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 220px), 1fr))", alignItems: "start" }}>
            <div style={{ minWidth: 0 }}>
              <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "8px", flexWrap: "wrap" }}>
                <h3 className={billingStyles.employerPlanTitle}>{subPlan}</h3>
                <span className={`tg ${statusTone}`} style={{ fontSize: "10px", padding: "3px 8px", fontWeight: 700 }}>{subStatus === "past_due" ? "payment due" : subStatus}</span>
              </div>
              <p style={{ color: "var(--ink-2)", margin: "0 0 12px", fontSize: "12px", fontWeight: 500 }}>{subPlan === "Free" ? "Free tier — 3 placement limit" : subPlan === "Pro" ? `Pro — ${subBilling} billing · $${subBilling === "monthly" ? "30" : "300"}/${subBilling === "monthly" ? "mo" : "yr"}` : "Enterprise — custom pricing"}</p>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "14px", fontSize: "12px", color: "var(--ink-2)", fontWeight: 500 }}>
                {subscription?.current_period_start && <span>Period: {new Date(subscription.current_period_start).toLocaleDateString()} – {subscription.current_period_end ? new Date(subscription.current_period_end).toLocaleDateString() : "—"}</span>}
                {subscription?.cancel_at_period_end && <span style={{ color: "var(--red)", fontWeight: 700 }}>Cancels at period end</span>}
                {subPlan === "Free" && subscription?.since && <span>Free since {subscription.since}</span>}
              </div>
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: "10px", minWidth: 0 }}>
              {!canManage ? (
                <p className={billingStyles.employerNote}>Ask your organisation&apos;s owner or an admin to change the plan.</p>
              ) : subPlan === "Free" || subStatus === "expired" ? (
                <>
                  <button className="btn btn-sm btn-blue" onClick={() => handleUpgrade("monthly")} style={{ width: "100%", fontWeight: 700, fontSize: "11.5px" }}>{subStatus === "expired" ? "Renew" : "Upgrade to"} Pro — $30/mo</button>
                  <button className="btn btn-sm btn-ghost" onClick={() => handleUpgrade("annual")} style={{ width: "100%", fontWeight: 700, fontSize: "11.5px" }}>{subStatus === "expired" ? "Renew" : "Upgrade to"} Pro — $300/yr (save 17%)</button>
                </>
              ) : subPlan === "Pro" ? (
                <>
                  {subStatus === "past_due" && openInvoice && (
                    <button className="btn btn-sm btn-blue" onClick={() => handlePayInvoice(openInvoice)} style={{ width: "100%", fontWeight: 700, fontSize: "11.5px" }}>Pay invoice to activate</button>
                  )}
                  {canRenew && !subscription?.cancel_at_period_end && (
                    <button className="btn btn-sm btn-blue" onClick={() => handleUpgrade(subBilling === "annual" ? "annual" : "monthly")} style={{ width: "100%", fontWeight: 700, fontSize: "11.5px" }}>Renew now — {daysLeft} day{daysLeft === 1 ? "" : "s"} left</button>
                  )}
                  {subscription?.cancel_at_period_end ? (
                    <button className="btn btn-sm btn-blue" onClick={handleResume} disabled={resuming || subStatus !== "active"} style={{ width: "100%", fontWeight: 700, fontSize: "11.5px" }}>{resuming ? "Resuming…" : "Resume subscription"}</button>
                  ) : (
                    <button className="btn btn-sm btn-ghost" onClick={handleCancel} disabled={subStatus === "cancelled" || canceling} style={{ width: "100%", fontWeight: 700, fontSize: "11.5px" }}>{canceling ? "Cancelling…" : "Cancel at period end"}</button>
                  )}
                  <p className={billingStyles.employerNote}>Enterprise plans require a custom quote and aren’t available in self-serve checkout.</p>
                </>
              ) : (
                <button className="btn btn-sm btn-ghost" disabled style={{ width: "100%", fontWeight: 700, fontSize: "11.5px" }}>Enterprise plan active</button>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Placement usage */}
      <div className="panel" style={{ marginBottom: "20px", overflow: "hidden" }}>
        <div className="ph"><span className="lbl blue">Placement usage</span></div>
        <div className="pb" style={{ padding: "16px 20px 20px" }}>
          <div className={billingStyles.employerMetricGrid}>
            <div className={billingStyles.employerMetric} style={{ background: "var(--blue-tint)" }}>
              <div className={billingStyles.employerMetricLabel}>Internships (open or in review)</div>
              <div className={billingStyles.employerMetricValue} style={{ color: "var(--blue)" }}>{currentPlacements}</div>
            </div>
            <div className={billingStyles.employerMetric} style={{ background: subPlan === "Free" ? "var(--blue-tint)" : "var(--green-tint)" }}>
              <div className={billingStyles.employerMetricLabel} style={{ color: subPlan === "Free" ? "var(--blue)" : "var(--green)" }}>Limit</div>
              <div className={billingStyles.employerMetricValue} style={{ color: subPlan === "Free" ? "var(--blue)" : "var(--green)" }}>{placementLimit === -1 ? "Unlimited" : placementLimit}</div>
            </div>
            <div className={billingStyles.employerMetric}>
              <div className={billingStyles.employerMetricLabel}>Remaining</div>
              <div className={billingStyles.employerMetricValue} style={{ color: placementLimit === -1 ? "var(--green)" : "var(--ink)" }}>{remainingPlacements === null ? "∞" : remainingPlacements}</div>
            </div>
            <div className={billingStyles.employerMetric} style={{ background: "var(--blue-tint)" }}>
              <div className={billingStyles.employerMetricLabel}>Jobs (open or in review)</div>
              <div className={billingStyles.employerMetricValue} style={{ color: "var(--blue)" }}>{currentJobs}<span style={{ fontSize: "14px", color: "var(--muted)" }}> / {jobLimit === -1 ? "∞" : jobLimit}</span></div>
            </div>
          </div>
          {(subPlan === "Free" || subStatus === "expired") && (
            <div className={billingStyles.employerUpsell}>
              <p style={{ margin: "0 0 6px", fontSize: "12px", color: "var(--blue)", fontWeight: 700 }}><strong>Free plan: 3 internships and 3 jobs open or in review at a time</strong></p>
              {canManage && <button className="btn btn-sm btn-blue" onClick={() => handleUpgrade("monthly")} style={{ fontWeight: 700, fontSize: "11.5px" }}>Upgrade to Pro for unlimited postings</button>}
            </div>
          )}
        </div>
      </div>

      {/* Payment methods */}
      <div className="panel" style={{ marginBottom: "20px", overflow: "hidden" }}>
        <div className="ph"><span className="lbl blue">Available payment gateways</span></div>
        <div className="pb" style={{ padding: "16px 20px 20px" }}>
          <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
            {Array.isArray(gateways) && gateways.length > 0 ? gateways.map((g) => (
              <div key={g.id} style={{ display: "flex", alignItems: "center", gap: "10px", padding: "10px 14px", border: "1px solid var(--rule)", borderRadius: "var(--r-md)", background: "var(--paper)" }}>
                <div style={{ color: "var(--blue)" }}><Icon name="brief" size={12} /></div>
                <div style={{ fontSize: "12.5px", fontWeight: 600, color: "var(--ink)", fontFamily: "var(--sans)" }}>{g.name}</div>
                <span style={{ fontSize: "10px", color: "var(--muted)", fontFamily: "var(--mono)", textTransform: "uppercase", letterSpacing: "0.1em" }}>{g.currencies.join(", ")}</span>
              </div>
            )) : (<span className="lbl blue" style={{ fontSize: "11px", fontWeight: 700 }}>No payment gateways available</span>)}
          </div>
          <p style={{ fontSize: "11px", color: "var(--muted)", marginTop: "10px" }}>Choose a gateway during checkout. Saved payment methods are managed in the payment step.</p>
        </div>
      </div>

      {/* Invoices */}
      <div className="panel" style={{ marginBottom: "20px", overflow: "hidden" }}>
        <div className="ph"><span className="lbl blue">Invoices</span><span className="lbl blue" style={{ fontSize: "10px", fontWeight: 700 }}>{Array.isArray(invoices) ? invoices.length : 0} total</span></div>
        <div className="pb" style={{ padding: "16px 20px 20px" }}>
          {Array.isArray(invoices) && invoices.length > 0 ? (
            <div style={{ overflowX: "auto", borderRadius: "var(--r-md)", border: "1px solid var(--rule)" }}>
              <table className="dtable">
                <thead>
                  <tr style={{ textAlign: "left", background: "var(--paper-2)", borderBottom: "1px solid var(--rule)" }}>
                    <th style={{ padding: "7px 12px", fontFamily: "var(--mono)", fontSize: "8.5px", letterSpacing: "0.15em", textTransform: "uppercase", color: "var(--muted)", fontWeight: 500 }}>Number</th>
                    <th style={{ padding: "7px 12px", fontFamily: "var(--mono)", fontSize: "8.5px", letterSpacing: "0.15em", textTransform: "uppercase", color: "var(--muted)", fontWeight: 500 }}>Date</th>
                    <th style={{ padding: "7px 12px", fontFamily: "var(--mono)", fontSize: "8.5px", letterSpacing: "0.15em", textTransform: "uppercase", color: "var(--muted)", fontWeight: 500 }}>Due</th>
                    <th style={{ padding: "7px 12px", fontFamily: "var(--mono)", fontSize: "8.5px", letterSpacing: "0.15em", textTransform: "uppercase", color: "var(--muted)", fontWeight: 500 }}>Amount</th>
                    <th style={{ padding: "7px 12px", fontFamily: "var(--mono)", fontSize: "8.5px", letterSpacing: "0.15em", textTransform: "uppercase", color: "var(--muted)", fontWeight: 500 }}>Status</th>
                    <th style={{ padding: "7px 12px", fontFamily: "var(--mono)", fontSize: "8.5px", letterSpacing: "0.15em", textTransform: "uppercase", color: "var(--muted)", fontWeight: 500 }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {invoices.map((inv) => (
                    <tr key={inv.id} style={{ borderBottom: "1px solid var(--rule)" }}>
                      <td style={{ padding: "10px 12px", fontWeight: 700, color: "var(--ink)", fontSize: "12px" }}>{inv.invoice_number}</td>
                      <td style={{ padding: "10px 12px", color: "var(--ink-2)", fontWeight: 500, fontSize: "12px" }}>{formatDate(inv.created_at)}</td>
                      <td style={{ padding: "10px 12px", color: "var(--ink-2)", fontWeight: 500, fontSize: "12px" }}>{formatDate(inv.due_date)}</td>
                      <td style={{ padding: "10px 12px", fontWeight: 700, color: "var(--ink)", fontSize: "12px" }}>{formatCents(inv.amount_cents)}</td>
                      <td style={{ padding: "10px 12px" }}><span className={`tg ${inv.status === "paid" ? "green" : inv.status === "open" ? "gold" : ""}`} style={{ fontWeight: 700, fontSize: "10px" }}>{inv.status === "void" ? "cancelled" : inv.status === "open" ? "unpaid" : inv.status}</span></td>
                      <td style={{ padding: "10px 12px" }}>{inv.status === "open" && canManage ? (<button className="btn btn-sm btn-blue" onClick={() => handlePayInvoice(inv)} style={{ padding: "5px 12px", fontWeight: 700, fontSize: "11.5px" }}>Pay now</button>) : (<span className="lbl" style={{ fontSize: "10px", fontWeight: 700 }}>{inv.status === "paid" ? "Paid" : inv.status === "void" ? "Cancelled" : inv.status === "open" ? "Awaiting owner" : inv.status}</span>)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className={billingStyles.employerEmpty}>
              <div className={billingStyles.employerEmptyIcon}><Icon name="file-text" size={22} /></div>
              <p className={billingStyles.employerEmptyTitle}>No invoices yet</p>
              <p className={billingStyles.employerEmptyDescription}>Invoices will appear here after you upgrade to a paid plan.</p>
            </div>
          )}
        </div>
      </div>

      {/* Payment history */}
      <div className="panel" style={{ overflow: "hidden" }}>
        <div className="ph"><span className="lbl blue">Payment history</span></div>
        <div className="pb" style={{ padding: "16px 20px 20px" }}>
          {Array.isArray(transactions) && transactions.length > 0 ? (
            <div style={{ overflowX: "auto", borderRadius: "var(--r-md)", border: "1px solid var(--rule)" }}>
              <table className="dtable">
                <thead>
                  <tr style={{ textAlign: "left", background: "var(--paper-2)", borderBottom: "1px solid var(--rule)" }}>
                    <th style={{ padding: "7px 12px", fontFamily: "var(--mono)", fontSize: "8.5px", letterSpacing: "0.15em", textTransform: "uppercase", color: "var(--muted)", fontWeight: 500 }}>Date</th>
                    <th style={{ padding: "7px 12px", fontFamily: "var(--mono)", fontSize: "8.5px", letterSpacing: "0.15em", textTransform: "uppercase", color: "var(--muted)", fontWeight: 500 }}>Amount</th>
                    <th style={{ padding: "7px 12px", fontFamily: "var(--mono)", fontSize: "8.5px", letterSpacing: "0.15em", textTransform: "uppercase", color: "var(--muted)", fontWeight: 500 }}>Type</th>
                    <th style={{ padding: "7px 12px", fontFamily: "var(--mono)", fontSize: "8.5px", letterSpacing: "0.15em", textTransform: "uppercase", color: "var(--muted)", fontWeight: 500 }}>Gateway</th>
                    <th style={{ padding: "7px 12px", fontFamily: "var(--mono)", fontSize: "8.5px", letterSpacing: "0.15em", textTransform: "uppercase", color: "var(--muted)", fontWeight: 500 }}>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {transactions.map((txn) => (
                    <tr key={txn.id} style={{ borderBottom: "1px solid var(--rule)" }}>
                      <td style={{ padding: "10px 12px", color: "var(--ink-2)", fontWeight: 500, fontSize: "12px" }}>{formatDate(txn.created_at)}</td>
                      <td style={{ padding: "10px 12px", fontWeight: 700, color: "var(--ink)", fontSize: "12px" }}>{formatCents(txn.amount_cents)}</td>
                      <td style={{ padding: "10px 12px", color: "var(--ink-2)", fontWeight: 500, fontSize: "12px" }}>{txn.type}</td>
                      <td style={{ padding: "10px 12px", color: "var(--ink-2)", fontWeight: 500, fontSize: "12px" }}>{txn.payment_gateway}</td>
                      <td style={{ padding: "10px 12px" }}><span className={`tg ${txn.status === "succeeded" ? "green" : txn.status === "failed" ? "red" : ""}`} style={{ fontSize: "10px", fontWeight: 700 }}>{txn.status}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className={billingStyles.employerEmpty}>
              <div className={billingStyles.employerEmptyIcon}><Icon name="doc" size={22} /></div>
              <p className={billingStyles.employerEmptyTitle}>No payments recorded yet</p>
            </div>
          )}
        </div>
      </div>

      {selectedInvoice && (
        <InvoicePayment
          invoice={selectedInvoice}
          audience="employer"
          onClose={() => setSelectedInvoice(null)}
          onPaid={() => {
            setSelectedInvoice(null);
            toast("Invoice paid");
            loadData();
          }}
        />
      )}
    </div>
  );
}

export default EmployerBilling;
