"use client";

import { useState } from "react";
import { applyTransform, type TimePlotData, type TransformResult } from "@/lib/api";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";

interface Props {
  datasetId: string;
  timePlot: TimePlotData;
}

const TRANSFORMS = [
  { value: "none", label: "None" },
  { value: "log", label: "Log" },
  { value: "sqrt", label: "Sqrt" },
  { value: "box_cox", label: "Box-Cox" },
  { value: "difference", label: "Difference" },
];

export default function SignalProcessingTile({ datasetId, timePlot }: Props) {
  const [selectedTransform, setSelectedTransform] = useState("box_cox");
  const [result, setResult] = useState<TransformResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const timestamps = timePlot.series.map((p) => p.timestamp);
  const values = timePlot.series.map((p) => p.value);

  async function run() {
    setLoading(true);
    setError(null);
    try {
      const res = await applyTransform(timestamps, values, selectedTransform);
      setResult(res);
    } catch (e: any) {
      setError(e.message ?? "Transform failed");
    } finally {
      setLoading(false);
    }
  }

  const chartData = result
    ? result.series
        .filter((_, i) => i % Math.max(1, Math.floor(result.series.length / 200)) === 0)
        .map((p) => ({ ts: p.timestamp, value: p.value }))
    : [];

  return (
    <div className="bento-tile h-full flex flex-col min-h-[300px]">
      <div className="bento-tile-header">
        <span className="bento-label">Signal Processing</span>
        {result?.lambda_value != null && (
          <span className="font-mono text-[10px] text-canvas-amber">
            λ={result.lambda_value.toFixed(4)}
          </span>
        )}
      </div>

      {/* Controls */}
      <div className="p-3 border-b border-canvas-border flex items-center gap-2">
        <div className="flex gap-1">
          {TRANSFORMS.map((t) => (
            <button
              key={t.value}
              onClick={() => setSelectedTransform(t.value)}
              className={`px-2 py-1 rounded font-mono text-[10px] transition-colors ${
                selectedTransform === t.value
                  ? "bg-canvas-green text-canvas-bg"
                  : "bg-canvas-bg text-canvas-muted hover:text-canvas-text"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
        <button
          onClick={run}
          disabled={loading}
          className="ml-auto px-3 py-1 rounded font-mono text-[10px] border border-canvas-green text-canvas-green hover:bg-canvas-green hover:text-canvas-bg transition-colors disabled:opacity-40"
        >
          {loading ? "Running…" : "Apply"}
        </button>
      </div>

      {/* Chart */}
      <div className="flex-1 p-2">
        {error && <p className="font-mono text-xs text-canvas-red p-2">{error}</p>}
        {result && chartData.length > 0 && (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData} margin={{ top: 4, right: 4, bottom: 2, left: 0 }}>
              <CartesianGrid stroke="#1F1F1F" strokeDasharray="3 3" />
              <XAxis dataKey="ts" hide />
              <YAxis tick={{ fill: "#6B6B6B", fontSize: 9 }} width={36} />
              <Tooltip
                contentStyle={{ background: "#111", border: "1px solid #1F1F1F", borderRadius: 8 }}
                itemStyle={{ fontSize: 10 }}
                labelFormatter={(v) => new Date(Number(v)).toLocaleDateString()}
              />
              <Line dataKey="value" stroke="#FFB300" dot={false} strokeWidth={1.2} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        )}
        {!result && !loading && (
          <div className="h-full flex items-center justify-center">
            <p className="font-mono text-xs text-canvas-muted">Select a transform and click Apply</p>
          </div>
        )}
      </div>

      {/* Stats comparison */}
      {result && (
        <div className="grid grid-cols-2 gap-px border-t border-canvas-border">
          <StatBlock label="Before" stats={result.original_stats} />
          <StatBlock label="After" stats={result.transformed_stats} />
        </div>
      )}
    </div>
  );
}

function StatBlock({ label, stats }: { label: string; stats: Record<string, number> }) {
  return (
    <div className="p-2">
      <p className="bento-label mb-1">{label}</p>
      {["mean", "std", "skewness"].map((k) => (
        <div key={k} className="flex justify-between">
          <span className="font-mono text-[9px] text-canvas-muted">{k}</span>
          <span className="font-mono text-[9px] text-canvas-text">{stats[k]?.toFixed(3)}</span>
        </div>
      ))}
    </div>
  );
}
