import { useEffect, useState, useCallback } from "react";
import {
  Wifi,
  RefreshCw,
  Brain,
  FolderCog,
  Settings2,
  Save,
  Play,
  Square,
  Activity,
  AlertCircle,
  CheckCircle2,
  Circle,
  Loader2,
  ExternalLink,
} from "lucide-react";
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

// ── MCP 状态视觉映射 ──────────────────────────────────────────

function statusIcon(status: MCPStatus, loading: boolean) {
  if (loading) return <Loader2 size={16} className="animate-spin text-blue-400" />;
  switch (status) {
    case "connected":
      return <CheckCircle2 size={16} className="text-green-400" />;
    case "started":
      return <Activity size={16} className="text-yellow-400" />;
    case "error":
      return <AlertCircle size={16} className="text-red-400" />;
    case "not_started":
    default:
      return <Circle size={16} className="text-zinc-500" />;
  }
}

function statusLabel(status: MCPStatus): { text: string; color: string } {
  switch (status) {
    case "connected":
      return { text: "已连接", color: "text-green-400" };
    case "started":
      return { text: "已启动", color: "text-yellow-400" };
    case "error":
      return { text: "错误", color: "text-red-400" };
    case "not_started":
    default:
      return { text: "未启动", color: "text-zinc-500" };
  }
}

function statusBorderColor(status: MCPStatus): string {
  switch (status) {
    case "connected":
      return "border-green-800/50";
    case "started":
      return "border-yellow-800/50";
    case "error":
      return "border-red-800/50";
    default:
      return "border-zinc-800";
  }
}

// ── MCP 卡片组件 ──────────────────────────────────────────────

