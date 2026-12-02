"use client";

import React from "react";

export type PaymentMethodKind = "card" | "mobile_money";

export interface PaymentDetailsValue {
  method: PaymentMethodKind;
  cardNumber: string;
  cardExpiry: string;
  cardCvc: string;
  cardholder: string;
  phone: string;
  network: string;
}

export const EMPTY_PAYMENT_DETAILS: PaymentDetailsValue = {
  method: "card",
  cardNumber: "",
  cardExpiry: "",
  cardCvc: "",
  cardholder: "",
  phone: "",
  network: "MTN Mobile Money",
};

export const MOBILE_MONEY_NETWORKS = [
  "MTN Mobile Money",
  "Airtel Money",
  "M-Pesa",
  "Tigo Pesa",
  "Orange Money",
];

export function digitsOnly(value: string): string {
  return value.replace(/\D/g, "");
}

export function formatCardNumber(value: string): string {
  return digitsOnly(value)
    .slice(0, 19)
    .replace(/(.{4})/g, "$1 ")
    .trim();
}

export function formatExpiry(value: string): string {
  const digits = digitsOnly(value).slice(0, 4);
  if (digits.length <= 2) return digits;
  return `${digits.slice(0, 2)}/${digits.slice(2)}`;
}

export function formatPhone(value: string): string {
  return digitsOnly(value).slice(0, 15);
}

export function cardBrand(value: string): string {
  const digits = digitsOnly(value);
  if (/^4/.test(digits)) return "Visa";
  if (/^(5[1-5]|2[2-7])/.test(digits)) return "Mastercard";
  if (/^3[47]/.test(digits)) return "American Express";
  if (/^6(?:011|5)/.test(digits)) return "Discover";
  if (/^506(?:0|1|2)/.test(digits)) return "Verve";
  return "Card";
}

export function luhnValid(value: string): boolean {
  const digits = digitsOnly(value);
  if (digits.length < 13 || digits.length > 19) return false;
  let sum = 0;
  let double = false;
  for (let i = digits.length - 1; i >= 0; i -= 1) {
    let digit = Number(digits[i]);
    if (double) {
      digit *= 2;
      if (digit > 9) digit -= 9;
    }
    sum += digit;
    double = !double;
  }
  return sum % 10 === 0;
}

export function expiryValid(value: string): boolean {
  const match = /^(\d{2})\s*\/?\s*(\d{2})$/.exec(value.trim());
  if (!match) return false;
  const month = Number(match[1]);
  const year = 2000 + Number(match[2]);
  if (month < 1 || month > 12) return false;
  const now = new Date();
  const lastMoment = new Date(year, month, 1);
  return lastMoment > now;
}

/** Returns the first problem with the entered details, or null when valid. */
export function validatePaymentDetails(
  value: PaymentDetailsValue,
  gateway: "stripe" | "flutterwave",
): string | null {
  if (gateway === "flutterwave" && value.method === "mobile_money") {
    const phone = digitsOnly(value.phone);
    if (!value.network) return "Choose a mobile money network.";
    if (phone.length < 9) return "Enter the mobile money number that will be charged.";
    return null;
  }

  if (value.cardholder.trim().length < 2) return "Enter the name on the card.";
  if (!luhnValid(value.cardNumber)) return "Enter a valid card number.";
  if (!expiryValid(value.cardExpiry)) return "Enter a valid expiry date (MM/YY).";
  const cvc = digitsOnly(value.cardCvc);
  if (cvc.length < 3 || cvc.length > 4) return "Enter the 3 or 4 digit security code.";
  return null;
}

/** Non-sensitive summary safe to send to the API and show on a receipt. */
export function toPaymentDetailsPayload(
  value: PaymentDetailsValue,
  gateway: "stripe" | "flutterwave",
) {
  if (gateway === "flutterwave" && value.method === "mobile_money") {
    const phone = digitsOnly(value.phone);
    return {
      method: "mobile_money" as const,
      network: value.network,
      phone_last4: phone.slice(-4),
    };
  }
  const digits = digitsOnly(value.cardNumber);
  return {
    method: "card" as const,
    brand: cardBrand(digits),
    last4: digits.slice(-4),
    cardholder: value.cardholder.trim(),
    expiry: value.cardExpiry,
  };
}

const labelStyle: React.CSSProperties = {
  display: "grid",
  gap: "4px",
  fontSize: "10px",
  fontWeight: 700,
  letterSpacing: "0.1em",
  textTransform: "uppercase",
  color: "var(--muted)",
  fontFamily: "var(--mono)",
};

const inputStyle: React.CSSProperties = {
  width: "100%",
  padding: "10px 12px",
  border: "1px solid var(--rule)",
  borderRadius: "var(--r-md)",
  background: "var(--paper)",
  color: "var(--ink)",
  font: "inherit",
  fontSize: "13px",
};

