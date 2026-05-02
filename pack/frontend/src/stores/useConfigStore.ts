import { create } from "zustand";

interface ConfigState {
  config: Record<string, unknown>;
  dirty: boolean;

  setConfig: (config: Record<string, unknown>) => void;
  updateField: (path: string, value: unknown) => void;
  setDirty: (dirty: boolean) => void;
}

export const useConfigStore = create<ConfigState>((set) => ({
  config: {},
  dirty: false,

  setConfig: (config) => set({ config, dirty: false }),
  updateField: (_path, _value) =>
    set((s) => ({ config: { ...s.config }, dirty: true })),
  setDirty: (dirty) => set({ dirty }),
}));
