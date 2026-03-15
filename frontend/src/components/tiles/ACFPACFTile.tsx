"use client";

import {
  ComposedChart,
  Bar,
  ReferenceLine,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import type { ACFPACFData } from "@/lib/api";
import { useMemo } from "react";

interface Props {
  data: ACFPACFData;
}

export default function ACFPACFTile({ data }: Props) {
  const acfData = useMemo(
    () =>
      data.lags.map((lag, i) => ({
        lag,
        acf: data.acf_values[i],
        confUp: data.confidence_upper[i],
        confDown: data.confidence_lower[i],
      })),
    [data]
  );

  const pacfData = useMemo(
    () => data.lags.map((lag, i) => ({ lag, pacf: data.pacf_values[i] })),
    [data]
  );

  const confBound = data.confidence_upper[1] ?? 0.2;

  return (
    <div className="bento-tile h-full flex flex-col min-h-[320px]">
      <div className="bento-tile-header">
        <span className="bento-label">ACF / PACF Correlograms</span>
        <span className="font-mono text-[10px] text-canvas-muted">95% CI</span>
      </div>

      <div className="flex-1 grid grid-rows-2 gap-0 divide-y divide-canvas-border">
        {/* ACF */}
        <div className="relative">
          <span className="absolute top-1 left-3 font-mono text-[9px] text-canvas-blue z-10">ACF</span>
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={acfData} margin={{ top: 14, right: 8, bottom: 2, left: 0 }}>
              <CartesianGrid stroke="#1F1F1F" strokeDasharray="3 3" />
              <XAxis dataKey="lag" tick={{ fill: "#6B6B6B", fontSize: 9 }} />
              <YAxis domain={[-1, 1]} tick={{ fill: "#6B6B6B", fontSize: 9 }} width={28} />
              <Tooltip
                contentStyle={{ background: "#111", border: "1px solid #1F1F1F", borderRadius: 8 }}
                itemStyle={{ fontSize: 10 }}
              />
              <ReferenceLine y={confBound} stroke="#00FF41" strokeDasharray="4 2" strokeWidth={0.8} />
              <ReferenceLine y={-confBound} stroke="#00FF41" strokeDasharray="4 2" strokeWidth={0.8} />
              <ReferenceLine y={0} stroke="#1F1F1F" />
              <Bar dataKey="acf" fill="#00B4FF" opacity={0.8} isAnimationActive={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>

        {/* PACF */}
        <div className="relative">
          <span className="absolute top-1 left-3 font-mono text-[9px] text-canvas-amber z-10">PACF</span>
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={pacfData} margin={{ top: 14, right: 8, bottom: 2, left: 0 }}>
              <CartesianGrid stroke="#1F1F1F" strokeDasharray="3 3" />
              <XAxis dataKey="lag" tick={{ fill: "#6B6B6B", fontSize: 9 }} />
              <YAxis domain={[-1, 1]} tick={{ fill: "#6B6B6B", fontSize: 9 }} width={28} />
              <Tooltip
                contentStyle={{ background: "#111", border: "1px solid #1F1F1F", borderRadius: 8 }}
                itemStyle={{ fontSize: 10 }}
              />
              <ReferenceLine y={confBound} stroke="#00FF41" strokeDasharray="4 2" strokeWidth={0.8} />
              <ReferenceLine y={-confBound} stroke="#00FF41" strokeDasharray="4 2" strokeWidth={0.8} />
              <ReferenceLine y={0} stroke="#1F1F1F" />
              <Bar dataKey="pacf" fill="#FFB300" opacity={0.8} isAnimationActive={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
