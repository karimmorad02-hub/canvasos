"use client";

import { useState } from "react";
import BentoGrid from "@/components/BentoGrid";
import UploadPanel from "@/components/UploadPanel";
import { WebSocketProvider } from "@/components/WebSocketProvider";

export default function HomePage() {
  const [datasetId, setDatasetId] = useState<string | null>(null);
  const [tsColumn, setTsColumn] = useState<string>("timestamp");
  const [valueColumn, setValueColumn] = useState<string>("value");
  const [valueColumns, setValueColumns] = useState<string[]>([]);
  const [allColumns, setAllColumns] = useState<string[]>([]);
  const [numericColumns, setNumericColumns] = useState<string[]>([]);

  return (
    <WebSocketProvider>
      <main className="min-h-screen bg-canvas-bg">
        {/* ── Top bar ─────────────────────────────────────────────────────── */}
        <header className="flex items-center justify-between px-6 py-4 border-b border-canvas-border">
          <div className="flex items-center gap-3">
            <span className="w-3 h-3 rounded-full bg-canvas-green animate-pulse-green" />
            <h1 className="font-mono text-sm tracking-widest uppercase text-canvas-text">
              CanvasOS
            </h1>
            <span className="font-mono text-xs text-canvas-muted">/ Analytical Engine</span>
          </div>
          <span className="font-mono text-xs text-canvas-muted">v1.0.0</span>
        </header>

        {/* ── Main content area ────────────────────────────────────────────── */}
        <div className="flex h-[calc(100vh-57px)]">
          {/* Sidebar – upload + dataset controls */}
          <aside className="w-72 shrink-0 border-r border-canvas-border overflow-y-auto">
            <UploadPanel
              onIngested={(id, ts, val, valCols, cols, numCols) => {
                setDatasetId(id);
                setTsColumn(ts);
                setValueColumn(val);
                setValueColumns(valCols);
                setAllColumns(cols);
                setNumericColumns(numCols);
              }}
            />
          </aside>

          {/* Bento Grid – tiles */}
          <section className="flex-1 overflow-auto p-5">
            {datasetId ? (
              <BentoGrid
                datasetId={datasetId}
                tsColumn={tsColumn}
                valueColumn={valueColumn}
                valueColumns={valueColumns}
                allColumns={allColumns}
                numericColumns={numericColumns}
              />
            ) : (
              <EmptyState />
            )}
          </section>
        </div>
      </main>
    </WebSocketProvider>
  );
}

function EmptyState() {
  return (
    <div className="h-full flex flex-col items-center justify-center gap-4 text-canvas-muted">
      <div className="w-16 h-16 rounded-2xl border border-canvas-border flex items-center justify-center">
        <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
          <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
        </svg>
      </div>
      <p className="font-mono text-sm">Upload a CSV or Excel file to begin</p>
    </div>
  );
}
