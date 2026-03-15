"use client";

import type { StationarityBundle } from "@/lib/api";
import { clsx } from "clsx";

interface Props {
  bundle: StationarityBundle;
  nRows: number;
}

const CONCLUSION_LABELS: Record<string, string> = {
  stationary: "STATIONARY",
  non_stationary: "NON-STATIONARY",
  inconclusive: "INCONCLUSIVE",
};

export default function StationarityTile({ bundle, nRows }: Props) {
  const { adf, kpss, conclusion, system_health_label, accent_color } = bundle;

  const glow = {
    stationary: "rgba(0,255,65,0.08)",
    non_stationary: "rgba(255,65,65,0.08)",
    inconclusive: "rgba(255,179,0,0.08)",
  }[conclusion] ?? "transparent";

  return (
    <div
      className="bento-tile h-full flex flex-col min-h-[220px]"
      style={{ boxShadow: `inset 0 0 40px ${glow}` }}
    >
      {/* Header */}
      <div className="bento-tile-header">
        <span className="bento-label">System Health</span>
        <span className="status-dot" style={{ backgroundColor: accent_color }} />
      </div>

      {/* Main verdict */}
      <div className="flex-1 flex flex-col items-center justify-center gap-3 p-4">
        <div
          className="font-mono text-lg font-semibold tracking-wider"
          style={{ color: accent_color }}
        >
          {CONCLUSION_LABELS[conclusion]}
        </div>
        <p className="text-xs text-canvas-muted font-mono text-center">
          {system_health_label}
        </p>
        <p className="text-xs text-canvas-muted font-mono">{nRows.toLocaleString()} observations</p>
      </div>

      {/* ADF / KPSS metrics */}
      <div className="grid grid-cols-2 gap-px border-t border-canvas-border">
        <Metric
          label="ADF p-value"
          value={adf.p_value.toFixed(4)}
          good={adf.is_stationary}
        />
        <Metric
          label="KPSS p-value"
          value={kpss.p_value.toFixed(4)}
          good={kpss.is_stationary}
        />
      </div>

      {/* Critical values */}
      <div className="px-4 py-2 border-t border-canvas-border">
        <p className="bento-label mb-1">ADF Critical Values</p>
        <div className="flex gap-3">
          {Object.entries(adf.critical_values).map(([level, val]) => (
            <div key={level} className="text-center">
              <p className="font-mono text-[10px] text-canvas-muted">{level}</p>
              <p
                className="font-mono text-xs"
                style={{
                  color: adf.test_statistic < val ? "#00FF41" : "#6B6B6B",
                }}
              >
                {val.toFixed(2)}
              </p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function Metric({
  label,
  value,
  good,
}: {
  label: string;
  value: string;
  good: boolean;
}) {
  return (
    <div className="flex flex-col items-center py-3 px-2 bg-canvas-bg/30">
      <p className="bento-label mb-1">{label}</p>
      <p
        className="font-mono text-base font-semibold"
        style={{ color: good ? "#00FF41" : "#FF4141" }}
      >
        {value}
      </p>
    </div>
  );
}
