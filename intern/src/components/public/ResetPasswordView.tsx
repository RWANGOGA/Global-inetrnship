"use client";

// Opened from a one-time link (#reset-<token>) that the placement office
// created, or that was emailed once email is set up.
import React, { useEffect, useState } from "react";
import { useApp } from "../../context/AppContext";
import { checkResetLink, passwordProblem, resetPassword } from "../../lib/talent";

export function ResetPasswordView() {
  const { go } = useApp();
  // Read the token once: after a successful reset the hash changes to #signin
  // and re-reading it would re-check "signin" as if it were a token.
  const [token] = useState(() =>
    typeof window !== "undefined" ? window.location.hash.replace(/^#reset-/, "") : ""
  );
  const [state, setState] = useState<"checking" | "ready" | "invalid" | "done">("checking");
  const [email, setEmail] = useState("");
  const [pw, setPw] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const hint = pw ? passwordProblem(pw, email) : null;

  useEffect(() => {
    // Keep the secret out of browser history once read.
    checkResetLink(token)
      .then((r) => {
        setEmail(r.email);
        setState("ready");
      })
      .catch(() => setState("invalid"));
  }, [token]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (hint) return setError(hint);
    if (pw !== confirm) return setError("The passwords don't match.");
    setBusy(true);
    try {
      await resetPassword(token, pw);
      setState("done");
      if (typeof window !== "undefined") window.history.replaceState(null, "", "#signin");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reset the password.");
      setBusy(false);
    }
  }

  return (
    <div className="auth">
      <div className="wrap auth-l">
        <div>
          <span className="lbl">Account</span>
          <h1>Choose a new password.</h1>
          {state === "checking" && <p>Checking your link…</p>}
          {state === "invalid" && (
            <>
              <p>This reset link has expired or was already used. Ask the placement office for a new one.</p>
              <button type="button" className="btn btn-blue" onClick={() => go("contact")}>Contact the office</button>
            </>
          )}
          {state === "done" && (
            <>
              <p>Your password has been changed and every device was signed out. Sign in with the new password.</p>
              <button type="button" className="btn btn-blue" onClick={() => go("signin")}>Sign in</button>
            </>
          )}
          {state === "ready" && (
            <form className="form" onSubmit={submit}>
              <p>For <b>{email}</b>. The link works once and expires 24 hours after it was created.</p>
              <div className="field">
                <label htmlFor="rpNew">New password</label>
                <input id="rpNew" type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} required />
                <small style={{ color: hint ? "var(--red)" : "var(--muted)", fontSize: "11.5px" }}>
                  {hint || "At least 8 characters; not only numbers; not a common password."}
                </small>
              </div>
              <div className="field">
                <label htmlFor="rpConfirm">Confirm new password</label>
                <input id="rpConfirm" type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required />
              </div>
              {error && <div className="tnote err" role="alert">{error}</div>}
              <button type="submit" className="btn btn-blue btn-block" disabled={busy}>{busy ? "Saving…" : "Set new password"}</button>
            </form>
          )}
        </div>
      </div>
      <div className="auth-r">
        <span className="lbl">Keeping your account safe</span>
        <h2>
          New password.<br />
          Every device signed out.
        </h2>
        <ul>
          <li>Reset links work once and expire after 24 hours</li>
          <li>Setting a new password signs out every phone and computer</li>
          <li>The placement office never asks for your password</li>
        </ul>
      </div>
    </div>
  );
}
