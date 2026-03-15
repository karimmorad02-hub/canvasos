"use client";

import { useState, useRef } from "react";
import { uploadDataset, type IngestResponse } from "@/lib/api";
import { Upload, CheckCircle2, AlertCircle, Loader2 } from "lucide-react";

interface Props {
  onIngested: (
    datasetId: string,
    tsColumn: string,
    primaryValueColumn: string,
    valueColumns: string[],
    allColumns: string[],
    numericColumns: string[],
  ) => void;
}

export default function UploadPanel({ onIngested }: Props) {
  const [dragging, setDragging] = useState(false);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<IngestResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tsCol, setTsCol] = useState("");
  const [selectedCols, setSelectedCols] = useState<Set<string>>(new Set());
  const fileRef = useRef<HTMLInputElement>(null);

  const emit = (res: IngestResponse, ts: string, sel: Set<string>) => {
    const valCols = [...sel];
    const numCols = (res.numeric_columns ?? res.columns).filter((c) => c !== ts);
    const primary = valCols[0] ?? numCols[0] ?? res.columns.find((c) => c !== ts) ?? ts;
    onIngested(res.dataset_id, ts, primary, valCols, res.columns, numCols);
  };

  async function process(file: File) {
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      // Only send the hint if the user explicitly typed one; don't carry over
      // a stale column name from a previous upload.
      const res = await uploadDataset(file, tsCol.trim() || undefined);
      const detectedTs = res.timestamp_column ?? res.columns[0];
      const numericCols = (res.numeric_columns ?? res.columns).filter((c) => c !== detectedTs);
      const initSel = new Set(numericCols.slice(0, 3));
      setResult(res);
      setTsCol(detectedTs);
      setSelectedCols(initSel);
      emit(res, detectedTs, initSel);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setLoading(false);
    }
  }

  const toggleCol = (col: string) => {
    if (!result) return;
    const next = new Set(selectedCols);
    next.has(col) ? next.delete(col) : next.add(col);
    setSelectedCols(next);
    const ts = tsCol || result.timestamp_column || result.columns[0];
    emit(result, ts, next);
  };

  const valueCols = (result?.numeric_columns ?? result?.columns ?? []).filter((c) => c !== tsCol);

  return (
    <div className="flex flex-col gap-4 p-4">
      <h2 className="font-mono text-xs uppercase tracking-widest text-canvas-muted">Dataset</h2>

      {/* Drop zone */}
      <div
        onDragEnter={() => setDragging(true)}
        onDragLeave={() => setDragging(false)}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => { e.preventDefault(); setDragging(false); process(e.dataTransfer.files[0]); }}
        onClick={() => fileRef.current?.click()}
        className={`cursor-pointer rounded-bento border-2 border-dashed p-6 flex flex-col items-center gap-2 transition-colors ${
          dragging ? "border-canvas-green bg-canvas-green/5" : "border-canvas-border hover:border-canvas-muted"
        }`}
      >
        <Upload className="w-5 h-5 text-canvas-muted" />
        <p className="font-mono text-xs text-canvas-muted text-center">
          Drop CSV / Excel or click to browse
        </p>
        <input
          ref={fileRef}
          type="file"
          accept=".csv,.tsv,.xlsx,.xls"
          className="hidden"
          onChange={(e) => { if (e.target.files?.[0]) process(e.target.files[0]); }}
        />
      </div>

      {/* Timestamp column hint */}
      <div className="flex flex-col gap-1">
        <label className="font-mono text-[10px] text-canvas-muted uppercase tracking-wider">
          Timestamp column hint
        </label>
        <input
          value={tsCol}
          onChange={(e) => setTsCol(e.target.value)}
          placeholder="e.g. timestamp"
          className="bg-canvas-bg border border-canvas-border rounded px-3 py-2 font-mono text-xs text-canvas-text placeholder-canvas-muted focus:outline-none focus:border-canvas-green transition-colors"
        />
      </div>

      {loading && (
        <div className="flex items-center gap-2">
          <Loader2 className="w-4 h-4 text-canvas-green animate-spin" />
          <span className="font-mono text-xs text-canvas-muted">Ingesting & cleaning…</span>
        </div>
      )}

      {error && (
        <div className="flex items-start gap-2 p-3 rounded bg-canvas-red/10 border border-canvas-red/20">
          <AlertCircle className="w-4 h-4 text-canvas-red shrink-0 mt-0.5" />
          <p className="font-mono text-xs text-canvas-red">{error}</p>
        </div>
      )}

      {result && (
        <div className="flex flex-col gap-2 p-3 rounded border border-canvas-green/20 bg-canvas-green/5">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-canvas-green" />
            <span className="font-mono text-xs text-canvas-green">Ingested successfully</span>
          </div>
          <div className="space-y-1">
            <MetaRow label="rows" value={result.n_rows.toLocaleString()} />
            <MetaRow label="columns" value={String(result.n_columns)} />
            <MetaRow label="missing filled" value={String(result.missing_filled)} />
            <MetaRow label="dupes dropped" value={String(result.duplicates_dropped)} />
            <MetaRow label="ts column" value={result.timestamp_column ?? "—"} />
          </div>

          {/* Multi-column selector */}
          <div className="mt-2 space-y-1">
            <p className="font-mono text-[10px] text-canvas-muted uppercase">
              Value columns (multi-select)
            </p>
            <div className="flex flex-wrap gap-1">
              {valueCols.map((c) => (
                <button
                  key={c}
                  onClick={() => toggleCol(c)}
                  className={`px-2 py-0.5 rounded font-mono text-[10px] transition-colors ${
                    selectedCols.has(c)
                      ? "bg-canvas-green text-canvas-bg"
                      : "bg-canvas-bg border border-canvas-border text-canvas-muted hover:text-canvas-text"
                  }`}
                >
                  {c}
                </button>
              ))}
            </div>
            <p className="font-mono text-[10px] text-canvas-muted">
              {selectedCols.size} selected
            </p>
          </div>
        </div>
      )}
    </div>
  );
}

function MetaRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between">
      <span className="font-mono text-[10px] text-canvas-muted">{label}</span>
      <span className="font-mono text-[10px] text-canvas-text">{value}</span>
    </div>
  );
}
