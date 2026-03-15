"use client";

import { useEffect, useState, useMemo } from "react";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, Legend, ResponsiveContainer,
} from "recharts";
import { fetchMultivariateBundle, type MultivariateVisualizationBundle } from "@/lib/api";

const PALETTE = [
  "#00FF41", "#FF6B6B", "#4ECDC4", "#FFE66D",
  "#A29BFE", "#FD79A8", "#74B9FF",
];

interface Props {
  datasetId: string;
  tsCol: string;
  valueCols: string[];
}

function CorrelationHeatmap({ columns, matrix }: { columns: string[]; matrix: number[][] }) {
  const clamp = (v: number) => Math.max(-1, Math.min(1, v));
  const toColor = (v: number) => {
    const c = clamp(v);
    if (c >= 0) {
      const g = Math.round(255 * c);
      return `rgb(0,${g},0)`;
    }
    const r = Math.round(255 * Math.abs(c));
    return `rgb(${r},0,0)`;
  };

  return (
    <div className="overflow-auto">
      <table className="text-[9px] font-mono border-collapse">
        <thead>
          <tr>
            <th className="p-1" />
            {columns.map((c) => (
              <th key={c} className="p-1 text-neutral-500 font-normal max-w-[40px] truncate"
                title={c}>
                {c.slice(0, 6)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {matrix.map((row, i) => (
            <tr key={columns[i]}>
              <td className="p-1 text-neutral-500 pr-2 max-w-[40px] truncate" title={columns[i]}>
                {columns[i].slice(0, 6)}
              </td>
              {row.map((v, j) => (
                <td
                  key={j}
                  className="p-1 text-center rounded"
                  style={{ background: toColor(v), color: Math.abs(v) > 0.4 ? "#000" : "#888" }}
                  title={`${columns[i]} × ${columns[j]}: ${v.toFixed(3)}`}
                >
                  {v.toFixed(2)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function MultivariateTile({ datasetId, tsCol, valueCols }: Props) {
  const [bundle, setBundle] = useState<MultivariateVisualizationBundle | null>(null);
  const [visible, setVisible] = useState<Set<string>>(new Set(valueCols));
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<"lines" | "correlation">("lines");

  useEffect(() => {
    if (!datasetId || valueCols.length === 0) return;
    setLoading(true);
    setError(null);
    fetchMultivariateBundle(datasetId, tsCol, valueCols)
      .then(setBundle)
      .catch((e) => {
        const msg: string = e?.message ?? String(e);
        setError(
          msg.toLowerCase().includes("not found")
            ? "Session expired — re-upload your file in the sidebar."
            : msg
        );
      })
      .finally(() => setLoading(false));
  }, [datasetId, tsCol, valueCols]);

  useEffect(() => {
    setVisible(new Set(valueCols));
  }, [valueCols]);

  const chartData = useMemo(() => {
    if (!bundle) return [];
    return bundle.multi_plot.map((pt) => ({
      time: new Date(pt.timestamp).toLocaleDateString(),
      ...pt.values,
    }));
  }, [bundle]);

  const toggleCol = (col: string) => {
    setVisible((prev) => {
      const next = new Set(prev);
      next.has(col) ? next.delete(col) : next.add(col);
      return next;
    });
  };

  return (
    <div className="h-full flex flex-col gap-2 p-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-[#00FF41] tracking-widest uppercase">
          Multivariate
        </h3>
        <div className="flex gap-1">
          {(["lines", "correlation"] as const).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`px-2 py-0.5 rounded text-[10px] border transition-colors
                ${tab === t
                  ? "border-[#00FF41] text-[#00FF41] bg-[#00FF41]/10"
                  : "border-neutral-700 text-neutral-500"
                }`}
            >
              {t === "lines" ? "Time Plot" : "Correlation"}
            </button>
          ))}
        </div>
      </div>

      {/* Column toggles */}
      <div className="flex flex-wrap gap-1">
        {valueCols.map((col, i) => (
          <button
            key={col}
            onClick={() => toggleCol(col)}
            className={`px-2 py-0.5 rounded text-[10px] border transition-colors`}
            style={{
              borderColor: visible.has(col) ? PALETTE[i % PALETTE.length] : "#333",
              color: visible.has(col) ? PALETTE[i % PALETTE.length] : "#555",
              background: visible.has(col) ? `${PALETTE[i % PALETTE.length]}15` : "transparent",
            }}
          >
            {col}
          </button>
        ))}
      </div>

      {loading && (
        <div className="flex-1 flex items-center justify-center text-neutral-600 text-xs">
          Loading multivariate bundle…
        </div>
      )}
      {error && <p className="text-red-400 text-xs">{error}</p>}

      {bundle && tab === "lines" && (
        <div className="flex-1 min-h-0">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" />
              <XAxis dataKey="time" tick={{ fill: "#555", fontSize: 8 }} interval="preserveStartEnd" />
              <YAxis tick={{ fill: "#555", fontSize: 9 }} />
              <Tooltip
                contentStyle={{ background: "#111", border: "1px solid #333", fontSize: 11 }}
                labelStyle={{ color: "#888" }}
              />
              <Legend
                wrapperStyle={{ fontSize: 10 }}
                formatter={(value) => <span style={{ color: "#888" }}>{value}</span>}
              />
              {valueCols.map((col, i) =>
                visible.has(col) ? (
                  <Line
                    key={col}
                    type="monotone"
                    dataKey={col}
                    stroke={PALETTE[i % PALETTE.length]}
                    strokeWidth={1.5}
                    dot={false}
                    isAnimationActive={false}
                  />
                ) : null
              )}
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}

      {bundle && tab === "correlation" && (
        <div className="flex-1 min-h-0 overflow-auto">
          <p className="text-[10px] text-neutral-500 mb-2">Pearson correlation matrix</p>
          <CorrelationHeatmap
            columns={bundle.correlation.columns}
            matrix={bundle.correlation.matrix}
          />
        </div>
      )}

      {!bundle && !loading && (
        <div className="flex-1 flex items-center justify-center text-neutral-600 text-xs">
          Upload a dataset with multiple columns to visualize
        </div>
      )}
    </div>
  );
}
