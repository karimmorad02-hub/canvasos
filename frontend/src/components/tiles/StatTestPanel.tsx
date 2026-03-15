"use client";

import { useState } from "react";
import {
  runStatTest,
  type StatTestType,
  type RegressionMode,
  type StatTestResult,
  type StatTestRequest,
} from "@/lib/api";

interface Props {
  datasetId: string;
  columns: string[];
}

const TESTS: { value: StatTestType; label: string; desc: string }[] = [
  { value: "adf", label: "ADF", desc: "Augmented Dickey-Fuller — H₀: unit root (non-stationary)" },
  { value: "kpss", label: "KPSS", desc: "Kwiatkowski-Phillips-Schmidt-Shin — H₀: stationary" },
  { value: "granger", label: "Granger", desc: "Granger causality — does col X predict col Y?" },
];

const REGRESSIONS: { value: RegressionMode; label: string }[] = [
  { value: "ct", label: "Const + Trend" },
  { value: "c", label: "Const only" },
  { value: "nc", label: "No const" },
];

function Badge({ ok }: { ok: boolean }) {
  return (
    <span
      className={`inline-block px-1.5 py-0.5 rounded text-[10px] font-bold
        ${ok ? "bg-[#00FF41]/20 text-[#00FF41]" : "bg-red-500/20 text-red-400"}`}
    >
      {ok ? "✓ SIGNIFICANT" : "✗ NOT SIGNIFICANT"}
    </span>
  );
}

