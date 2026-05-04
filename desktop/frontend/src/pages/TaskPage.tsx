import { useState, useMemo, useEffect } from "react";
import {
  Plus,
  Pause,
  MessageSquare,
  Brain,
  BrainCircuit,
  ChevronDown,
  Loader2,
} from "lucide-react";
import { useTaskStore } from "@/stores/useTaskStore";
import { useProjectStore } from "@/stores/useProjectStore";
import { StatusDot } from "@/components/common/StatusDot";
import { ProgressFraction } from "@/components/common/ProgressFraction";
import { InstructionPicker } from "@/components/task/InstructionPicker";
import { PlannerDAG } from "@/components/task/PlannerDAG";
import { PlannerChatPanel } from "@/components/task/PlannerChatPanel";
import { AgentChatPanel } from "@/components/task/AgentChatPanel";
import type { TaskDetail } from "@/types/task";

const API = "http://localhost:18321/api";

/**
 * 任务流程步骤:
 *   idle       → 无活跃任务, 显示"新建任务"
 *   picking    → 选择 YAML 指令文件
 *   planning   → Planner 正在解析指令
 *   review     → DAG 编排视图, 用户审核
 *   executing  → 执行监控视图
 */
type TaskStep = "idle" | "picking" | "planning" | "review" | "executing";

