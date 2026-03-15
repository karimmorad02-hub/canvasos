"use client";

import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import type { SeasonalDecomposeData } from "@/lib/api";
import { useMemo } from "react";

interface Props {
  data: SeasonalDecomposeData;
}

export default function SeasonalDecomposeTile({ data }: Props) {
  const stride = Math.max(1, Math.floor(data.trend.length / 200));

  const trendData = useMemo(
    () => data.trend.filter((_, i) => i % stride === 0).map((p) => ({ ts: p.timestamp, value: p.value })),
    [data.trend, stride]
  );
  const seasonalData = useMemo(
    () => data.seasonal.filter((_, i) => i % stride === 0).map((p) => ({ ts: p.timestamp, value: p.value })),
    [data.seasonal, stride]
  );
  const residualData = useMemo(
    () => data.residual.filter((_, i) => i % stride === 0).map((p) => ({ ts: p.timestamp, value: p.value })),
    [data.residual, stride]
  );

  const subplots = [
    { label: "Trend", color: "#00FF41", data: trendData },
    { label: "Seasonal", color: "#00B4FF", data: seasonalData },
    { label: "Residual", color: "#FFB300", data: residualData },
  ];

  return (
    <div className="bento-tile h-full flex flex-col min-h-[320px]">
      <div className="bento-tile-header">
        <span className="bento-label">Seasonal Decompose</span>
        <span className="font-mono text-[10px] text-canvas-muted">
          {data.model} · period={data.period}
        </span>
      </div>
      <div className="flex-1 grid grid-rows-3 gap-0 divide-y divide-canvas-border">
        {subplots.map(({ label, color, data: d }) => (
          <div key={label} className="relative">
            <span
              className="absolute top-1 left-3 font-mono text-[9px] z-10"
              style={{ color }}
            >
              {label}
            </span>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={d} margin={{ top: 14, right: 8, bottom: 2, left: 0 }}>
                <CartesianGrid stroke="#1F1F1F" strokeDasharray="3 3" />
                <XAxis dataKey="ts" hide />
                <YAxis tick={{ fill: "#6B6B6B", fontSize: 9 }} axisLine={false} tickLine={false} width={40} />
                <Tooltip
                  contentStyle={{ background: "#111", border: "1px solid #1F1F1F", borderRadius: 8 }}
                  itemStyle={{ fontSize: 10 }}
                  labelFormatter={(v) => new Date(Number(v)).toLocaleDateString()}
                />
                <Line
                  dataKey="value"
                  stroke={color}
                  dot={false}
                  strokeWidth={1.2}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        ))}
      </div>
    </div>
  );
}
