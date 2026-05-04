import { create } from "zustand";

export interface DocFile {
  path: string;
  name: string;
  is_dir: boolean;
  children?: DocFile[];
  size?: number;
  modified?: string;
  ext?: string | null;
}

interface DocState {
  files: DocFile[];
  activeFile: string | null;
  rootPath: string;  // 当前浏览的根路径
  filters: {
    category: "all" | "logs" | "qa" | "prd" | "agent_output";
  };

  setFiles: (files: DocFile[]) => void;
  setActiveFile: (path: string | null) => void;
  setRootPath: (path: string) => void;
  setCategory: (cat: DocState["filters"]["category"]) => void;
}

export const useDocStore = create<DocState>((set) => ({
  files: [],
  activeFile: null,
  rootPath: "",  // 空字符串表示使用后端默认根目录
  filters: { category: "all" },

  setFiles: (files) => set({ files }),
  setActiveFile: (path) => set({ activeFile: path }),
  setRootPath: (rootPath) => set({ rootPath, files: [], activeFile: null }),
  setCategory: (category) => set({ filters: { category } }),
}));
