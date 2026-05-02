import { create } from "zustand";
import type { MCPConnection } from "@/types/mcp";

interface MCPState {
  connections: Record<string, MCPConnection>;

  setConnections: (conns: Record<string, MCPConnection>) => void;
  updateConnection: (name: string, partial: Partial<MCPConnection>) => void;
}

export const useMCPStore = create<MCPState>((set) => ({
  connections: {},

  setConnections: (connections) => set({ connections }),
  updateConnection: (name, partial) =>
    set((s) => ({
      connections: {
        ...s.connections,
        [name]: { ...s.connections[name], ...partial },
      },
    })),
}));
