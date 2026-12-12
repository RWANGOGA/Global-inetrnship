"use client";

// Hosted checkout round trip.
//
// Live payments happen on Flutterwave's page and are settled by the signed
// webhook, never by the browser. Before leaving we remember which invoice is
// being paid; when the person comes back to their billing page we ask the
// server (not the URL) whether that invoice is now paid.
import { useEffect, useRef } from "react";
import { fetchPaymentStatus } from "./api";

const KEY = "bw:pendingPayment";

type Pending = { invoiceId: string; audience: "employer" | "student"; at: number };

export function rememberPendingPayment(invoiceId: string, audience: Pending["audience"]) {
  try {
    localStorage.setItem(KEY, JSON.stringify({ invoiceId, audience, at: Date.now() }));
  } catch {
    /* storage unavailable: the billing page still shows the invoice status */
  }
}

function readPending(): Pending | null {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return null;
    const p = JSON.parse(raw) as Pending;
    // Forget stale entries (a day is far longer than any checkout).
    if (!p?.invoiceId || Date.now() - p.at > 24 * 3600 * 1000) {
      localStorage.removeItem(KEY);
      return null;
    }
    return p;
  } catch {
    return null;
  }
}

function clearPending() {
  try {
    localStorage.removeItem(KEY);
  } catch {
    /* ignore */
  }
}

/** Polls the server for a payment started on this device and reports the outcome once. */
export function usePendingPaymentWatcher(
  audience: Pending["audience"],
  enabled: boolean,
  onResult: (outcome: "paid" | "pending" | "failed", invoiceId: string) => void
) {
  const done = useRef(false);
  useEffect(() => {
    if (!enabled || done.current) return;
    const pending = readPending();
    if (!pending || pending.audience !== audience) return;
    done.current = true;
    let tries = 0;
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    const check = async () => {
      tries += 1;
      try {
        const status = await fetchPaymentStatus(pending.invoiceId);
        if (status.paid) {
          clearPending();
          onResult("paid", pending.invoiceId);
          return;
        }
        if (status.status === "void") {
          clearPending();
          onResult("failed", pending.invoiceId);
          return;
        }
      } catch {
        /* keep trying a few times: the webhook can arrive after the redirect */
      }
      if (stopped) return;
      if (tries >= 8) {
        onResult("pending", pending.invoiceId);
        return;
      }
      timer = setTimeout(check, 3000);
    };
    void check();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [audience, enabled, onResult]);
}
