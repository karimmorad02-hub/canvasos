"use client";

import { useState, useCallback } from "react";
import {
  ComposedChart, Area, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Legend, BarChart, Bar,
} from "recharts";
import {
  runXGBoostForecast,
  type XGBoostForecastBundle,
  type XGBoostTargetResult,
} from "@/lib/api";

const PALETTE = [
  "#00FF41", "#FF6B6B", "#4ECDC4", "#FFE66D",
  "#A29BFE", "#FD79A8", "#74B9FF",
];

interface Props {
  datasetId: string;
  tsCol: string;
  valueCols: string[];
}

export default function ForecastTile({ datasetId, tsCol, valueCols }: Props) {
  const [model] = useState<"xgboost">("xgboost");
  const [horizon, setHorizon] = useState(48);
  const [nLags, setNLags] = useState(24);
  const [targetCols, setTargetCols] = useState<string[]>(valueCols.slice(0, 1));
  const [activeTarget, setActiveTarget] = useState<string>(valueCols[0] ?? "");
  const [result, setResult] = useState<XGBoostForecastBundle | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleTarget = (col: string) => {
    setTargetCols((prev) =>
      prev.includes(col) ? prev.filter((c) => c !== col) : [...prev, col]
    );
  };

  const run = useCallback(async () => {
    if (!datasetId || targetCols.length === 0) return;
    setLoading(true);
    setError(null);
    try {
      const res = await runXGBoostForecast(
        datasetId, tsCol, valueCols, targetCols, horizon, nLags
      );
      setResult(res);
      setActiveTarget(res.targets[0]?.target_col ?? targetCols[0]);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Forecast failed");
    } finally {
      setLoading(false);
    }
  }, [datasetId, tsCol, valueCols, targetCols, horizon, nLags]);

  const activeResult: XGBoostTargetResult | undefined = result?.targets.find(
    (t) => t.target_col === activeTarget
  );

  const forecastChartData = activeResult?.forecast?.map((p) => ({
    name: p.timestamp.slice(11, 16),
    forecast: p.forecast,
    lower: p.lower,
    upper: p.upper,
    // band = difference between upper and lower, used for correct stacked-area PI rendering
    band: p.upper - p.lower,
  })) ?? [];

  const importanceData = activeResult?.feature_importances
    ? Object.entries(activeResult.feature_importances)
        .slice(0, 12)
        .map(([feat, imp]) => ({ feat: feat.replace(/_lag\d+$/, "…$&"), imp: +(imp * 100).toFixed(1) }))
    : [];

  return (
    <div className="h-full flex flex-col gap-3 p-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-[#00FF41] tracking-widest uppercase">
          Forecast · XGBoost
        </h3>
        {result && (
          <span className="text-xs text-neutral-500">
            n_train={activeResult?.n_train ?? "—"} · σ_res=
            {activeResult?.residual_std?.toFixed(3) ?? "—"}
          </span>
        )}
      </div>

      {/* Controls */}
      <div className="grid grid-cols-2 gap-2 text-xs">
        {/* Target column picker */}
        <div className="col-span-2">
          <p className="text-neutral-400 mb-1">Target columns</p>
          <div className="flex flex-wrap gap-1">
            {valueCols.map((col) => (
              <button
                key={col}
                onClick={() => toggleTarget(col)}
                className={`px-2 py-0.5 rounded text-[10px] border transition-colors
                  ${targetCols.includes(col)
                    ? "border-[#00FF41] text-[#00FF41] bg-[#00FF41]/10"
                    : "border-neutral-700 text-neutral-500 hover:border-neutral-500"
                  }`}
              >
                {col}
              </button>
            ))}
          </div>
        </div>

        {/* Horizon */}
        <label className="flex flex-col gap-1 text-neutral-400">
          Horizon: <span className="text-white">{horizon}</span>
          <input
            type="range" min={12} max={336} step={12}
            value={horizon}
            onChange={(e) => setHorizon(+e.target.value)}
            className="accent-[#00FF41]"
          />
        </label>

        {/* Lags */}
        <label className="flex flex-col gap-1 text-neutral-400">
          Lags: <span className="text-white">{nLags}</span>
          <input
            type="range" min={6} max={168} step={6}
            value={nLags}
            onChange={(e) => setNLags(+e.target.value)}
            className="accent-[#00FF41]"
          />
        </label>
      </div>

      {/* Run button */}
      <button
        onClick={run}
        disabled={loading || !datasetId || targetCols.length === 0}
        className="w-full py-1.5 rounded text-xs font-bold tracking-widest uppercase
          bg-[#00FF41]/10 border border-[#00FF41]/40 text-[#00FF41]
          hover:bg-[#00FF41]/20 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
      >
        {loading ? "Running…" : "▶  Run Forecast"}
      </button>

      {error && <p className="text-red-400 text-xs">{error}</p>}

      {/* Tab selector for multiple targets */}
      {result && result.targets.length > 1 && (
        <div className="flex gap-1 flex-wrap">
          {result.targets.map((t, i) => (
            <button
              key={t.target_col}
              onClick={() => setActiveTarget(t.target_col)}
              className={`px-2 py-0.5 rounded text-[10px] border transition-colors
                ${activeTarget === t.target_col
                  ? `border-[${PALETTE[i % PALETTE.length]}] text-[${PALETTE[i % PALETTE.length]}]`
                  : "border-neutral-700 text-neutral-500"
                }`}
            >
              {t.target_col}
            </button>
          ))}
        </div>
      )}

      {/* Forecast chart */}
      {forecastChartData.length > 0 && (
        <div className="h-56">
          <p className="text-[10px] text-neutral-500 mb-1">
            {horizon}-step forecast · 95% PI
          </p>
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={forecastChartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" />
              <XAxis dataKey="name" tick={{ fill: "#555", fontSize: 9 }} interval="preserveStartEnd" />
              <YAxis tick={{ fill: "#555", fontSize: 9 }} domain={["auto", "auto"]} />
              <Tooltip
                contentStyle={{ background: "#111", border: "1px solid #333", fontSize: 11 }}
                labelStyle={{ color: "#888" }}
                formatter={(value: number, name: string, props: { payload?: Record<string, number> }) => {
                  if (name === "band" || name === "95% PI") {
                    // Show actual upper value instead of band width
                    const upper = props.payload?.upper;
                    return upper != null ? [upper.toFixed(2), "Upper PI"] : [null, null];
                  }
                  if (name === "lower") {
                    return [typeof value === "number" ? value.toFixed(2) : value, "Lower PI"];
                  }
                  return [typeof value === "number" ? value.toFixed(2) : value, "Forecast"];
                }}
              />
              {/* PI band: invisible lower base + shaded band on top = correct ribbon */}
              <Area
                type="monotone" dataKey="lower" stackId="pi"
                stroke="none" fill="transparent" fillOpacity={0}
              />
              <Area
                type="monotone" dataKey="band" stackId="pi"
                stroke="none" fill="#00FF41" fillOpacity={0.15}
                name="95% PI"
              />
              <Line
                type="monotone" dataKey="forecast"
                stroke="#00FF41" strokeWidth={2} dot={false}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* Feature importance */}
      {importanceData.length > 0 && (
        <div className="h-32">
          <p className="text-[10px] text-neutral-500 mb-1">Feature Importance (top 12)</p>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={importanceData} layout="vertical" margin={{ left: 60 }}>
              <XAxis type="number" tick={{ fill: "#555", fontSize: 9 }} />
              <YAxis type="category" dataKey="feat" tick={{ fill: "#777", fontSize: 9 }} width={60} />
              <Tooltip
                contentStyle={{ background: "#111", border: "1px solid #333", fontSize: 11 }}
              />
              <Bar dataKey="imp" fill="#00FF41" fillOpacity={0.7} radius={[0, 2, 2, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}

      {!result && !loading && (
        <div className="flex-1 flex items-center justify-center text-neutral-600 text-xs">
          Select targets and click Run Forecast
        </div>
      )}
    </div>
  );
}
