"use client";

// Renders a PDF with PDF.js onto canvases inside the page.
//
// Chrome refuses to run its built-in PDF viewer inside a sandboxed iframe
// ("This page has been blocked by Chrome"), which is how documents used to be
// previewed. Drawing the pages ourselves needs no plugin, works the same in
// every browser, and never executes anything embedded in the file
// (scripts are off, eval is off).
import React, { useEffect, useRef, useState } from "react";
import { Icon } from "../../icons/Icons";

type PdfDoc = { numPages: number; getPage(n: number): Promise<any>; destroy(): Promise<void> };

const MAX_PAGES = 40;
let pdfjsPromise: Promise<any> | null = null;

function loadPdfjs() {
  if (!pdfjsPromise) {
    pdfjsPromise = import("pdfjs-dist/legacy/build/pdf.mjs").then((lib: any) => {
      // Copied into /public by `npm run pdf-worker` (runs before dev/build).
      lib.GlobalWorkerOptions.workerSrc = new URL("pdf.worker.min.mjs", document.baseURI).toString();
      return lib;
    });
  }
  return pdfjsPromise;
}

function Page({ doc, number, width }: { doc: PdfDoc; number: number; width: number }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    let task: any = null;
    let cancelled = false;
    doc.getPage(number).then((page) => {
      if (cancelled || !canvas.current) return;
      const base = page.getViewport({ scale: 1 });
      const scale = width / base.width;
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      const viewport = page.getViewport({ scale: scale * ratio });
      const el = canvas.current;
      el.width = Math.floor(viewport.width);
      el.height = Math.floor(viewport.height);
      el.style.width = `${Math.floor(viewport.width / ratio)}px`;
      el.style.height = `${Math.floor(viewport.height / ratio)}px`;
      task = page.render({ canvasContext: el.getContext("2d"), viewport });
      task.promise.catch(() => undefined);
    });
    return () => {
      cancelled = true;
      task?.cancel?.();
    };
  }, [doc, number, width]);
  return (
    <div className="pdfv-page">
      <canvas ref={canvas} aria-label={`Page ${number}`} />
      <span className="pdfv-num">{number}</span>
    </div>
  );
}

export function PdfViewer({ blob, onError }: { blob: Blob; onError?: (message: string) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const [doc, setDoc] = useState<PdfDoc | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [zoom, setZoom] = useState(1);
  const [fit, setFit] = useState(600);

  useEffect(() => {
    let active = true;
    let loaded: PdfDoc | null = null;
    setState("loading");
    setDoc(null);
    (async () => {
      try {
        const lib = await loadPdfjs();
        const data = new Uint8Array(await blob.arrayBuffer());
        loaded = await lib.getDocument({ data, isEvalSupported: false, enableXfa: false }).promise;
        if (!active) return loaded?.destroy();
        setDoc(loaded);
        setState("ready");
      } catch (err: any) {
        if (!active) return;
        setState("error");
        onError?.(err?.name === "PasswordException" ? "This PDF is password-protected." : "This PDF could not be displayed.");
      }
    })();
    return () => {
      active = false;
      loaded?.destroy().catch(() => undefined);
    };
  }, [blob, onError]);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const measure = () => setFit(Math.max(260, el.clientWidth - 32));
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const pages = doc ? Math.min(doc.numPages, MAX_PAGES) : 0;
  const width = Math.round(fit * zoom);

  return (
    <div className="pdfv">
      <div className="pdfv-bar">
        <span className="lbl">{doc ? `${doc.numPages} page${doc.numPages === 1 ? "" : "s"}` : "PDF"}</span>
        <div className="trow" style={{ gap: "6px" }}>
          <button type="button" className="btn btn-sm btn-ghost" onClick={() => setZoom((z) => Math.max(0.5, +(z - 0.25).toFixed(2)))} aria-label="Zoom out">−</button>
          <span className="lbl" style={{ minWidth: "42px", textAlign: "center" }}>{Math.round(zoom * 100)}%</span>
          <button type="button" className="btn btn-sm btn-ghost" onClick={() => setZoom((z) => Math.min(3, +(z + 0.25).toFixed(2)))} aria-label="Zoom in">+</button>
          <button type="button" className="btn btn-sm btn-ghost" onClick={() => setZoom(1)}>Fit</button>
        </div>
      </div>
      <div className="pdfv-scroll" ref={box}>
        {state === "loading" && <div className="catalog-state"><Icon name="spinner" size={14} /> Rendering document…</div>}
        {state === "error" && <div className="catalog-state catalog-state-error">This PDF could not be displayed here. Download it to open it.</div>}
        {doc && Array.from({ length: pages }, (_, i) => <Page key={i} doc={doc} number={i + 1} width={width} />)}
        {doc && doc.numPages > MAX_PAGES && (
          <div className="tnote">Showing the first {MAX_PAGES} of {doc.numPages} pages. Download the file to see the rest.</div>
        )}
      </div>
    </div>
  );
}
