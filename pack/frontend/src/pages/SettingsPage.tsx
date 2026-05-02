import { useEffect, useState } from "react";
import { Wifi, WifiOff, RefreshCw, Brain, FolderCog, Settings2, Save } from "lucide-react";
import { useMCPStore } from "@/stores/useMCPStore";
import { useConfigStore } from "@/stores/useConfigStore";
import type { MCPConnection, MCPStatus } from "@/types/mcp";

const API = "http://localhost:18321/api";

type SettingsTab = "mcp" | "llm" | "paths" | "app";

const TABS: { key: SettingsTab; label: string; icon: typeof Wifi }[] = [
  { key: "mcp", label: "MCP 连接", icon: Wifi },
  { key: "llm", label: "LLM", icon: Brain },
  { key: "paths", label: "路径", icon: FolderCog },
  { key: "app", label: "应用", icon: Settings2 },
];

/** MCP 状态颜色 */
function mcpColor(status: MCPStatus): string {
  switch (status) {
    case "connected": return "text-green-400";
    case "reconnecting": return "text-yellow-400";
    case "error": return "text-red-400";
    default: return "text-zinc-500";
  }
}

/** MCP 连接卡片 */
function MCPCard({ conn }: { conn: MCPConnection }) {
  const [reconnecting, setReconnecting] = useState(false);

  const handleReconnect = async () => {
    setReconnecting(true);
    try {
      await fetch(`${API}/mcp/${conn.name}/connect`, { method: "POST" });
    } catch { /* ignore */ }
    setTimeout(() => setReconnecting(false), 2000);
  };

  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4 space-y-2">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          {conn.status === "connected" ? (
            <Wifi size={16} className="text-green-400" />
          ) : (
            <WifiOff size={16} className="text-red-400" />
          )}
          <span className="font-medium text-zinc-100">{conn.name}</span>
        </div>
        <button
          onClick={handleReconnect}
          disabled={reconnecting}
          className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-300 disabled:opacity-50"
          title="重连"
        >
          <RefreshCw size={14} className={reconnecting ? "animate-spin" : ""} />
        </button>
      </div>

      <div className="flex items-center gap-3 text-xs">
        <span className={mcpColor(conn.status)}>{conn.status}</span>
        {conn.latency_ms != null && (
          <span className="text-zinc-500">{conn.latency_ms}ms</span>
        )}
        {conn.tool_count != null && (
          <span className="text-zinc-500">{conn.tool_count} tools</span>
        )}
      </div>

      {conn.last_error && (
        <div className="rounded bg-red-900/20 px-2 py-1 text-xs text-red-400 line-clamp-2">
          {conn.last_error}
        </div>
      )}
    </div>
  );
}

/** MCP 面板 */
function MCPPanel() {
  const connections = useMCPStore((s) => s.connections);
  const setConnections = useMCPStore((s) => s.setConnections);
  const [loading, setLoading] = useState(false);

  const fetchMCP = async () => {
    setLoading(true);
    try {
      const r = await fetch(`${API}/mcp/status`);
      const d = await r.json();
      if (d.ok) setConnections(d.data);
    } catch { /* ignore */ }
    setLoading(false);
  };

  useEffect(() => { fetchMCP(); }, []);

  const handleReconnectAll = async () => {
    await fetch(`${API}/mcp/reconnect-all`, { method: "POST" });
    setTimeout(fetchMCP, 2000);
  };

  const connList = Object.values(connections) as MCPConnection[];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-medium text-zinc-300">MCP 连接管理</h2>
        <div className="flex gap-2">
          <button
            onClick={fetchMCP}
            disabled={loading}
            className="flex items-center gap-1 rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-400 hover:text-zinc-200"
          >
            <RefreshCw size={12} className={loading ? "animate-spin" : ""} /> 刷新
          </button>
          <button
            onClick={handleReconnectAll}
            className="flex items-center gap-1 rounded-lg bg-blue-600 px-3 py-1.5 text-xs text-white hover:bg-blue-500"
          >
            全部重连
          </button>
        </div>
      </div>

      {connList.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 px-4 py-8 text-center text-sm text-zinc-600">
          暂无 MCP 连接配置
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {connList.map((c) => <MCPCard key={c.name} conn={c} />)}
        </div>
      )}
    </div>
  );
}

/** 配置编辑面板 (LLM / 路径 / 应用) */
function ConfigPanel({ category }: { category: string }) {
  const setConfig = useConfigStore((s) => s.setConfig);
  const dirty = useConfigStore((s) => s.dirty);
  const setDirty = useConfigStore((s) => s.setDirty);
  const [content, setContent] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch(`${API}/config/${category}`)
      .then((r) => r.json())
      .then((d) => {
        if (d.ok) {
          setConfig(d.data);
          setContent(typeof d.data === "string" ? d.data : JSON.stringify(d.data, null, 2));
        }
      })
      .catch(() => {});
  }, [category, setConfig]);

  const handleSave = async () => {
    setSaving(true);
    setError(null);
    try {
      const r = await fetch(`${API}/config/${category}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content }),
      });
      const d = await r.json();
      if (d.ok) {
        setConfig(d.data);
        setDirty(false);
      } else {
        setError(d.error ?? "保存失败");
      }
    } catch {
      setError("网络错误");
    }
    setSaving(false);
  };

  return (
    <div className="flex h-full flex-col space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-medium text-zinc-300">
          {category === "llm" ? "LLM 配置" : category === "paths" ? "路径配置" : "应用配置"}
        </h2>
        <button
          onClick={handleSave}
          disabled={saving || !dirty}
          className="flex items-center gap-1 rounded-lg bg-blue-600 px-3 py-1.5 text-xs text-white hover:bg-blue-500 disabled:opacity-50"
        >
          <Save size={12} /> {saving ? "保存中..." : "保存"}
        </button>
      </div>

      {error && (
        <div className="rounded bg-red-900/20 px-3 py-2 text-xs text-red-400">{error}</div>
      )}

      <textarea
        value={content}
        onChange={(e) => { setContent(e.target.value); setDirty(true); }}
        spellCheck={false}
        className="flex-1 resize-none rounded-lg border border-zinc-700 bg-zinc-950 p-4 font-mono text-xs leading-relaxed text-zinc-200 placeholder:text-zinc-600 focus:border-blue-600 focus:outline-none"
        placeholder="配置内容..."
      />
    </div>
  );
}

export function SettingsPage() {
  const [tab, setTab] = useState<SettingsTab>("mcp");

  return (
    <div className="flex h-full flex-col">
      {/* 标题 + 标签 */}
      <div className="flex items-center gap-4 border-b border-zinc-800 px-6 py-3">
        <h1 className="text-lg font-semibold text-zinc-100">系统设置</h1>
        <div className="flex gap-1 rounded-lg bg-zinc-800/60 p-0.5">
          {TABS.map((t) => {
            const Icon = t.icon;
            return (
              <button
                key={t.key}
                onClick={() => setTab(t.key)}
                className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs transition ${
                  tab === t.key ? "bg-zinc-700 text-zinc-100" : "text-zinc-500 hover:text-zinc-300"
                }`}
              >
                <Icon size={13} /> {t.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* 内容 */}
      <div className="flex-1 overflow-auto p-6">
        {tab === "mcp" ? (
          <MCPPanel />
        ) : (
          <ConfigPanel category={tab} />
        )}
      </div>
    </div>
  );
}
