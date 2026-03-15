"use client";

import {
  ComposedChart,
  Line,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";
import type { TimePlotData } from "@/lib/api";
import { useMemo } from "react";

interface Props {
  data: TimePlotData;
  column: string;
}

export default function TimePlotTile({ data, column }: Props) {
  const chartData = useMemo(() => {
    return data.series.map((pt, i) => ({
      ts: pt.timestamp,
      value: pt.value,
      mean: data.rolling.mean[i]?.value ?? null,
      stdUpper: data.rolling.mean[i]
        ? data.rolling.mean[i].value + (data.rolling.std[i]?.value ?? 0)
        : null,
      stdLower: data.rolling.mean[i]
        ? data.rolling.mean[i].value - (data.rolling.std[i]?.value ?? 0)
        : null,
    }));
  }, [data]);

  const downsample = chartData.filter((_, i) => i % Math.max(1, Math.floor(chartData.length / 400)) === 0);

  return (
    <div className="bento-tile h-full flex flex-col min-h-[300px]">
      <div className="bento-tile-header">
        <span className="bento-label">Time Plot – {column}</span>
        <span className="font-mono text-[10px] text-canvas-muted">
          window={data.rolling.window}
        </span>
      </div>
      <div className="flex-1 p-3">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={downsample} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="#1F1F1F" strokeDasharray="3 3" />
            <XAxis
              dataKey="ts"
              tickFormatter={(v) => new Date(v).toLocaleDateString()}
              tick={{ fill: "#6B6B6B", fontSize: 10 }}
              axisLine={{ stroke: "#1F1F1F" }}
            />
            <YAxis tick={{ fill: "#6B6B6B", fontSize: 10 }} axisLine={{ stroke: "#1F1F1F" }} />
            <Tooltip
              contentStyle={{ background: "#111", border: "1px solid #1F1F1F", borderRadius: 8 }}
              labelStyle={{ color: "#6B6B6B", fontSize: 10 }}
              itemStyle={{ color: "#E8E8E8", fontSize: 10 }}
              labelFormatter={(v) => new Date(Number(v)).toLocaleString()}
            />
            {/* 1σ band */}
            <Area
              dataKey="stdUpper"
              stroke="none"
              fill="#00FF41"
              fillOpacity={0.06}
              isAnimationActive={false}
            />
            <Area
              dataKey="stdLower"
              stroke="none"
              fill="#0A0A0A"
              fillOpacity={1}
              isAnimationActive={false}
            />
            {/* Raw series */}
            <Line
              dataKey="value"
              stroke="#00B4FF"
              dot={false}
              strokeWidth={1.2}
              isAnimationActive={false}
            />
            {/* Rolling mean */}
            <Line
              dataKey="mean"
              stroke="#00FF41"
              dot={false}
              strokeWidth={1.5}
              strokeDasharray="4 2"
              isAnimationActive={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
