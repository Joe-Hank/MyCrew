import { create } from "zustand";

interface UIState {
  sidebarExpanded: boolean;
  bottomPanelHeight: number;
  aiPanelOpen: boolean;
  aiPanelWidth: number;
  theme: "light" | "dark" | "system";

  toggleSidebar: () => void;
  toggleLogPanel: () => void;
  setBottomPanelHeight: (h: number) => void;
  toggleAIPanel: () => void;
  setTheme: (t: "light" | "dark" | "system") => void;
}

export const useUIStore = create<UIState>((set) => ({
  sidebarExpanded: false,
  bottomPanelHeight: 32,
  aiPanelOpen: false,
  aiPanelWidth: 360,
  theme: "dark",

  toggleSidebar: () => set((s) => ({ sidebarExpanded: !s.sidebarExpanded })),
  toggleLogPanel: () =>
    set((s) => ({
      bottomPanelHeight: s.bottomPanelHeight <= 32 ? 200 : 32,
    })),
  setBottomPanelHeight: (h) => set({ bottomPanelHeight: Math.max(32, Math.min(h, 600)) }),
  toggleAIPanel: () => set((s) => ({ aiPanelOpen: !s.aiPanelOpen })),
  setTheme: (theme) => set({ theme }),
}));
