"use client";

import { createContext, useContext, useRef, useCallback } from "react";

interface WSContextValue {
  send: (datasetId: string, command: string) => void;
}

const WSContext = createContext<WSContextValue>({ send: () => {} });

export function WebSocketProvider({ children }: { children: React.ReactNode }) {
  // Shared registry of open WS connections keyed by datasetId
  const registry = useRef<Map<string, WebSocket>>(new Map());

  const send = useCallback((datasetId: string, command: string) => {
    const ws = registry.current.get(datasetId);
    if (ws?.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ command }));
    }
  }, []);

  return <WSContext.Provider value={{ send }}>{children}</WSContext.Provider>;
}

export function useWSContext() {
  return useContext(WSContext);
}
