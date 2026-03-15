"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import { Pause, Play, RotateCcw } from "lucide-react";

interface TimePoint { timestamp: number; value: number; }
interface Props {
  datasetId: string;
  valueColumn: string;
  chunkSize?: number;
  intervalMs?: number;
}

const WS_BASE = (process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:4001").replace(/\/$/, "");
const MAX_POINTS = 500;

export default function StreamTile({
  datasetId,
  valueColumn,
  chunkSize = 50,
  intervalMs = 500,
}: Props) {
  const wsRef = useRef<WebSocket | null>(null);
  const [points, setPoints] = useState<TimePoint[]>([]);
  const [status, setStatus] = useState<"connecting" | "live" | "done" | "error">("connecting");
  const [paused, setPaused] = useState(false);
  const [nSent, setNSent] = useState(0);

  const connect = useCallback(() => {
    wsRef.current?.close();
    setPoints([]);
    setNSent(0);
    setStatus("connecting");
    setPaused(false);

    const url = `${WS_BASE}/ws/stream/${datasetId}?column=${encodeURIComponent(valueColumn)}&chunk_size=${chunkSize}&interval_ms=${intervalMs}`;
    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => setStatus("live");

    ws.onmessage = (evt) => {
      const msg = JSON.parse(evt.data);
      if (msg.type === "chunk") {
        setNSent((n) => n + msg.data.length);
        setPoints((prev) => {
          const next = [...prev, ...(msg.data as TimePoint[])];
          return next.slice(-MAX_POINTS);
        });
      } else if (msg.type === "done") {
        setStatus("done");
        setNSent(msg.n_sent);
      } else if (msg.type === "error") {
        setStatus("error");
      }
    };

    ws.onerror = () => setStatus("error");
    ws.onclose = () => {
      if (status !== "done") setStatus("done");
    };
  }, [datasetId, valueColumn, chunkSize, intervalMs]);

  useEffect(() => {
    connect();
    return () => wsRef.current?.close();
  }, [connect]);

  const togglePause = () => {
    if (!wsRef.current) return;
    wsRef.current.send(JSON.stringify({ command: paused ? "resume" : "pause" }));
    setPaused((p) => !p);
  };

  const reset = () => connect();

  const statusColor = {
    connecting: "#FFB300",
    live: "#00FF41",
    done: "#6B6B6B",
    error: "#FF4141",
  }[status];

  return (
    <div className="bento-tile h-full flex flex-col min-h-[220px]">
      <div className="bento-tile-header">
        <div className="flex items-center gap-2">
          <span className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: statusColor }} />
          <span className="bento-label">Live Stream – {valueColumn}</span>
        </div>
        <div className="flex items-center gap-2">
          <span className="font-mono text-[10px] text-canvas-muted">{nSent.toLocaleString()} pts</span>
          <button
            onClick={togglePause}
            className="p-1 rounded hover:bg-canvas-border transition-colors"
            disabled={status === "done" || status === "error"}
          >
            {paused
              ? <Play className="w-3 h-3 text-canvas-green" />
              : <Pause className="w-3 h-3 text-canvas-muted" />}
          </button>
          <button onClick={reset} className="p-1 rounded hover:bg-canvas-border transition-colors">
            <RotateCcw className="w-3 h-3 text-canvas-muted" />
          </button>
        </div>
      </div>

      <div className="flex-1 p-3">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={points} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
            <defs>
              <linearGradient id="streamGradient" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#00FF41" stopOpacity={0.2} />
                <stop offset="95%" stopColor="#00FF41" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid stroke="#1F1F1F" strokeDasharray="3 3" />
            <XAxis
              dataKey="timestamp"
              tickFormatter={(v) => new Date(v).toLocaleTimeString()}
              tick={{ fill: "#6B6B6B", fontSize: 9 }}
              axisLine={{ stroke: "#1F1F1F" }}
            />
            <YAxis tick={{ fill: "#6B6B6B", fontSize: 9 }} axisLine={{ stroke: "#1F1F1F" }} />
            <Tooltip
              contentStyle={{ background: "#111", border: "1px solid #1F1F1F", borderRadius: 8 }}
              itemStyle={{ fontSize: 10 }}
              labelFormatter={(v) => new Date(Number(v)).toLocaleString()}
            />
            <Area
              type="monotone"
              dataKey="value"
              stroke="#00FF41"
              fill="url(#streamGradient)"
              strokeWidth={1.5}
              dot={false}
              isAnimationActive={false}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
