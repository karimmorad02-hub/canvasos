"use client";

import useSWR from "swr";
import { fetchVisualizationBundle, type VisualizationBundle } from "@/lib/api";
import StationarityTile from "./tiles/StationarityTile";
import TimePlotTile from "./tiles/TimePlotTile";
import SeasonalDecomposeTile from "./tiles/SeasonalDecomposeTile";
import ACFPACFTile from "./tiles/ACFPACFTile";
import SignalProcessingTile from "./tiles/SignalProcessingTile";
import StreamTile from "./tiles/StreamTile";
import ForecastTile from "./tiles/ForecastTile";
import StatTestPanel from "./tiles/StatTestPanel";
import MultivariateTile from "./tiles/MultivariateTile";
import { Loader2 } from "lucide-react";

interface BentoGridProps {
  datasetId: string;
  tsColumn: string;
  valueColumn: string;
  valueColumns: string[];
  allColumns: string[];
  numericColumns: string[];
}

function Tile({
  children,
  style,
}: {
  children: React.ReactNode;
  style?: React.CSSProperties;
}) {
  return (
    <div
      className="bento-tile overflow-hidden"
      style={{ minHeight: 240, ...style }}
    >
      {children}
    </div>
  );
}

export default function BentoGrid({
  datasetId,
  tsColumn,
  valueColumn,
  valueColumns,
  allColumns,
  numericColumns,
}: BentoGridProps) {
  const { data, error, isLoading } = useSWR<VisualizationBundle>(
    datasetId ? ["viz-bundle", datasetId, tsColumn, valueColumn] : null,
    () => fetchVisualizationBundle(datasetId, tsColumn, valueColumn),
    { revalidateOnFocus: false }
  );

  if (isLoading) return <BentoSkeleton />;
  if (error) {
    const isStale = error.message?.toLowerCase().includes("not found");
    return (
      <div className="bento-tile p-6 flex flex-col gap-3">
        <p className="font-mono text-sm text-canvas-red">
          {isStale ? "Session expired — dataset no longer in memory." : `Error: ${error.message}`}
        </p>
        {isStale && (
          <p className="font-mono text-xs text-canvas-muted">
            Re-upload your CSV/Excel file in the sidebar to continue.
          </p>
        )}
      </div>
    );
  }
  if (!data) return null;

  return (
    <div className="grid gap-4" style={{ gridTemplateColumns: "repeat(12, 1fr)" }}>
      {/* ── Row 1: Stationarity (3) + Live Stream (9) ── */}
      <div style={{ gridColumn: "span 3" }}>
        <Tile><StationarityTile bundle={data.stationarity} nRows={data.n_rows} /></Tile>
      </div>
      <div style={{ gridColumn: "span 9" }}>
        <Tile><StreamTile datasetId={datasetId} valueColumn={valueColumn} /></Tile>
      </div>

      {/* ── Row 2: Time Plot (8) + Signal Processing (4) ── */}
      <div style={{ gridColumn: "span 8" }}>
        <Tile><TimePlotTile data={data.time_plot} column={valueColumn} /></Tile>
      </div>
      <div style={{ gridColumn: "span 4" }}>
        <Tile><SignalProcessingTile datasetId={datasetId} timePlot={data.time_plot} /></Tile>
      </div>

      {/* ── Row 3: Seasonal Decompose (6) + ACF/PACF (6) ── */}
      <div style={{ gridColumn: "span 6" }}>
        <Tile><SeasonalDecomposeTile data={data.seasonal_decompose} /></Tile>
      </div>
      <div style={{ gridColumn: "span 6" }}>
        <Tile><ACFPACFTile data={data.acf_pacf} /></Tile>
      </div>

      {/* ── Row 4: Multivariate plot (8) + Stat Test Panel (4) ── */}
      <div style={{ gridColumn: "span 8", minHeight: 320 }}>
        <Tile style={{ height: "100%" }}>
          <MultivariateTile
            datasetId={datasetId}
            tsCol={tsColumn}
            valueCols={valueColumns.length > 0 ? valueColumns : [valueColumn]}
          />
        </Tile>
      </div>
      <div style={{ gridColumn: "span 4", minHeight: 320 }}>
        <Tile style={{ height: "100%" }}>
          <StatTestPanel
            datasetId={datasetId}
            columns={numericColumns.length > 0 ? numericColumns : allColumns.filter((c) => c !== tsColumn)}
          />
        </Tile>
      </div>

      {/* ── Row 5: XGBoost Forecast (full width) ── */}
      <div style={{ gridColumn: "span 12", minHeight: 380 }}>
        <Tile style={{ height: "100%" }}>
          <ForecastTile
            datasetId={datasetId}
            tsCol={tsColumn}
            valueCols={valueColumns.length > 0 ? valueColumns : [valueColumn]}
          />
        </Tile>
      </div>
    </div>
  );
}

function BentoSkeleton() {
  return (
    <div className="flex items-center justify-center h-64">
      <div className="flex flex-col items-center gap-3">
        <Loader2 className="w-6 h-6 text-canvas-green animate-spin" />
        <p className="font-mono text-xs text-canvas-muted">
          Computing visualisation bundle…
        </p>
      </div>
    </div>
  );
}
