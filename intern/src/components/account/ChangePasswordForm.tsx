"use client";

import React, { useState } from "react";
import { changePasswordApi } from "../../lib/api";
import { passwordProblem } from "../../lib/talent";

/** Change password. Every other device is signed out; this one stays signed in. */
export function ChangePasswordForm({ email, onDone }: { email: string; onDone: (message: string) => void }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const hint = next ? passwordProblem(next, email) : null;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (hint) return setError(hint);
    if (next !== confirm) return setError("The new passwords don't match.");
    if (next === current) return setError("Choose a password different from your current one.");
    setBusy(true);
    try {
      await changePasswordApi(current, next);
      onDone("Password changed. You've been signed out on your other devices.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not change the password.");
      setBusy(false);
    }
  }

  return (
    <form className="form" onSubmit={submit} style={{ display: "grid", gap: "12px", minWidth: "min(380px, 80vw)" }}>
      <div className="field">
        <label htmlFor="cpCurrent">Current password</label>
        <input id="cpCurrent" type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} required />
      </div>
      <div className="field">
        <label htmlFor="cpNew">New password</label>
        <input id="cpNew" type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} required />
        <small style={{ color: hint ? "var(--red)" : "var(--muted)", fontSize: "11.5px" }}>
          {hint || "At least 8 characters; not only numbers; not a common password."}
        </small>
      </div>
      <div className="field">
        <label htmlFor="cpConfirm">Confirm new password</label>
        <input id="cpConfirm" type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required />
      </div>
      {error && <div className="tnote err" role="alert">{error}</div>}
      <p className="tsub" style={{ fontSize: "11.5px" }}>You&apos;ll stay signed in here. Every other device is signed out.</p>
      <button type="submit" className="btn btn-blue" disabled={busy}>{busy ? "Saving…" : "Change password"}</button>
    </form>
  );
}