function MCPCard({ conn }: { conn: MCPConnection }) {
  const loading = useMCPStore((s) => s.loading[conn.name] ?? false);
  const testResult = useMCPStore((s) => s.testResults[conn.name]);
  const startService = useMCPStore((s) => s.startService);
  const stopService = useMCPStore((s) => s.stopService);
  const testConnection = useMCPStore((s) => s.testConnection);
  const updateConfig = useMCPStore((s) => s.updateConfig);

  const [showConfig, setShowConfig] = useState(false);
  const [exePath, setExePath] = useState(conn.associated_exe);

  const isRunning = conn.status === "started" || conn.status === "connected";
  const label = statusLabel(conn.status);

  const handleToggleService = async () => {
    if (isRunning) {
      await stopService(conn.name);
    } else {
      await startService(conn.name);
    }
  };

  const handleTest = async () => {
    await testConnection(conn.name);
  };

  const handleSaveExe = async () => {
    await updateConfig(conn.name, { associated_exe: exePath });
  };

  return (
    <div
      className={`rounded-xl border bg-zinc-900/60 p-4 space-y-3 transition-colors ${statusBorderColor(conn.status)}`}
    >
      {/* 头部: 图标 + 名称 + 状态 */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          {statusIcon(conn.status, loading)}
          <div>
            <span className="font-medium text-zinc-100">{conn.name}</span>
            {conn.description && (
              <div className="text-xs text-zinc-500 mt-0.5">{conn.description}</div>
            )}
          </div>
        </div>
        <span className={`text-xs font-medium ${label.color}`}>{label.text}</span>
      </div>

      {/* 信息行 */}
      <div className="flex flex-wrap items-center gap-3 text-xs text-zinc-500">
        {conn.pid && <span>PID: {conn.pid}</span>}
        {conn.latency_ms != null && <span>{conn.latency_ms}ms</span>}
        {conn.started_at && (
          <span>启动于 {new Date(conn.started_at).toLocaleTimeString()}</span>
        )}
        {conn.command && (
          <span className="font-mono text-zinc-600">
            {conn.command} {conn.args?.join(" ")}
          </span>
        )}
      </div>

      {/* 错误信息 */}
      {conn.error && (
        <div className="rounded-lg bg-red-900/20 px-3 py-2 text-xs text-red-400 leading-relaxed">
          {conn.error}
        </div>
      )}

      {/* 测试结果 */}
      {testResult && (
        <div className="rounded-lg bg-zinc-800/60 px-3 py-2 text-xs space-y-1">
          <div className="flex items-center gap-2">
            <span className="text-zinc-400">服务端:</span>
            {testResult.server_alive ? (
              <span className="text-green-400">✓ 进程存活</span>
            ) : (
              <span className="text-red-400">✗ 进程未运行</span>
            )}
          </div>
          <div className="flex items-center gap-2">
            <span className="text-zinc-400">程序端:</span>
            {testResult.protocol_ok ? (
              <span className="text-green-400">
                ✓ 协议正常{testResult.latency_ms != null && ` (${testResult.latency_ms}ms)`}
              </span>
            ) : (
              <span className="text-red-400">✗ 协议未通</span>
            )}
          </div>
          {testResult.error && (
            <div className="text-red-400/80 mt-1">{testResult.error}</div>
          )}
        </div>
      )}

      {/* 操作按钮 */}
      <div className="flex items-center gap-2 pt-1">
        <button
          onClick={handleToggleService}
          disabled={loading}
          className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition disabled:opacity-50 ${
            isRunning
              ? "bg-red-600/20 text-red-400 hover:bg-red-600/30"
              : "bg-green-600/20 text-green-400 hover:bg-green-600/30"
          }`}
        >
          {loading ? (
            <Loader2 size={12} className="animate-spin" />
          ) : isRunning ? (
            <Square size={12} />
          ) : (
            <Play size={12} />
          )}
          {isRunning ? "关闭服务" : "启动服务"}
        </button>

        <button
          onClick={handleTest}
          disabled={loading}
          className="flex items-center gap-1.5 rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-400 hover:text-zinc-200 hover:border-zinc-600 transition disabled:opacity-50"
        >
          <Activity size={12} />
          测试连接
        </button>

        <button
          onClick={() => setShowConfig(!showConfig)}
          className="ml-auto rounded-lg px-2 py-1.5 text-xs text-zinc-500 hover:text-zinc-300 transition"
        >
          {showConfig ? "收起" : "配置"}
        </button>
      </div>

      {/* 配置面板 (折叠) */}
      {showConfig && (
        <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3 space-y-3">
          {/* 关联 exe */}
          <div className="space-y-1.5">
            <label className="text-xs text-zinc-400">关联程序路径</label>
            <div className="flex gap-2">
              <input
                type="text"
                value={exePath}
                onChange={(e) => setExePath(e.target.value)}
                placeholder="如 C:\Program Files\Blender\blender.exe"
                className="flex-1 rounded-md border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-xs text-zinc-200 placeholder:text-zinc-600 focus:border-blue-600 focus:outline-none"
              />
              <button
                onClick={handleSaveExe}
                className="rounded-md bg-blue-600/20 px-2.5 py-1.5 text-xs text-blue-400 hover:bg-blue-600/30"
              >
                <Save size={12} />
              </button>
            </div>
            <div className="text-xs text-zinc-600">
              启动 MCP 服务时会先启动此程序
            </div>
          </div>

          {/* 测试端点 */}
          {conn.test_endpoint && (
            <div className="space-y-1">
              <label className="text-xs text-zinc-400">测试端点</label>
              <div className="flex items-center gap-2 text-xs text-zinc-500 font-mono">
                <ExternalLink size={11} />
                {conn.test_endpoint}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ── MCP 面板 ──────────────────────────────────────────────────

function MCPPanel() {
  const connections = useMCPStore((s) => s.connections);
  const fetchAll = useMCPStore((s) => s.fetchAll);
  const testAll = useMCPStore((s) => s.testAll);
  const reconnectAll = useMCPStore((s) => s.reconnectAll);
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    fetchAll();
  }, [fetchAll]);

  const handleRefresh = useCallback(async () => {
    setRefreshing(true);
    await fetchAll();
    setRefreshing(false);
  }, [fetchAll]);

  const connList = Object.values(connections);
  const onlineCount = connList.filter((c) => c.status === "connected").length;
  const startedCount = connList.filter((c) => c.status === "started").length;

  return (
    <div className="space-y-5">
      {/* 头部统计 + 操作 */}
      <div className="flex items-center justify-between">
        <div className="space-y-1">
          <h2 className="text-sm font-medium text-zinc-300">MCP 连接管理</h2>
          <div className="flex items-center gap-3 text-xs text-zinc-500">
            <span className="flex items-center gap-1">
              <CheckCircle2 size={11} className="text-green-400" />
              {onlineCount} 已连接
            </span>
            <span className="flex items-center gap-1">
              <Activity size={11} className="text-yellow-400" />
              {startedCount} 已启动
            </span>
            <span className="flex items-center gap-1">
              <Circle size={11} className="text-zinc-500" />
              {connList.length - onlineCount - startedCount} 未启动
            </span>
          </div>
        </div>

        <div className="flex gap-2">
          <button
            onClick={handleRefresh}
            disabled={refreshing}
            className="flex items-center gap-1.5 rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-400 hover:text-zinc-200 transition"
          >
            <RefreshCw size={12} className={refreshing ? "animate-spin" : ""} />
            刷新
          </button>
          <button
            onClick={() => testAll()}
            className="flex items-center gap-1.5 rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-400 hover:text-zinc-200 transition"
          >
            <Activity size={12} />
            全部测试
          </button>
          <button
            onClick={() => reconnectAll()}
            className="flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs text-white hover:bg-blue-500 transition"
          >
            全部重连
          </button>
        </div>
      </div>

      {/* MCP 卡片网格 */}
      {connList.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 px-4 py-10 text-center text-sm text-zinc-600">
          暂无 MCP 连接配置，请检查 .mcp.json 文件
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
          {connList.map((c) => (
            <MCPCard key={c.name} conn={c} />
          ))}
        </div>
      )}
    </div>
  );
}

// ── 配置编辑面板 (LLM / 路径 / 应用) ──────────────────────────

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
        onChange={(e) => {
          setContent(e.target.value);
          setDirty(true);
        }}
        spellCheck={false}
        className="flex-1 resize-none rounded-lg border border-zinc-700 bg-zinc-950 p-4 font-mono text-xs leading-relaxed text-zinc-200 placeholder:text-zinc-600 focus:border-blue-600 focus:outline-none"
        placeholder="配置内容..."
      />
    </div>
  );
}

// ── 主页面 ────────────────────────────────────────────────────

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
                  tab === t.key
                    ? "bg-zinc-700 text-zinc-100"
                    : "text-zinc-500 hover:text-zinc-300"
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
        {tab === "mcp" ? <MCPPanel /> : <ConfigPanel category={tab} />}
      </div>
    </div>
  );
}
