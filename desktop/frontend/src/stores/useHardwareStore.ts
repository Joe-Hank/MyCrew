import { create } from "zustand";
import type { HardwareStats } from "@/types/events";

interface HardwareState extends HardwareStats {
  update: (stats: HardwareStats) => void;
}

export const useHardwareStore = create<HardwareState>((set) => ({
  cpu: 0,
  ram: { used: 0, total: 0 },
  gpu: undefined,
  vram: undefined,
  disk_io: "normal",

  update: (stats) => set(stats),
}));
