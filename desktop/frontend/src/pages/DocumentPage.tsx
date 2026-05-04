import { useEffect, useState } from "react";
import {
  FileText,
  Folder,
  FolderOpen,
  Search,
  Eye,
  FolderInput,
  ArrowRight,
} from "lucide-react";
import { useDocStore, type DocFile } from "@/stores/useDocStore";

const API = "http://localhost:18321/api";

type Category = "all" | "logs" | "qa" | "prd" | "agent_output";

const CATEGORIES: { key: Category; label: string }[] = [
  { key: "all", label: "全部" },
  { key: "logs", label: "日志" },
  { key: "qa", label: "QA报告" },
  { key: "prd", label: "PRD" },
  { key: "agent_output", label: "Agent输出" },
];

/** 递归文件树节点 */
function TreeNode({ node, depth = 0 }: { node: DocFile; depth?: number }) {
  const [open, setOpen] = useState(depth < 1);
  const activeFile = useDocStore((s) => s.activeFile);
  const setActiveFile = useDocStore((s) => s.setActiveFile);

  if (node.is_dir) {
    return (
      <div>
        <button
          onClick={() => setOpen(!open)}
          className="flex w-full items-center gap-1.5 rounded px-2 py-1 text-xs text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200"
          style={{ paddingLeft: `${depth * 12 + 8}px` }}
        >
          {open ? (
            <FolderOpen size={14} className="shrink-0 text-yellow-500" />
          ) : (
            <Folder size={14} className="shrink-0 text-yellow-600" />
          )}
          <span className="truncate">{node.name}</span>
          {node.children && (
            <span className="ml-auto text-zinc-600 text-[10px]">
              {node.children.length}
            </span>
          )}
        </button>
        {open &&
          node.children?.map((child) => (
            <TreeNode key={child.path} node={child} depth={depth + 1} />
          ))}
      </div>
    );
  }

  const isActive = activeFile === node.path;
  return (
    <button
      onClick={() => setActiveFile(node.path)}
      className={`flex w-full items-center gap-1.5 rounded px-2 py-1 text-xs transition ${
        isActive
          ? "bg-blue-600/20 text-blue-300"
          : "text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200"
      }`}
      style={{ paddingLeft: `${depth * 12 + 8}px` }}
    >
      <FileText size={12} className="shrink-0" />
      <span className="truncate">{node.name}</span>
      {node.size != null && (
        <span className="ml-auto text-zinc-600 text-[10px]">
          {node.size > 1024
            ? `${(node.size / 1024).toFixed(0)}K`
            : `${node.size}B`}
        </span>
      )}
    </button>
  );
}

/** 文件预览面板 */
function FilePreview({ path }: { path: string }) {
  const [content, setContent] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    fetch(`${API}/docs/content?path=${encodeURIComponent(path)}`)
      .then((r) => r.json())
      .then((d) => {
        if (d.ok) setContent(d.data.content);
        else setContent(`加载失败: ${d.error}`);
      })
      .catch(() => setContent("加载失败"))
      .finally(() => setLoading(false));
  }, [path]);

  if (loading) {
    return (
      <div className="flex h-full items-center justify-center text-sm text-zinc-500">
        加载中...
      </div>
    );
  }

  return (
    <div className="h-full overflow-auto">
      <div className="sticky top-0 flex items-center gap-2 border-b border-zinc-800 bg-zinc-950/80 px-4 py-2 backdrop-blur">
        <Eye size={14} className="text-zinc-400" />
        <span className="truncate text-xs text-zinc-300">{path}</span>
      </div>
      <pre className="whitespace-pre-wrap p-4 font-mono text-xs leading-relaxed text-zinc-300">
        {content}
      </pre>
    </div>
  );
}

