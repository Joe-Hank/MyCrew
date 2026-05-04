import { useEffect, useState, useMemo, useCallback } from "react";
import {
  Users,
  GitBranch,
  Bot,
  Shield,
  Wrench,
  Zap,
  Search,
  Tag,
  TrendingDown,
  X,
  Plus,
  Save,
  RotateCcw,
} from "lucide-react";
import { useAgentStore } from "@/stores/useAgentStore";
import { useAIStore } from "@/stores/useAIStore";
import { useMCPStore } from "@/stores/useMCPStore";
import { useLLMStore } from "@/stores/useLLMStore";
import type { AgentConfig, CrewConfig, SkillRecord } from "@/types/agent";
import { StatusDot } from "@/components/common/StatusDot";
import { api } from "@/hooks/useApi";

const API = "http://localhost:18321/api";

type Tab = "agents" | "crews" | "skills";

/** Agent 卡片 */
function AgentCard({
  agent,
  selected,
  onSelect,
}: {
  agent: AgentConfig;
  selected: boolean;
  onSelect: (key: string) => void;
}) {
  const updateAgent = useAgentStore((s) => s.updateAgent);
  const mcpConnections = useMCPStore((s) => s.connections);
  const llmProviders = useLLMStore((s) => s.providers);
  const findProvider = useLLMStore((s) => s.findProvider);
  const getModels = useLLMStore((s) => s.getModels);
  const [showMcpAdd, setShowMcpAdd] = useState(false);

  const providerId = findProvider(agent.model);
  const versions = getModels(providerId);

  // 所有可用 MCP 名称（排除已添加的）
  const availableMcps = useMemo(() => {
    const allNames = Object.keys(mcpConnections);
    return allNames.filter((n) => !agent.mcps.includes(n));
  }, [mcpConnections, agent.mcps]);

  const handleProviderChange = async (newProvider: string) => {
    const newModels = getModels(newProvider);
    if (!newModels?.length) return;
    const newModel = newModels[0];
    updateAgent(agent.key, { model: newModel });
    await api.updateAgent(agent.key, { model: newModel });
  };

  const handleVersionChange = async (newModel: string) => {
    updateAgent(agent.key, { model: newModel });
    await api.updateAgent(agent.key, { model: newModel });
  };

  const handleRemoveMcp = async (mcpName: string) => {
    const newMcps = agent.mcps.filter((m) => m !== mcpName);
    updateAgent(agent.key, { mcps: newMcps });
    await api.updateAgent(agent.key, { mcps: newMcps });
  };

  const handleAddMcp = async (mcpName: string) => {
    const newMcps = [...agent.mcps, mcpName];
    updateAgent(agent.key, { mcps: newMcps });
    await api.updateAgent(agent.key, { mcps: newMcps });
    setShowMcpAdd(false);
  };

  return (
    <div
      className={`rounded-xl border p-4 space-y-3 cursor-pointer transition ${
        selected
          ? "border-blue-500/50 bg-blue-950/20"
          : "border-zinc-800 bg-zinc-900/60 hover:border-zinc-700"
      }`}
      onClick={() => onSelect(agent.key)}
    >
      {/* 头部 */}
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-2">
          <Bot size={18} className="text-blue-400" />
          <span className="font-medium text-zinc-100">{agent.name}</span>
        </div>
        <StatusDot status={agent.available ? "connected" : "error"} />
      </div>

      {/* 角色 & 目标 */}
      <div className="space-y-1 text-xs text-zinc-400">
        <div className="flex items-center gap-1.5">
          <Shield size={12} />
          <span className="text-zinc-300">{agent.role}</span>
        </div>
        <p className="line-clamp-2">{agent.goal}</p>
      </div>

      {/* LLM 双级下拉 */}
      <div className="flex gap-1.5" onClick={(e) => e.stopPropagation()}>
        <select
          value={providerId}
          onChange={(e) => handleProviderChange(e.target.value)}
          className="rounded bg-zinc-800 px-1.5 py-0.5 text-xs text-zinc-300 border border-zinc-700 focus:outline-none focus:border-blue-500"
        >
          {llmProviders.map((p) => (
            <option key={p.id} value={p.id}>{p.name}</option>
          ))}
        </select>
        <select
          value={agent.model}
          onChange={(e) => handleVersionChange(e.target.value)}
          className="rounded bg-zinc-800 px-1.5 py-0.5 text-xs text-zinc-300 border border-zinc-700 focus:outline-none focus:border-blue-500 flex-1 min-w-0"
        >
          {versions.map((v: string) => (
            <option key={v} value={v}>{v}</option>
          ))}
          {!versions.includes(agent.model) && (
            <option value={agent.model}>{agent.model}</option>
          )}
        </select>
      </div>

      {/* MCP 工具 (增删) */}
      <div className="flex flex-wrap gap-1.5" onClick={(e) => e.stopPropagation()}>
        {agent.mcps.map((m) => (
          <span key={m} className="group flex items-center gap-0.5 rounded bg-zinc-800 px-2 py-0.5 text-xs text-zinc-500">
            <Wrench size={10} />
            {m}
            <button
              onClick={() => handleRemoveMcp(m)}
              className="ml-0.5 opacity-0 group-hover:opacity-100 text-zinc-600 hover:text-red-400 transition"
            >
              <X size={10} />
            </button>
          </span>
        ))}
        {/* 添加 MCP */}
        <div className="relative">
          <button
            onClick={() => setShowMcpAdd(!showMcpAdd)}
            className="flex items-center gap-0.5 rounded border border-dashed border-zinc-700 px-1.5 py-0.5 text-xs text-zinc-600 hover:text-zinc-400 hover:border-zinc-500"
          >
            <Plus size={10} />
          </button>
          {showMcpAdd && availableMcps.length > 0 && (
            <div className="absolute left-0 top-full mt-1 z-20 rounded-lg border border-zinc-700 bg-zinc-900 py-1 shadow-xl min-w-[140px]">
              {availableMcps.map((m) => (
                <button
                  key={m}
                  onClick={() => handleAddMcp(m)}
                  className="block w-full px-3 py-1.5 text-left text-xs text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200"
                >
                  {m}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* 不可用原因 */}
      {!agent.available && agent.unavailable_reason && (
        <div className="rounded bg-red-900/20 px-2 py-1 text-xs text-red-400">
          {agent.unavailable_reason}
        </div>
      )}
    </div>
  );
}

/** Crew 卡片 */
function CrewCard({ crew }: { crew: CrewConfig }) {
  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4 space-y-3">
      <div className="flex items-center gap-2">
        <GitBranch size={18} className="text-purple-400" />
        <span className="font-medium text-zinc-100">{crew.name}</span>
        <span className="ml-auto rounded bg-zinc-800 px-2 py-0.5 text-xs text-zinc-400">
          {crew.process_type}
        </span>
      </div>
      <div className="flex flex-wrap gap-1.5">
        {crew.agents.map((a) => (
          <span key={a} className="rounded bg-blue-900/30 px-2 py-0.5 text-xs text-blue-300">
            {a}
          </span>
        ))}
      </div>
      <div className="text-xs text-zinc-500">{crew.task_count} 个任务</div>
    </div>
  );
}

/** 压缩状态指示器 */
function CompressionIndicator() {
  const compression = useAIStore((s) => s.compressionStatus);
  const pct = compression.threshold > 0
    ? Math.round((compression.tokenUsed / compression.threshold) * 100)
    : 0;
  const barColor = pct > 85 ? "bg-red-500" : pct > 60 ? "bg-yellow-500" : "bg-blue-500";

  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4 space-y-2">
      <div className="flex items-center gap-2 text-sm font-medium text-zinc-300">
        <TrendingDown size={14} className="text-purple-400" />
        上下文压缩
      </div>
      <div className="space-y-1">
        <div className="flex justify-between text-xs">
          <span className="text-zinc-400">Token 使用</span>
          <span className="font-mono text-zinc-300">
            {(compression.tokenUsed / 1000).toFixed(1)}k / {(compression.threshold / 1000).toFixed(0)}k
          </span>
        </div>
        <div className="h-1.5 rounded-full bg-zinc-700">
          <div
            className={`h-full rounded-full transition-all ${barColor}`}
            style={{ width: `${Math.min(pct, 100)}%` }}
          />
        </div>
        <div className="text-xs text-zinc-600">
          {pct > 80
            ? "接近阈值, 即将触发压缩"
            : pct > 50
              ? "Token 使用正常"
              : "Token 余量充足"}
        </div>
      </div>
    </div>
  );
}

/** 技能池面板 */
function SkillPoolPanel() {
  const skillPool = useAgentStore((s) => s.skillPool);
  const [search, setSearch] = useState("");
  const [tagFilter, setTagFilter] = useState<string | null>(null);

  // 扁平化所有技能
  const allSkills = useMemo(() => {
    const result: (SkillRecord & { _agent: string })[] = [];
    for (const [agent, skills] of Object.entries(skillPool)) {
      for (const sk of skills) {
        result.push({ ...sk, _agent: agent });
      }
    }
    return result.sort((a, b) => b.created_at.localeCompare(a.created_at));
  }, [skillPool]);

  // 收集所有标签
  const allTags = useMemo(() => {
    const tags = new Set<string>();
    for (const sk of allSkills) {
      for (const t of sk.tags) tags.add(t);
    }
    return Array.from(tags).sort();
  }, [allSkills]);

  // 过滤
  const filtered = useMemo(() => {
    return allSkills.filter((sk) => {
      if (tagFilter && !sk.tags.includes(tagFilter)) return false;
      if (search && !sk.summary.toLowerCase().includes(search.toLowerCase())) return false;
      return true;
    });
  }, [allSkills, search, tagFilter]);

  const totalSaved = allSkills.reduce((sum, sk) => sum + (sk.token_before - sk.token_after), 0);

  return (
    <div className="space-y-4">
      {/* 统计 + 压缩 */}
      <div className="grid grid-cols-3 gap-4">
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
          <div className="text-2xl font-semibold text-zinc-100">{allSkills.length}</div>
          <div className="text-xs text-zinc-500">总技能数</div>
        </div>
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
          <div className="text-2xl font-semibold text-zinc-100">{Object.keys(skillPool).length}</div>
          <div className="text-xs text-zinc-500">Agent 数</div>
        </div>
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
          <div className="text-2xl font-semibold text-green-400">
            {totalSaved > 0 ? `-${(totalSaved / 1000).toFixed(1)}k` : "0"}
          </div>
          <div className="text-xs text-zinc-500">Token 节省</div>
        </div>
      </div>

      <CompressionIndicator />

      {/* 搜索 + 标签过滤 */}
      <div className="flex items-center gap-3">
        <div className="flex items-center gap-2 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 flex-1">
          <Search size={14} className="text-zinc-500" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="搜索技能..."
            className="flex-1 bg-transparent text-xs text-zinc-200 placeholder:text-zinc-600 focus:outline-none"
          />
        </div>
        <div className="flex flex-wrap gap-1">
          <button
            onClick={() => setTagFilter(null)}
            className={`rounded px-2 py-1 text-xs transition ${
              !tagFilter ? "bg-blue-600/20 text-blue-400" : "bg-zinc-800 text-zinc-500 hover:text-zinc-300"
            }`}
          >
            全部
          </button>
          {allTags.slice(0, 8).map((t) => (
            <button
              key={t}
              onClick={() => setTagFilter(tagFilter === t ? null : t)}
              className={`flex items-center gap-1 rounded px-2 py-1 text-xs transition ${
                tagFilter === t ? "bg-purple-600/20 text-purple-400" : "bg-zinc-800 text-zinc-500 hover:text-zinc-300"
              }`}
            >
              <Tag size={10} />
              {t}
            </button>
          ))}
        </div>
      </div>

      {/* 技能列表 */}
      {filtered.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 px-4 py-8 text-center text-sm text-zinc-600">
          {allSkills.length === 0 ? "暂无技能记录, 执行任务后自动积累" : "无匹配结果"}
        </div>
      ) : (
        <div className="space-y-2">
          {filtered.map((sk) => (
            <div
              key={sk.id}
              className="rounded-xl border border-zinc-800 bg-zinc-900/60 px-4 py-3 space-y-1.5"
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Zap size={12} className="text-yellow-400" />
                  <span className="text-sm text-zinc-200">{sk.summary}</span>
                </div>
                <span className="text-xs text-zinc-600">
                  {new Date(sk.created_at).toLocaleDateString()}
                </span>
              </div>
              <div className="flex items-center gap-3 text-xs text-zinc-500">
                <span>Agent: <span className="text-zinc-400">{sk._agent}</span></span>
                {sk.task_id && <span>Task: {sk.task_id}</span>}
                <span className="text-green-500/70">
                  {sk.token_before}→{sk.token_after} tokens
                </span>
              </div>
              <div className="flex gap-1">
                {sk.tags.map((t) => (
                  <span
                    key={t}
                    className="rounded bg-zinc-800 px-1.5 py-0.5 text-xs text-zinc-500"
                  >
                    {t}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/** Agent 详情编辑面板 */
function AgentDetailPanel({
  agent,
  onClose,
}: {
  agent: AgentConfig;
  onClose: () => void;
}) {
  const updateAgent = useAgentStore((s) => s.updateAgent);
  const [draft, setDraft] = useState({ ...agent });
  const [saving, setSaving] = useState(false);
  const dirty = JSON.stringify(draft) !== JSON.stringify(agent);

  // agent 变化时重置 draft
  useEffect(() => { setDraft({ ...agent }); }, [agent]);

  const handleSave = async () => {
    setSaving(true);
    try {
      const { key, available, unavailable_reason, ...data } = draft;
      updateAgent(agent.key, data);
      await api.updateAgent(agent.key, data);
    } finally {
      setSaving(false);
    }
  };

  const handleReset = () => setDraft({ ...agent });

  return (
    <div className="flex h-full flex-col border-l border-zinc-800 bg-zinc-900/50">
      {/* 头部 */}
      <div className="flex items-center justify-between border-b border-zinc-800 px-4 py-3">
        <div className="flex items-center gap-2">
          <Bot size={16} className="text-blue-400" />
          <span className="text-sm font-medium text-zinc-100">{agent.name}</span>
        </div>
        <button onClick={onClose} className="text-zinc-500 hover:text-zinc-300">
          <X size={16} />
        </button>
      </div>

      {/* 内容 */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {/* Backstory (大文本块) */}
        <div>
          <label className="mb-1 block text-xs font-medium text-zinc-400">Backstory</label>
          <textarea
            value={draft.backstory}
            onChange={(e) => setDraft({ ...draft, backstory: e.target.value })}
            rows={10}
            className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-xs leading-5 text-zinc-300 placeholder:text-zinc-600 focus:border-blue-500 focus:outline-none resize-y"
          />
        </div>

        {/* Role */}
        <div>
          <label className="mb-1 block text-xs font-medium text-zinc-400">Role</label>
          <input
            value={draft.role}
            onChange={(e) => setDraft({ ...draft, role: e.target.value })}
            className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-1.5 text-xs text-zinc-300 focus:border-blue-500 focus:outline-none"
          />
        </div>

        {/* Goal */}
        <div>
          <label className="mb-1 block text-xs font-medium text-zinc-400">Goal</label>
          <textarea
            value={draft.goal}
            onChange={(e) => setDraft({ ...draft, goal: e.target.value })}
            rows={3}
            className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-xs leading-5 text-zinc-300 focus:border-blue-500 focus:outline-none resize-y"
          />
        </div>

        {/* Constraints */}
        <div>
          <label className="mb-1 block text-xs font-medium text-zinc-400">
            Constraints ({draft.constraints.length})
          </label>
          <div className="space-y-1">
            {draft.constraints.map((c, i) => (
              <div key={i} className="flex items-start gap-1">
                <input
                  value={c}
                  onChange={(e) => {
                    const next = [...draft.constraints];
                    next[i] = e.target.value;
                    setDraft({ ...draft, constraints: next });
                  }}
                  className="flex-1 rounded border border-zinc-700 bg-zinc-950 px-2 py-1 text-xs text-zinc-300 focus:border-blue-500 focus:outline-none"
                />
                <button
                  onClick={() => setDraft({ ...draft, constraints: draft.constraints.filter((_, j) => j !== i) })}
                  className="mt-0.5 text-zinc-600 hover:text-red-400"
                >
                  <X size={12} />
                </button>
              </div>
            ))}
            <button
              onClick={() => setDraft({ ...draft, constraints: [...draft.constraints, ""] })}
              className="flex items-center gap-1 text-xs text-zinc-600 hover:text-zinc-400"
            >
              <Plus size={12} /> 添加约束
            </button>
          </div>
        </div>

        {/* Model */}
        <div>
          <label className="mb-1 block text-xs font-medium text-zinc-400">Model</label>
          <input
            value={draft.model}
            onChange={(e) => setDraft({ ...draft, model: e.target.value })}
            className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-1.5 text-xs text-zinc-300 focus:border-blue-500 focus:outline-none"
          />
        </div>

        {/* Tools Preset */}
        <div>
          <label className="mb-1 block text-xs font-medium text-zinc-400">Tools Preset</label>
          <input
            value={draft.tools_preset}
            onChange={(e) => setDraft({ ...draft, tools_preset: e.target.value })}
            className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-1.5 text-xs text-zinc-300 focus:border-blue-500 focus:outline-none"
          />
        </div>
      </div>

      {/* 底部操作 */}
      {dirty && (
        <div className="flex items-center gap-2 border-t border-zinc-800 px-4 py-3">
          <button
            onClick={handleSave}
            disabled={saving}
            className="flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-50"
          >
            <Save size={12} />
            {saving ? "保存中..." : "保存"}
          </button>
          <button
            onClick={handleReset}
            className="flex items-center gap-1.5 rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-400 hover:text-zinc-200"
          >
            <RotateCcw size={12} />
            重置
          </button>
        </div>
      )}
    </div>
  );
}

export function EmployeePage() {
  const [tab, setTab] = useState<Tab>("agents");
  const [selectedAgentKey, setSelectedAgentKey] = useState<string | null>(null);
  const agents = useAgentStore((s) => s.agents);
  const crews = useAgentStore((s) => s.crews);
  const skillPool = useAgentStore((s) => s.skillPool);
  const setAgents = useAgentStore((s) => s.setAgents);
  const setCrews = useAgentStore((s) => s.setCrews);

  const totalSkills = Object.values(skillPool).reduce((sum, arr) => sum + arr.length, 0);
  const selectedAgent = selectedAgentKey ? agents.find((a) => a.key === selectedAgentKey) : null;
  const detailOpen = tab === "agents" && !!selectedAgent;

  // 卡片列数: 有详情面板时 2 列, 否则 3 列
  const gridCols = detailOpen
    ? "grid-cols-1 md:grid-cols-1 xl:grid-cols-2"
    : "grid-cols-1 md:grid-cols-2 xl:grid-cols-3";

  useEffect(() => {
    fetch(`${API}/agents`).then((r) => r.json()).then((d) => {
      if (d.ok) setAgents(d.data);
    }).catch(() => {});
    fetch(`${API}/crews`).then((r) => r.json()).then((d) => {
      if (d.ok) setCrews(d.data);
    }).catch(() => {});
  }, [setAgents, setCrews]);

  // 切换 tab 时关闭详情
  useEffect(() => { setSelectedAgentKey(null); }, [tab]);

  const handleSelectAgent = useCallback((key: string) => {
    setSelectedAgentKey((prev) => (prev === key ? null : key));
  }, []);

  return (
    <div className="flex h-full flex-col">
      {/* 头部 + 标签 */}
      <div className="shrink-0 space-y-4 px-6 pt-6">
        <h1 className="text-xl font-semibold text-zinc-100">员工管理</h1>
        <div className="flex gap-1 rounded-lg bg-zinc-800/60 p-1 w-fit">
          <button
            onClick={() => setTab("agents")}
            className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm transition ${
              tab === "agents" ? "bg-zinc-700 text-zinc-100" : "text-zinc-400 hover:text-zinc-200"
            }`}
          >
            <Users size={14} /> Agents ({agents.length})
          </button>
          <button
            onClick={() => setTab("crews")}
            className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm transition ${
              tab === "crews" ? "bg-zinc-700 text-zinc-100" : "text-zinc-400 hover:text-zinc-200"
            }`}
          >
            <GitBranch size={14} /> Crews ({crews.length})
          </button>
          <button
            onClick={() => setTab("skills")}
            className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm transition ${
              tab === "skills" ? "bg-zinc-700 text-zinc-100" : "text-zinc-400 hover:text-zinc-200"
            }`}
          >
            <Zap size={14} /> 技能池 ({totalSkills})
          </button>
        </div>
      </div>

      {/* 内容区 */}
      <div className="flex flex-1 min-h-0 mt-4">
        {/* 左侧: 卡片网格 */}
        <div className="flex-1 overflow-y-auto px-6 pb-6">
          {tab === "agents" ? (
            agents.length === 0 ? (
              <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 px-4 py-8 text-center text-sm text-zinc-600">
                暂无 Agent 配置
              </div>
            ) : (
              <div className={`grid gap-4 ${gridCols}`}>
                {agents.map((a) => (
                  <AgentCard
                    key={a.key}
                    agent={a}
                    selected={selectedAgentKey === a.key}
                    onSelect={handleSelectAgent}
                  />
                ))}
              </div>
            )
          ) : tab === "crews" ? (
            crews.length === 0 ? (
              <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 px-4 py-8 text-center text-sm text-zinc-600">
                暂无 Crew 配置
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
                {crews.map((c) => <CrewCard key={c.key} crew={c} />)}
              </div>
            )
          ) : (
            <SkillPoolPanel />
          )}
        </div>

        {/* 右侧: Agent 详情面板 */}
        {detailOpen && selectedAgent && (
          <div className="w-[400px] shrink-0">
            <AgentDetailPanel
              agent={selectedAgent}
              onClose={() => setSelectedAgentKey(null)}
            />
          </div>
        )}
      </div>
    </div>
  );
}
