import { useEffect, useState } from "react";
import { Users, GitBranch, Bot, Shield, Wrench, ChevronDown, ChevronUp } from "lucide-react";
import { useAgentStore } from "@/stores/useAgentStore";
import type { AgentConfig, CrewConfig } from "@/types/agent";
import { StatusDot } from "@/components/common/StatusDot";

const API = "http://localhost:18321/api";

type Tab = "agents" | "crews";

const EMPTY_SKILLS: readonly never[] = [];

/** Agent 卡片 */
function AgentCard({ agent }: { agent: AgentConfig }) {
  const [expanded, setExpanded] = useState(false);
  const skills = useAgentStore((s) => s.skillPool[agent.key] ?? EMPTY_SKILLS);

  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4 space-y-3">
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

      {/* 模型 & 工具 */}
      <div className="flex flex-wrap gap-1.5">
        <span className="rounded bg-zinc-800 px-2 py-0.5 text-xs text-zinc-300">
          {agent.model}
        </span>
        {agent.mcps.slice(0, 3).map((m) => (
          <span key={m} className="rounded bg-zinc-800 px-2 py-0.5 text-xs text-zinc-500">
            <Wrench size={10} className="mr-0.5 inline" />
            {m}
          </span>
        ))}
        {agent.mcps.length > 3 && (
          <span className="text-xs text-zinc-600">+{agent.mcps.length - 3}</span>
        )}
      </div>

      {/* 不可用原因 */}
      {!agent.available && agent.unavailable_reason && (
        <div className="rounded bg-red-900/20 px-2 py-1 text-xs text-red-400">
          {agent.unavailable_reason}
        </div>
      )}

      {/* 技能积累 */}
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-1 text-xs text-zinc-500 hover:text-zinc-300"
      >
        {expanded ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
        技能积累 ({skills.length})
      </button>

      {expanded && skills.length > 0 && (
        <div className="max-h-32 space-y-1 overflow-y-auto">
          {skills.map((sk) => (
            <div key={sk.id} className="rounded bg-zinc-800/60 px-2 py-1 text-xs text-zinc-400">
              <span className="text-zinc-300">{sk.summary}</span>
              <div className="mt-0.5 flex gap-1">
                {sk.tags.map((t) => (
                  <span key={t} className="rounded bg-zinc-700 px-1 text-zinc-500">{t}</span>
                ))}
              </div>
            </div>
          ))}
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

export function EmployeePage() {
  const [tab, setTab] = useState<Tab>("agents");
  const agents = useAgentStore((s) => s.agents);
  const crews = useAgentStore((s) => s.crews);
  const setAgents = useAgentStore((s) => s.setAgents);
  const setCrews = useAgentStore((s) => s.setCrews);

  useEffect(() => {
    fetch(`${API}/agents`).then((r) => r.json()).then((d) => {
      if (d.ok) setAgents(d.data);
    }).catch(() => {});
    fetch(`${API}/crews`).then((r) => r.json()).then((d) => {
      if (d.ok) setCrews(d.data);
    }).catch(() => {});
  }, [setAgents, setCrews]);

  return (
    <div className="p-6 space-y-6">
      {/* 标题 + 标签 */}
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold text-zinc-100">员工管理</h1>
      </div>

      {/* 标签切换 */}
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
      </div>

      {/* 内容 */}
      {tab === "agents" ? (
        agents.length === 0 ? (
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 px-4 py-8 text-center text-sm text-zinc-600">
            暂无 Agent 配置
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {agents.map((a) => <AgentCard key={a.key} agent={a} />)}
          </div>
        )
      ) : crews.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 px-4 py-8 text-center text-sm text-zinc-600">
          暂无 Crew 配置
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {crews.map((c) => <CrewCard key={c.key} crew={c} />)}
        </div>
      )}
    </div>
  );
}
