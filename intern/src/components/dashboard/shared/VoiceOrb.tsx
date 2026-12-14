"use client";

// The living "bubble" at the centre of the AI interview: it breathes when idle,
// swells and ripples with the interviewer's voice, turns green and follows the
// candidate's microphone while they talk, and spins slowly while the AI thinks.
// Small bubbles rise off it whenever someone is speaking.
import React, { useEffect, useRef } from "react";

export type OrbState = "idle" | "ai" | "you" | "thinking";

const PALETTE: Record<OrbState, [string, string, string]> = {
  idle: ["#6366F1", "#22D3EE", "rgba(99,102,241,"],
  ai: ["#4F46E5", "#06B6D4", "rgba(79,70,229,"],
  you: ["#059669", "#34D399", "rgba(5,150,105,"],
  thinking: ["#D97706", "#FBBF24", "rgba(217,119,6,"],
};

type Bubble = { x: number; y: number; r: number; vy: number; life: number };

export function VoiceOrb({ state, level, size = 260 }: { state: OrbState; level: () => number; size?: number }) {
  const canvas = useRef<HTMLCanvasElement | null>(null);
  const stateRef = useRef(state);
  stateRef.current = state;

  useEffect(() => {
    const c = canvas.current;
    if (!c) return;
    const ctx = c.getContext("2d");
    if (!ctx) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    c.width = size * dpr;
    c.height = size * dpr;
    ctx.scale(dpr, dpr);
    const cx = size / 2;
    const cy = size / 2;
    const base = size * 0.26;
    let smooth = 0;
    let raf = 0;
    const bubbles: Bubble[] = [];
    const start = performance.now();

    const draw = (now: number) => {
      const t = (now - start) / 1000;
      const st = stateRef.current;
      const [c1, c2, glow] = PALETTE[st];
      const raw = st === "ai" || st === "you" ? Math.min(1, Math.max(0, level())) : 0;
      smooth += (raw - smooth) * 0.18;
      const breathe = st === "idle" ? 0.04 * Math.sin(t * 1.6) : 0;
      const amp = smooth * 0.42 + breathe + (st === "thinking" ? 0.03 : 0);

      ctx.clearRect(0, 0, size, size);

      // Soft halo
      const halo = ctx.createRadialGradient(cx, cy, base * 0.6, cx, cy, base * (2 + amp * 1.5));
      halo.addColorStop(0, `${glow}${0.28 + amp * 0.4})`);
      halo.addColorStop(1, `${glow}0)`);
      ctx.fillStyle = halo;
      ctx.beginPath();
      ctx.arc(cx, cy, base * (2 + amp * 1.5), 0, Math.PI * 2);
      ctx.fill();

      // Three wobbling layers make the blob
      for (let layer = 0; layer < 3; layer++) {
        const r0 = base * (1 + amp * (0.6 + layer * 0.25)) * (1 - layer * 0.1);
        const spin = st === "thinking" ? t * (0.9 + layer * 0.3) : t * (0.35 + layer * 0.15);
        ctx.beginPath();
        for (let i = 0; i <= 64; i++) {
          const a = (i / 64) * Math.PI * 2;
          const wob =
            Math.sin(a * 3 + spin * 2 + layer) * (0.05 + amp * 0.22) +
            Math.sin(a * 5 - spin * 1.4 + layer * 2) * (0.03 + amp * 0.12);
          const r = r0 * (1 + wob);
          const x = cx + Math.cos(a) * r;
          const y = cy + Math.sin(a) * r;
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.closePath();
        const g = ctx.createLinearGradient(cx - r0, cy - r0, cx + r0, cy + r0);
        g.addColorStop(0, c1);
        g.addColorStop(1, c2);
        ctx.globalAlpha = layer === 0 ? 0.95 : 0.35;
        ctx.fillStyle = g;
        ctx.fill();
      }
      ctx.globalAlpha = 1;

      // Glossy highlight
      const hl = ctx.createRadialGradient(cx - base * 0.35, cy - base * 0.4, 2, cx - base * 0.35, cy - base * 0.4, base * 0.7);
      hl.addColorStop(0, "rgba(255,255,255,0.55)");
      hl.addColorStop(1, "rgba(255,255,255,0)");
      ctx.fillStyle = hl;
      ctx.beginPath();
      ctx.arc(cx, cy, base * 1.05, 0, Math.PI * 2);
      ctx.fill();

      // Bubbles rise while someone speaks
      if ((st === "ai" || st === "you") && Math.random() < 0.08 + smooth * 0.5) {
        const a = Math.random() * Math.PI * 2;
        bubbles.push({
          x: cx + Math.cos(a) * base * 0.9,
          y: cy + Math.sin(a) * base * 0.6,
          r: 2 + Math.random() * (4 + smooth * 8),
          vy: 0.4 + Math.random() * 0.9,
          life: 1,
        });
      }
      for (let i = bubbles.length - 1; i >= 0; i--) {
        const b = bubbles[i];
        b.y -= b.vy;
        b.x += Math.sin((b.y + t * 40) / 18) * 0.3;
        b.life -= 0.012;
        if (b.life <= 0) {
          bubbles.splice(i, 1);
          continue;
        }
        ctx.beginPath();
        ctx.arc(b.x, b.y, b.r, 0, Math.PI * 2);
        ctx.fillStyle = `${glow}${0.35 * b.life})`;
        ctx.fill();
        ctx.strokeStyle = `rgba(255,255,255,${0.5 * b.life})`;
        ctx.lineWidth = 1;
        ctx.stroke();
      }

      raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [size, level]);

  return <canvas ref={canvas} style={{ width: size, height: size, display: "block", margin: "0 auto" }} aria-hidden="true" />;
}

/** RMS level (0..1, roughly) of an analyser's current audio frame. */
export function analyserLevel(an: AnalyserNode | null, buf: Float32Array | null): number {
  if (!an || !buf) return 0;
  an.getFloatTimeDomainData(buf as Float32Array<ArrayBuffer>);
  let sum = 0;
  for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
  return Math.min(1, Math.sqrt(sum / buf.length) * 4);
}
