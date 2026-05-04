import { useState, useEffect } from "react";
import { FileText, Search, FolderOpen } from "lucide-react";

const API = "http://localhost:18321/api";

interface Props {
  onSelect: (filePath: string) => void;
  onCancel: () => void;
}

interface FileEntry {
  name: string;
  path: string;
  is_dir: boolean;
  children?: FileEntry[];
}

/**
 * YAML 指令文件选择器
 * 支持两种方式:
 *   1. 从项目目录列表中选择
 *   2. 打开系统原生文件对话框选择
 */
export function InstructionPicker({ onSelect, onCancel }: Props) {
  const [files, setFiles] = useState<FileEntry[]>([]);
  const [search, setSearch] = useState("");
  const [selectedPath, setSelectedPath] = useState<string | null>(null);
  const [preview, setPreview] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [picking, setPicking] = useState(false);

  // 加载指令文件列表 — 从 instructions 目录浏览
  useEffect(() => {
    setLoading(true);
    // 先获取 instructions 目录路径，再加载文件树
    fetch(`${API}/project/instructions-dir`)
      .then((r) => r.json())
      .then((d) => {
        const root = d.ok ? d.data?.path : "";
        const rootParam = root ? `&root=${encodeURIComponent(root)}` : "";
        return fetch(`${API}/docs/tree?extensions=yaml,yml${rootParam}`);
      })
      .then((r) => r.json())
      .then((d) => {
        if (d.ok) setFiles(d.data ?? []);
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  // 选中文件时加载预览
  useEffect(() => {
    if (!selectedPath) {
      setPreview("");
      return;
    }
    fetch(`${API}/docs/content?path=${encodeURIComponent(selectedPath)}`)
      .then((r) => r.json())
      .then((d) => {
        if (d.ok) setPreview(d.data?.content ?? d.data ?? "");
      })
      .catch(() => setPreview("加载失败"));
  }, [selectedPath]);

  // 打开系统文件选择对话框
  const handleSystemPick = async () => {
    setPicking(true);
    try {
      const r = await fetch(
        `${API}/docs/pick-file?title=${encodeURIComponent("选择 YAML 指令文件")}&filetypes=yaml,yml`
      );
      const d = await r.json();
      if (d.ok && d.data?.path) {
        setSelectedPath(d.data.path);
      }
    } catch {
      // 用户取消或出错
    } finally {
      setPicking(false);
    }
  };

  // 扁平化并过滤 YAML 文件
  const flatFiles = flattenYaml(files).filter(
    (f) => !search || f.name.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="flex h-full flex-col">
      {/* 头部 */}
      <div className="flex items-center justify-between border-b border-zinc-800 px-6 py-3">
        <h2 className="text-base font-semibold text-zinc-100">选择指令文件</h2>
        <div className="flex gap-2">
          <button
            onClick={handleSystemPick}
            disabled={picking}
            className="flex items-center gap-1.5 rounded-lg border border-zinc-600 bg-zinc-800 px-3 py-1.5 text-xs text-zinc-300 hover:bg-zinc-700 hover:text-zinc-100 disabled:opacity-50"
          >
            <FolderOpen size={14} />
            {picking ? "选择中..." : "从系统选择"}
          </button>
          <button
            onClick={onCancel}
            className="rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-400 hover:text-zinc-200"
          >
            取消
          </button>
          <button
            onClick={() => selectedPath && onSelect(selectedPath)}
            disabled={!selectedPath}
            className="rounded-lg bg-blue-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-40"
          >
            确认选择
          </button>
        </div>
      </div>

      <div className="flex flex-1 min-h-0">
        {/* 左侧: 文件列表 */}
        <div className="w-80 shrink-0 border-r border-zinc-800 flex flex-col">
          {/* 搜索 */}
          <div className="p-3">
            <div className="flex items-center gap-2 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5">
              <Search size={14} className="text-zinc-500" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="搜索 YAML 文件..."
                className="flex-1 bg-transparent text-xs text-zinc-200 placeholder:text-zinc-600 focus:outline-none"
              />
            </div>
          </div>

          {/* 文件列表 */}
          <div className="flex-1 overflow-y-auto px-2 pb-2">
            {loading ? (
              <div className="py-8 text-center text-xs text-zinc-600">加载中...</div>
            ) : flatFiles.length === 0 ? (
              <div className="py-8 text-center text-xs text-zinc-600">
                未找到 YAML 文件
              </div>
            ) : (
              <ul className="space-y-0.5">
                {flatFiles.map((f) => (
                  <li key={f.path}>
                    <button
                      onClick={() => setSelectedPath(f.path)}
                      className={`flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-xs transition ${
                        selectedPath === f.path
                          ? "bg-blue-600/15 text-blue-300"
                          : "text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200"
                      }`}
                    >
                      <FileText size={14} className="shrink-0 text-yellow-500/70" />
                      <div className="min-w-0 flex-1">
                        <div className="truncate font-medium">{f.name}</div>
                        <div className="truncate text-zinc-600 mt-0.5">{f.path}</div>
                      </div>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        {/* 右侧: YAML 预览 */}
        <div className="flex-1 flex flex-col min-w-0">
          {selectedPath ? (
            <>
              <div className="border-b border-zinc-800 px-4 py-2.5 text-xs text-zinc-400">
                {selectedPath}
              </div>
              <div className="flex-1 overflow-auto bg-zinc-950 p-4">
                <pre className="whitespace-pre-wrap font-mono text-xs leading-5 text-zinc-300">
                  {preview || "加载中..."}
                </pre>
              </div>
            </>
          ) : (
            <div className="flex flex-1 items-center justify-center text-sm text-zinc-600">
              选择左侧文件预览内容，或点击「从系统选择」浏览本机文件
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

/** 递归扁平化, 只保留 yaml/yml 文件 */
function flattenYaml(entries: FileEntry[]): FileEntry[] {
  const result: FileEntry[] = [];
  for (const e of entries) {
    if (e.is_dir && e.children) {
      result.push(...flattenYaml(e.children));
    } else if (!e.is_dir && /\.ya?ml$/i.test(e.name)) {
      result.push(e);
    }
  }
  return result;
}
