import { create } from "zustand";
import type { LogEntry } from "@/types/events";

interface LogState {
  entries: LogEntry[];
  filters: {
    level: string;
    module: string;
    project: string;
    keyword: string;
  };
  paused: boolean;
  latestEntry: LogEntry | null;

  addEntry: (entry: LogEntry) => void;
  setFilter: (key: keyof LogState["filters"], value: string) => void;
  togglePause: () => void;
  clear: () => void;
}

const MAX_ENTRIES = 5000;

export const useLogStore = create<LogState>((set) => ({
  entries: [],
  filters: { level: "INFO", module: "", project: "", keyword: "" },
  paused: false,
  latestEntry: null,

  addEntry: (entry) =>
    set((s) => ({
      entries: [...s.entries.slice(-(MAX_ENTRIES - 1)), entry],
      latestEntry: entry,
    })),
  setFilter: (key, value) =>
    set((s) => ({ filters: { ...s.filters, [key]: value } })),
  togglePause: () => set((s) => ({ paused: !s.paused })),
  clear: () => set({ entries: [], latestEntry: null }),
}));