export default function StatTestPanel({ datasetId, columns }: Props) {
  const [test, setTest] = useState<StatTestType>("adf");
  const [column, setColumn] = useState(columns[0] ?? "");
  const [causedBy, setCausedBy] = useState(columns[1] ?? columns[0] ?? "");
  const [alpha, setAlpha] = useState(0.05);
  const [regression, setRegression] = useState<RegressionMode>("ct");
  const [maxLags, setMaxLags] = useState<number | "">("");
  const [grangerLag, setGrangerLag] = useState(5);
  const [result, setResult] = useState<StatTestResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Granger needs at least 2 distinct numeric columns
  const canGranger = columns.length >= 2;
  const availableTests = canGranger ? TESTS : TESTS.filter((t) => t.value !== "granger");

  const run = async () => {
    if (!datasetId || !column) return;
    setLoading(true);
    setError(null);
    try {
      const req: StatTestRequest = {
        dataset_id: datasetId,
        column,
        test,
        alpha,
        regression,
        ...(maxLags !== "" ? { max_lags: Number(maxLags) } : {}),
        ...(test === "granger" ? { caused_by_col: causedBy, granger_max_lag: grangerLag } : {}),
      };
      setResult(await runStatTest(req));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Test failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="h-full flex flex-col gap-3 p-4 overflow-y-auto">
      <h3 className="text-sm font-semibold text-[#00FF41] tracking-widest uppercase">
        Statistical Tests
      </h3>

      {/* Test selector */}
      <div className="flex gap-1">
        {availableTests.map((t) => (
          <button
            key={t.value}
            onClick={() => setTest(t.value)}
            title={t.desc}
            className={`flex-1 py-1 rounded text-xs font-mono border transition-colors
              ${test === t.value
                ? "border-[#00FF41] text-[#00FF41] bg-[#00FF41]/10"
                : "border-neutral-700 text-neutral-500 hover:border-neutral-500"
              }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {test !== "granger" && (
        <p className="text-[10px] text-neutral-500 leading-relaxed">
          {TESTS.find((t) => t.value === test)?.desc}
        </p>
      )}

      {/* Column selectors */}
      <div className="grid grid-cols-2 gap-2">
        <label className="flex flex-col gap-1 text-[11px] text-neutral-400">
          {test === "granger" ? "Effect (Y)" : "Column"}
          <select
            value={column}
            onChange={(e) => setColumn(e.target.value)}
            className="bg-neutral-900 border border-neutral-700 rounded px-2 py-1 text-white text-xs
              focus:outline-none focus:border-[#00FF41]/60"
          >
            {columns.map((c) => <option key={c}>{c}</option>)}
          </select>
        </label>

        {test === "granger" && (
          <label className="flex flex-col gap-1 text-[11px] text-neutral-400">
            Cause (X)
            <select
              value={causedBy}
              onChange={(e) => setCausedBy(e.target.value)}
              className="bg-neutral-900 border border-neutral-700 rounded px-2 py-1 text-white text-xs
                focus:outline-none focus:border-[#00FF41]/60"
            >
              {columns.filter((c) => c !== column).map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
        )}

        {test !== "granger" && (
          <label className="flex flex-col gap-1 text-[11px] text-neutral-400">
            Regression
            <select
              value={regression}
              onChange={(e) => setRegression(e.target.value as RegressionMode)}
              className="bg-neutral-900 border border-neutral-700 rounded px-2 py-1 text-white text-xs
                focus:outline-none focus:border-[#00FF41]/60"
            >
              {REGRESSIONS.map((r) => (
                <option key={r.value} value={r.value}>{r.label}</option>
              ))}
            </select>
          </label>
        )}
      </div>

      {/* Numeric params */}
      <div className="grid grid-cols-2 gap-2">
        <label className="flex flex-col gap-1 text-[11px] text-neutral-400">
          Alpha (α)
          <input
            type="number" min={0.001} max={0.2} step={0.01}
            value={alpha}
            onChange={(e) => setAlpha(+e.target.value)}
            className="bg-neutral-900 border border-neutral-700 rounded px-2 py-1 text-white text-xs
              focus:outline-none focus:border-[#00FF41]/60"
          />
        </label>

        {test === "granger" ? (
          <label className="flex flex-col gap-1 text-[11px] text-neutral-400">
            Max Granger lags
            <input
              type="number" min={1} max={20} step={1}
              value={grangerLag}
              onChange={(e) => setGrangerLag(+e.target.value)}
              className="bg-neutral-900 border border-neutral-700 rounded px-2 py-1 text-white text-xs
                focus:outline-none focus:border-[#00FF41]/60"
            />
          </label>
        ) : (
          <label className="flex flex-col gap-1 text-[11px] text-neutral-400">
            Max lags (auto if blank)
            <input
              type="number" min={1} max={100} step={1}
              value={maxLags}
              onChange={(e) => setMaxLags(e.target.value === "" ? "" : +e.target.value)}
              placeholder="auto"
              className="bg-neutral-900 border border-neutral-700 rounded px-2 py-1 text-white text-xs
                focus:outline-none focus:border-[#00FF41]/60"
            />
          </label>
        )}
      </div>

      {/* Run button */}
      <button
        onClick={run}
        disabled={loading || !datasetId}
        className="w-full py-1.5 rounded text-xs font-bold tracking-widest uppercase
          bg-[#00FF41]/10 border border-[#00FF41]/40 text-[#00FF41]
          hover:bg-[#00FF41]/20 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
      >
        {loading ? "Running…" : "▶  Run Test"}
      </button>

      {error && <p className="text-red-400 text-xs">{error}</p>}

      {/* Results */}
      {result && (
        <div className="rounded border border-neutral-800 p-3 space-y-2 text-xs bg-neutral-900/50">
          <div className="flex items-center justify-between">
            <span className="font-mono text-neutral-300">{result.test.toUpperCase()} · {result.column}</span>
            <Badge ok={result.is_significant} />
          </div>

          <p className="text-neutral-400 text-[11px] leading-relaxed">{result.conclusion}</p>

          <div className="grid grid-cols-2 gap-x-4 gap-y-1 font-mono text-[11px]">
            <span className="text-neutral-500">Test stat</span>
            <span className="text-white">{result.test_statistic.toFixed(4)}</span>
            <span className="text-neutral-500">p-value</span>
            <span className={result.p_value < result.alpha ? "text-[#00FF41]" : "text-red-400"}>
              {result.p_value.toFixed(4)}
            </span>
            <span className="text-neutral-500">α</span>
            <span className="text-white">{result.alpha}</span>
          </div>

          {result.critical_values && (
            <div>
              <p className="text-neutral-500 mb-1">Critical values</p>
              <div className="grid grid-cols-3 gap-1 font-mono text-[10px]">
                {Object.entries(result.critical_values).map(([k, v]) => (
                  <div key={k} className="flex flex-col">
                    <span className="text-neutral-600">{k}</span>
                    <span className="text-neutral-300">{(v as number).toFixed(3)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {result.extra && result.test === "granger" && (
            <div>
              <p className="text-neutral-500 mb-1">p-values by lag</p>
              <div className="flex flex-wrap gap-1">
                {Object.entries(result.extra.all_lags as Record<string, number>).map(([lag, p]) => (
                  <span
                    key={lag}
                    className={`px-1.5 py-0.5 rounded text-[10px] border
                      ${(p as number) < result.alpha
                        ? "border-[#00FF41]/40 text-[#00FF41]"
                        : "border-neutral-700 text-neutral-500"
                      }`}
                  >
                    lag {lag}: {(p as number).toFixed(3)}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {!result && !loading && (
        <div className="flex-1 flex items-center justify-center text-neutral-700 text-xs">
          Configure parameters above and run test
        </div>
      )}
    </div>
  );
}