export function TaskPage() {
  const tasks = useTaskStore((s) => s.tasks);
  const liveOutput = useTaskStore((s) => s.liveOutput);
  const progress = useTaskStore((s) => s.progress);
  const dagLayout = useTaskStore((s) => s.dagLayout);
  const activeProjectId = useProjectStore((s) => s.activeProjectId);
  const projects = useProjectStore((s) => s.projects);
  const setActiveProject = useProjectStore((s) => s.setActiveProject);

  const [step, setStep] = useState<TaskStep>("idle");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [chatTaskId, setChatTaskId] = useState<string | null>(null);
  const [plannerChatOpen, setPlannerChatOpen] = useState(false);
  const [thinkingEnabled, setThinkingEnabled] = useState(false);

  const taskList = useMemo(() => Object.values(tasks) as TaskDetail[], [tasks]);
  const selected = selectedId ? tasks[selectedId] : null;
  const output = selectedId ? liveOutput[selectedId] ?? "" : "";

  // 根据活跃项目状态自动切换步骤
  const activeProject = projects.find((p) => p.id === activeProjectId);
  useEffect(() => {
    if (!activeProject) return;
    switch (activeProject.state) {
      case "PLANNING":
        setStep("planning");
        break;
      case "REVIEW":
        setStep("review");
        // 如果进入 REVIEW 但没有 dagLayout，尝试从后端获取
        if (!dagLayout && activeProjectId) {
          fetch(`${API}/project/${activeProjectId}/prd`)
            .then((r) => r.json())
            .then((d) => {
              if (d.ok && d.data?.dag_layout) {
                useTaskStore.getState().setDAGLayout(d.data.dag_layout);
              }
            })
            .catch(() => {});
        }
        break;
      case "EXECUTING":
      case "FINAL_QA":
      case "PAUSED_ENV":
      case "PAUSED_MANUAL":
        setStep("executing");
        break;
      case "COMPLETE":
      case "ERROR":
        setStep("executing"); // 保持在执行视图显示结果
        break;
    }
  }, [activeProject?.state]);

  // 如果有活跃项目且有任务, 自动进入执行视图
  useEffect(() => {
    if (activeProjectId && taskList.length > 0 && step === "idle") {
      setStep("executing");
    }
  }, [activeProjectId, taskList.length]);

  // ── 操作 ──────────────────────────────────────────

  const handleSelectYaml = async (filePath: string) => {
    setStep("planning");
    try {
      const r = await fetch(`${API}/project/start`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ instruction_yaml: filePath }),
      });
      const d = await r.json();
      if (d.ok) {
        setActiveProject(d.data.project_id);
      }
    } catch {
      setStep("idle");
    }
  };

  const handleApprove = async () => {
    if (!activeProjectId) return;
    try {
      await fetch(`${API}/project/${activeProjectId}/confirm`, { method: "POST" });
      setStep("executing");
      setPlannerChatOpen(false);
    } catch {
      /* ignore */
    }
  };

  const handleRegenerate = async (feedback: string) => {
    if (!activeProjectId) return;
    try {
      await fetch(`${API}/project/${activeProjectId}/planner-chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: feedback }),
      });
    } catch {
      /* ignore */
    }
  };

  const handleCancel = async () => {
    if (!activeProjectId) return;
    try {
      await fetch(`${API}/project/${activeProjectId}/cancel`, { method: "POST" });
      setStep("idle");
      setPlannerChatOpen(false);
      useTaskStore.getState().setDAGLayout(null as any);
    } catch {
      /* ignore */
    }
  };

  const handlePause = async () => {
    if (!activeProjectId) return;
    await fetch(`${API}/project/${activeProjectId}/pause`, { method: "POST" });
  };

  // ── 渲染 ──────────────────────────────────────────

  // 步骤: 选择 YAML
  if (step === "picking") {
    return (
      <InstructionPicker
        onSelect={handleSelectYaml}
        onCancel={() => setStep("idle")}
      />
    );
  }

  // 步骤: Planner 解析中
  if (step === "planning") {
    return (
      <div className="flex h-full items-center justify-center">
        <div className="text-center space-y-3">
          <Loader2 size={32} className="mx-auto animate-spin text-blue-400" />
          <div className="text-sm text-zinc-300">Planner 正在解析指令...</div>
          <div className="text-xs text-zinc-600">生成 PRD 并拆解子任务</div>
        </div>
      </div>
    );
  }

  // 步骤: DAG 审核
  if (step === "review") {
    // dagLayout 还没到达时显示加载状态
    if (!dagLayout) {
      return (
        <div className="flex h-full items-center justify-center">
          <div className="text-center space-y-3">
            <Loader2 size={32} className="mx-auto animate-spin text-blue-400" />
            <div className="text-sm text-zinc-300">正在加载任务编排...</div>
            <div className="text-xs text-zinc-600">等待 Planner 结果</div>
          </div>
        </div>
      );
    }

    return (
      <div className="flex h-full">
        <div className={`flex-1 ${plannerChatOpen ? "" : ""}`}>
          <PlannerDAG
            projectId={activeProjectId ?? ""}
            dag={dagLayout}
            onApprove={handleApprove}
            onRegenerate={handleRegenerate}
            onCancel={handleCancel}
            onOpenChat={() => setPlannerChatOpen(!plannerChatOpen)}
          />
        </div>
        {/* Planner 对话面板 */}
        {plannerChatOpen && activeProjectId && (
          <div className="w-[360px] shrink-0">
            <PlannerChatPanel
              projectId={activeProjectId}
              onClose={() => setPlannerChatOpen(false)}
            />
          </div>
        )}
      </div>
    );
  }

  // 步骤: 空闲 (无任务)
  if (step === "idle" || (step !== "executing" && taskList.length === 0)) {
    return (
      <div className="flex h-full items-center justify-center">
        <div className="text-center space-y-4">
          <div className="text-sm text-zinc-500">暂无活跃任务</div>
          <button
            onClick={() => setStep("picking")}
            className="flex items-center gap-2 rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-blue-500"
          >
            <Plus size={16} />
            新建任务
          </button>
          <div className="text-xs text-zinc-600">选择 YAML 指令文件开始</div>
        </div>
      </div>
    );
  }

  // 步骤: 执行监控
  return (
    <div className="flex h-full">
      {/* 左栏: 任务 DAG 列表 */}
      <div className="w-72 shrink-0 overflow-y-auto border-r border-zinc-800 bg-zinc-900/30">
        {/* 进度头 */}
        <div className="sticky top-0 z-10 border-b border-zinc-800 bg-zinc-900/80 px-4 py-3 backdrop-blur">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-zinc-300">任务列表</span>
            <ProgressFraction completed={progress.completed} total={progress.total} />
          </div>
          {activeProject && (
            <div className="mt-1 flex items-center gap-2 text-xs text-zinc-500">
              <StatusDot status={activeProject.state} />
              {activeProject.name}
            </div>
          )}
        </div>

        {/* 新建任务按钮 */}
        <div className="p-2">
          <button
            onClick={() => setStep("picking")}
            className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-dashed border-zinc-700 py-2 text-xs text-zinc-500 hover:border-zinc-600 hover:text-zinc-300"
          >
            <Plus size={12} />
            新建任务
          </button>
        </div>

        {/* 任务列表 */}
        {taskList.length === 0 ? (
          <div className="px-4 py-8 text-center text-xs text-zinc-600">
            等待 Planner 生成子任务...
          </div>
        ) : (
          <ul className="space-y-0.5 p-2">
            {taskList.map((t) => (
              <li key={t.id}>
                <button
                  onClick={() => setSelectedId(t.id)}
                  className={`flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm transition-colors ${
                    selectedId === t.id
                      ? "bg-blue-600/15 text-blue-300"
                      : "text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200"
                  }`}
                >
                  <StatusDot status={t.status} />
                  <div className="min-w-0 flex-1">
                    <div className="truncate">{t.description || t.id}</div>
                    <div className="mt-0.5 text-xs text-zinc-600">
                      {t.agent} · {t.crew}
                    </div>
                  </div>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* 中间: 任务详情 */}
      <div className="flex min-w-0 flex-1 flex-col">
        {selected ? (
          <>
            {/* 任务头 */}
            <div className="border-b border-zinc-800 px-6 py-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <StatusDot status={selected.status} size="md" />
                  <div>
                    <h2 className="text-base font-semibold text-zinc-100">
                      {selected.description || selected.id}
                    </h2>
                    <div className="mt-1 flex gap-3 text-xs text-zinc-500">
                      <span>Agent: {selected.agent}</span>
                      <span>Crew: {selected.crew}</span>
                      <span>Model: {selected.model}</span>
                      {selected.duration_s > 0 && <span>{selected.duration_s}s</span>}
                    </div>
                  </div>
                </div>

                {/* 操作按钮 */}
                <div className="flex items-center gap-2">
                  {/* Thinking 开关 */}
                  <button
                    onClick={() => setThinkingEnabled(!thinkingEnabled)}
                    className={`flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs transition ${
                      thinkingEnabled
                        ? "bg-purple-600/20 text-purple-400"
                        : "border border-zinc-700 text-zinc-500 hover:text-zinc-300"
                    }`}
                    title={thinkingEnabled ? "Thinking: 开启" : "Thinking: 关闭"}
                  >
                    {thinkingEnabled ? <Brain size={12} /> : <BrainCircuit size={12} />}
                    <span>Thinking</span>
                    <ChevronDown size={10} />
                  </button>

                  {/* 与 Agent 对话 */}
                  <button
                    onClick={() => setChatTaskId(selected.id)}
                    className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs transition ${
                      selected.status === "stalled"
                        ? "bg-yellow-600/20 text-yellow-400 animate-pulse"
                        : "border border-zinc-700 text-zinc-400 hover:text-zinc-200"
                    }`}
                  >
                    <MessageSquare size={12} />
                    与 Agent 对话
                  </button>

                  {/* 暂停 */}
                  <button
                    onClick={handlePause}
                    className="flex items-center gap-1 rounded-lg border border-zinc-700 px-2.5 py-1.5 text-xs text-zinc-400 hover:text-orange-400"
                  >
                    <Pause size={12} />
                  </button>
                </div>
              </div>
            </div>

            {/* MCP + 交付物 */}
            <div className="flex gap-6 border-b border-zinc-800 px-6 py-3">
              <div>
                <div className="mb-1 text-xs font-medium text-zinc-500">MCP</div>
                <div className="flex flex-wrap gap-1.5">
                  {selected.mcps.map((m) => (
                    <span
                      key={m.name}
                      className={`rounded px-2 py-0.5 text-xs ${
                        m.status === "connected"
                          ? "bg-green-900/30 text-green-400"
                          : "bg-red-900/30 text-red-400"
                      }`}
                    >
                      {m.name}
                    </span>
                  ))}
                  {selected.mcps.length === 0 && (
                    <span className="text-xs text-zinc-600">无</span>
                  )}
                </div>
              </div>
              <div>
                <div className="mb-1 text-xs font-medium text-zinc-500">交付物</div>
                <div className="flex flex-wrap gap-1.5">
                  {selected.deliverables.map((d) => (
                    <span
                      key={d.path}
                      className={`rounded px-2 py-0.5 text-xs ${
                        d.status === "done"
                          ? "bg-green-900/30 text-green-400"
                          : d.status === "generating"
                            ? "bg-blue-900/30 text-blue-400"
                            : d.status === "failed"
                              ? "bg-red-900/30 text-red-400"
                              : "bg-zinc-800 text-zinc-500"
                      }`}
                    >
                      {d.path.split("/").pop()}
                    </span>
                  ))}
                  {selected.deliverables.length === 0 && (
                    <span className="text-xs text-zinc-600">无</span>
                  )}
                </div>
              </div>
            </div>

            {/* 实时输出 */}
            <div className="flex-1 overflow-y-auto bg-zinc-950 p-4">
              <pre className="whitespace-pre-wrap font-mono text-xs leading-5 text-zinc-400">
                {output || "等待输出..."}
              </pre>
            </div>
          </>
        ) : (
          <div className="flex flex-1 items-center justify-center text-sm text-zinc-600">
            选择左侧任务查看详情
          </div>
        )}
      </div>

      {/* 右侧: Agent 对话面板 (条件渲染) */}
      {chatTaskId && selected && (
        <div className="w-[360px] shrink-0">
          <AgentChatPanel
            taskId={chatTaskId}
            agentName={selected.agent}
            projectId={activeProjectId ?? ""}
            onClose={() => setChatTaskId(null)}
          />
        </div>
      )}
    </div>
  );
}
