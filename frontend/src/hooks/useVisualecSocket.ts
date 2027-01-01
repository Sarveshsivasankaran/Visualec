import { useEffect, useRef, useState } from "react";
import { emptyState, SystemState } from "../types";
import { request, socketUrl } from "../api";



export function useVisualecSocket() {
  const [state, setState] = useState<SystemState>(emptyState);
  const [connected, setConnected] = useState(false);
  const retries = useRef(0);
  useEffect(() => {
    let socket: WebSocket | undefined;
    let timer: number | undefined;
    let active = true;
    let received = false;
    let watchdog: number | undefined;
    const connect = () => {
      socket = new WebSocket(socketUrl);
      const current = socket;
      const watch = () => {
        window.clearTimeout(watchdog);
        watchdog = window.setTimeout(() => current.close(), 5000);
      };
      watch();
      socket.onmessage = (event) => {
        if (!active || current !== socket) return;
        try {
          const update = JSON.parse(event.data);
          if (update?.type !== "system_update") return;
          received = true;
          retries.current = 0;
          setState(update);
          setConnected(true);
          watch();
        } catch { /* Ignore non-JSON heartbeats. */ }
      };
      socket.onclose = () => {
        if (!active || current !== socket) return;
        window.clearTimeout(watchdog);
        setConnected(false);
        if (active) timer = window.setTimeout(connect, Math.min(10_000, 700 * 2 ** retries.current++));
      };
    };
    connect();
    request<SystemState>("/api/system/status").then(snapshot => {
      if (active && !received) setState(snapshot);
    }).catch(() => undefined);
    return () => { active = false; window.clearTimeout(watchdog); if (timer) clearTimeout(timer); socket?.close(); };
  }, []);
  return {state, connected, setState};
}