export function DocumentPage() {
  const files = useDocStore((s) => s.files);
  const activeFile = useDocStore((s) => s.activeFile);
  const rootPath = useDocStore((s) => s.rootPath);
  const category = useDocStore((s) => s.filters.category);
  const setFiles = useDocStore((s) => s.setFiles);
  const setRootPath = useDocStore((s) => s.setRootPath);
  const setCategory = useDocStore((s) => s.setCategory);
  const [search, setSearch] = useState("");
  const [pathInput, setPathInput] = useState(rootPath);

  // 加载文件树
  useEffect(() => {
    const params = new URLSearchParams();
    if (rootPath) params.set("root", rootPath);
    if (category !== "all") params.set("category", category);
    const qs = params.toString();

    fetch(`${API}/docs/tree${qs ? `?${qs}` : ""}`)
      .then((r) => r.json())
      .then((d) => {
        if (d.ok) setFiles(d.data);
      })
      .catch(() => {});
  }, [rootPath, category, setFiles]);

  // 同步 pathInput
  useEffect(() => {
    setPathInput(rootPath);
  }, [rootPath]);

  // 路径跳转
  const handlePathGo = () => {
    const trimmed = pathInput.trim();
    if (trimmed !== rootPath) {
      setRootPath(trimmed);
    }
  };

  // 简单前端搜索过滤
  const filterTree = (nodes: DocFile[], q: string): DocFile[] => {
    if (!q) return nodes;
    return nodes.reduce<DocFile[]>((acc, node) => {
      if (node.is_dir) {
        const filtered = filterTree(node.children ?? [], q);
        if (filtered.length > 0) acc.push({ ...node, children: filtered });
      } else if (node.name.toLowerCase().includes(q.toLowerCase())) {
        acc.push(node);
      }
      return acc;
    }, []);
  };

  const visibleFiles = filterTree(files, search);

  return (
    <div className="flex h-full flex-col">
      {/* 顶栏 */}
      <div className="flex items-center gap-3 border-b border-zinc-800 px-6 py-3">
        <h1 className="text-lg font-semibold text-zinc-100 shrink-0">文档中心</h1>

        {/* 路径输入 */}
        <div className="flex items-center gap-1 flex-1 max-w-lg">
          <FolderInput size={14} className="text-zinc-500 shrink-0" />
          <input
            value={pathInput}
            onChange={(e) => setPathInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handlePathGo()}
            placeholder="输入路径浏览 (留空=项目根目录)..."
            className="flex-1 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs text-zinc-200 placeholder:text-zinc-600 focus:border-blue-600 focus:outline-none"
          />
          <button
            onClick={handlePathGo}
            className="rounded-lg border border-zinc-700 p-1.5 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200"
            title="跳转"
          >
            <ArrowRight size={14} />
          </button>
        </div>

        {/* 类别过滤 */}
        <div className="flex gap-1 rounded-lg bg-zinc-800/60 p-0.5 shrink-0">
          {CATEGORIES.map((c) => (
            <button
              key={c.key}
              onClick={() => setCategory(c.key)}
              className={`rounded-md px-2.5 py-1 text-xs transition ${
                category === c.key
                  ? "bg-zinc-700 text-zinc-100"
                  : "text-zinc-500 hover:text-zinc-300"
              }`}
            >
              {c.label}
            </button>
          ))}
        </div>

        {/* 搜索 */}
        <div className="relative shrink-0">
          <Search
            size={14}
            className="absolute left-2.5 top-1/2 -translate-y-1/2 text-zinc-500"
          />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="搜索文件..."
            className="rounded-lg border border-zinc-700 bg-zinc-900 py-1.5 pl-8 pr-3 text-xs text-zinc-200 placeholder:text-zinc-600 focus:border-blue-600 focus:outline-none"
          />
        </div>
      </div>

      {/* 主体: 左树 + 右预览 */}
      <div className="flex flex-1 overflow-hidden">
        {/* 文件树 */}
        <div className="w-72 shrink-0 overflow-y-auto border-r border-zinc-800 py-2">
          {visibleFiles.length === 0 ? (
            <div className="px-4 py-6 text-center text-xs text-zinc-600">
              暂无文件
            </div>
          ) : (
            visibleFiles.map((f) => <TreeNode key={f.path} node={f} />)
          )}
        </div>

        {/* 预览 */}
        <div className="flex-1 overflow-hidden">
          {activeFile ? (
            <FilePreview path={activeFile} />
          ) : (
            <div className="flex h-full items-center justify-center text-sm text-zinc-600">
              选择文件以预览
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
