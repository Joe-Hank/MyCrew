import { create } from "zustand";
import type { MCPConnection, MCPTestResult } from "@/types/mcp";

const API = "http://localhost:18321/api";

interface MCPState {
  connections: Record<string, MCPConnection>;
  loading: Record<string, boolean>; // per-server loading state
  testResults: Record<string, MCPTestResult>;

  setConnections: (list: MCPConnection[]) => void;
  updateConnection: (name: string, partial: Partial<MCPConnection>) => void;
  setLoading: (name: string, v: boolean) => void;
  setTestResult: (name: string, result: MCPTestResult) => void;

  // API actions
  fetchAll: () => Promise<void>;
  startService: (name: string) => Promise<void>;
  stopService: (name: string) => Promise<void>;
  testConnection: (name: string) => Promise<void>;
  testAll: () => Promise<void>;
  reconnectAll: () => Promise<void>;
  updateConfig: (name: string, updates: Record<string, unknown>) => Promise<void>;
}

export const useMCPStore = create<MCPState>((set, get) => ({
  connections: {},
  loading: {},
  testResults: {},

  setConnections: (list) => {
    const map: Record<string, MCPConnection> = {};
    for (const c of list) {
      map[c.name] = c;
    }
    set({ connections: map });
  },

  updateConnection: (name, partial) =>
    set((s) => ({
      connections: {
        ...s.connections,
        [name]: { ...s.connections[name], ...partial },
      },
    })),

  setLoading: (name, v) =>
    set((s) => ({ loading: { ...s.loading, [name]: v } })),

  setTestResult: (name, result) =>
    set((s) => ({ testResults: { ...s.testResults, [name]: result } })),

  fetchAll: async () => {
    try {
      const r = await fetch(`${API}/mcp/status`);
      const d = await r.json();
      if (d.ok && Array.isArray(d.data)) {
        get().setConnections(d.data);
      }
    } catch {
      /* ignore */
    }
  },

  startService: async (name) => {
    get().setLoading(name, true);
    try {
      const r = await fetch(`${API}/mcp/${name}/start`, { method: "POST" });
      const d = await r.json();
      if (d.ok && d.data) {
        get().updateConnection(name, d.data);
      }
    } catch {
      /* ignore */
    }
    get().setLoading(name, false);
  },

  stopService: async (name) => {
    get().setLoading(name, true);
    try {
      const r = await fetch(`${API}/mcp/${name}/stop`, { method: "POST" });
      const d = await r.json();
      if (d.ok && d.data) {
        get().updateConnection(name, d.data);
      }
    } catch {
      /* ignore */
    }
    get().setLoading(name, false);
  },

  testConnection: async (name) => {
    get().setLoading(name, true);
    try {
      const r = await fetch(`${API}/mcp/${name}/test`, { method: "POST" });
      const d = await r.json();
      if (d.ok && d.data) {
        get().setTestResult(name, d.data);
        // Also refresh the connection status
        await get().fetchAll();
      }
    } catch {
      /* ignore */
    }
    get().setLoading(name, false);
  },

  testAll: async () => {
    try {
      const r = await fetch(`${API}/mcp/test-all`, { method: "POST" });
      const d = await r.json();
      if (d.ok && Array.isArray(d.data)) {
        for (const result of d.data) {
          get().setTestResult(result.name, result);
        }
        await get().fetchAll();
      }
    } catch {
      /* ignore */
    }
  },

  reconnectAll: async () => {
    try {
      await fetch(`${API}/mcp/reconnect-all`, { method: "POST" });
      // Wait a bit then refresh
      setTimeout(() => get().fetchAll(), 3000);
    } catch {
      /* ignore */
    }
  },

  updateConfig: async (name, updates) => {
    try {
      const r = await fetch(`${API}/mcp/${name}/config`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(updates),
      });
      const d = await r.json();
      if (d.ok && d.data) {
        get().updateConnection(name, d.data);
      }
    } catch {
      /* ignore */
    }
  },
}));