export function PaymentDetailsFields({
  gateway,
  value,
  onChange,
  disabled = false,
  idPrefix = "payment",
  showSandboxHint = true,
}: {
  gateway: "stripe" | "flutterwave";
  value: PaymentDetailsValue;
  onChange: (next: PaymentDetailsValue) => void;
  disabled?: boolean;
  idPrefix?: string;
  showSandboxHint?: boolean;
}) {
  const set = (patch: Partial<PaymentDetailsValue>) => onChange({ ...value, ...patch });
  const brand = cardBrand(value.cardNumber);
  const isMobileMoney = gateway === "flutterwave" && value.method === "mobile_money";

  return (
    <div style={{ display: "grid", gap: "12px" }}>
      {gateway === "flutterwave" && (
        <div role="tablist" aria-label="Payment method" style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
          {([
            ["card", "Card"],
            ["mobile_money", "Mobile money"],
          ] as const).map(([method, label]) => (
            <button
              key={method}
              type="button"
              role="tab"
              aria-selected={value.method === method}
              className={`btn btn-sm ${value.method === method ? "btn-blue" : ""}`}
              onClick={() => set({ method })}
              disabled={disabled}
            >
              {label}
            </button>
          ))}
        </div>
      )}

      {isMobileMoney ? (
        <div style={{ display: "grid", gap: "10px" }}>
          <label style={labelStyle} htmlFor={`${idPrefix}-network`}>
            Network
            <select
              id={`${idPrefix}-network`}
              value={value.network}
              onChange={(event) => set({ network: event.target.value })}
              disabled={disabled}
              style={inputStyle}
            >
              {MOBILE_MONEY_NETWORKS.map((network) => (
                <option key={network} value={network}>{network}</option>
              ))}
            </select>
          </label>
          <label style={labelStyle} htmlFor={`${idPrefix}-phone`}>
            Mobile money number
            <input
              id={`${idPrefix}-phone`}
              type="tel"
              inputMode="numeric"
              autoComplete="tel-national"
              placeholder="e.g. 0772 123 456"
              value={value.phone}
              onChange={(event) => set({ phone: formatPhone(event.target.value) })}
              disabled={disabled}
              style={inputStyle}
            />
          </label>
        </div>
      ) : (
        <div style={{ display: "grid", gap: "10px" }}>
          <label style={labelStyle} htmlFor={`${idPrefix}-number`}>
            Card number
            <span style={{ position: "relative", display: "block" }}>
              <input
                id={`${idPrefix}-number`}
                type="text"
                inputMode="numeric"
                autoComplete="cc-number"
                placeholder="4242 4242 4242 4242"
                value={value.cardNumber}
                onChange={(event) => set({ cardNumber: formatCardNumber(event.target.value) })}
                disabled={disabled}
                style={{ ...inputStyle, paddingRight: "78px" }}
              />
              <span
                aria-hidden="true"
                style={{
                  position: "absolute",
                  right: "12px",
                  top: "50%",
                  transform: "translateY(-50%)",
                  fontSize: "10px",
                  fontWeight: 800,
                  letterSpacing: "0.08em",
                  color: "var(--blue)",
                  textTransform: "uppercase",
                  fontFamily: "var(--mono)",
                }}
              >
                {digitsOnly(value.cardNumber) ? brand : ""}
              </span>
            </span>
          </label>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "10px" }}>
            <label style={labelStyle} htmlFor={`${idPrefix}-expiry`}>
              Expiry
              <input
                id={`${idPrefix}-expiry`}
                type="text"
                inputMode="numeric"
                autoComplete="cc-exp"
                placeholder="MM/YY"
                value={value.cardExpiry}
                onChange={(event) => set({ cardExpiry: formatExpiry(event.target.value) })}
                disabled={disabled}
                style={inputStyle}
              />
            </label>
            <label style={labelStyle} htmlFor={`${idPrefix}-cvc`}>
              Security code
              <input
                id={`${idPrefix}-cvc`}
                type="password"
                inputMode="numeric"
                autoComplete="cc-csc"
                placeholder="CVC"
                maxLength={4}
                value={value.cardCvc}
                onChange={(event) => set({ cardCvc: digitsOnly(event.target.value).slice(0, 4) })}
                disabled={disabled}
                style={inputStyle}
              />
            </label>
          </div>
          <label style={labelStyle} htmlFor={`${idPrefix}-name`}>
            Name on card
            <input
              id={`${idPrefix}-name`}
              type="text"
              autoComplete="cc-name"
              placeholder="As printed on the card"
              value={value.cardholder}
              onChange={(event) => set({ cardholder: event.target.value })}
              disabled={disabled}
              style={inputStyle}
            />
          </label>
        </div>
      )}

      {showSandboxHint && (
        <p style={{ margin: 0, fontSize: "10.5px", lineHeight: 1.6, color: "var(--muted)" }}>
          Sandbox: use card <b>4242 4242 4242 4242</b>, any future expiry and any CVC. Card
          details are checked in your browser; only the brand and last four digits are sent.
        </p>
      )}
    </div>
  );
}
