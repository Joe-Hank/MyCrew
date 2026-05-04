import { useState } from "react";
import {
  ArrowRight,
  Edit3,
  Check,
  X,
  RefreshCw,
  Play,
  Layers,
  Ban,
  MessageSquare,
  FileText,
  AlertTriangle,
} from "lucide-react";
import { StatusDot } from "@/components/common/StatusDot";
import type { DAGLayout, DAGNode } from "@/types/project";

const API = "http://localhost:18321/api";

interface Props {
  projectId: string;
  dag: DAGLayout;
  onApprove: () => void;
  onRegenerate: (feedback: string) => void;
  onCancel: () => void;
  onOpenChat: () => void;
}

/**
 * Planner 子窗口 DAG 编排视图
 * 展示任务依赖关系图, 支持编辑单个子任务
 * 提供: 批准执行 / 重新生成 / 取消 / 与 Planner 对话
 */
export function PlannerDAG({
  projectId,
  dag,
  onApprove,
  onRegenerate,
  onCancel,
  onOpenChat,
}: Props) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editText, setEditText] = useState("");
  const [feedbackMode, setFeedbackMode] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const handleEdit = (node: DAGNode) => {
    setEditingId(node.id);
    setEditText(node.title);
  };

  const handleSaveEdit = async () => {
    if (!editingId) return;
    try {
      await fetch(`${API}/project/${projectId}/task/${editingId}/edit`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: editText }),
      });
    } catch {
      /* ignore */
    }
    setEditingId(null);
  };

  const handleRegenerate = () => {
    if (feedback.trim()) {
      onRegenerate(feedback);
      setFeedback("");
      setFeedbackMode(false);
    }
  };

  return (
    <div className="flex h-full flex-col">
      {/* 头部 */}
      <div className="flex items-center justify-between border-b border-zinc-800 px-6 py-3">
        <div className="flex items-center gap-3">
          <Layers size={16} className="text-blue-400" />
          <h2 className="text-base font-semibold text-zinc-100">
            Planner 任务编排
          </h2>
          <span className="text-xs text-zinc-500">
            {dag.nodes.length} 个任务 · {dag.groups.length} 个并发组
          </span>
        </div>
        <div className="flex gap-2">
          {/* 与 Planner 对话 */}
          <button
            onClick={onOpenChat}
            className="flex items-center gap-1.5 rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-400 hover:border-blue-600 hover:text-blue-400"
          >
            <MessageSquare size={12} />
            与 Planner 对话
          </button>
          {/* 重新生成 */}
          <button
            onClick={() => setFeedbackMode(!feedbackMode)}
            className="flex items-center gap-1.5 rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-400 hover:text-zinc-200"
          >
            <RefreshCw size={12} />
            调整方案
          </button>
          {/* 取消 */}
          <button
            onClick={onCancel}
            className="flex items-center gap-1.5 rounded-lg border border-red-900/50 px-3 py-1.5 text-xs text-red-400 hover:border-red-700 hover:text-red-300"
          >
            <Ban size={12} />
            取消
          </button>
          {/* 批准执行 */}
          <button
            onClick={onApprove}
            className="flex items-center gap-1.5 rounded-lg bg-green-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-green-500"
          >
            <Play size={12} />
            批准执行
          </button>
        </div>
      </div>

      {/* 反馈输入 */}
      {feedbackMode && (
        <div className="border-b border-zinc-800 bg-zinc-900/60 px-6 py-3">
          <div className="flex gap-2">
            <input
              type="text"
              value={feedback}
              onChange={(e) => setFeedback(e.target.value)}
              placeholder="输入修改意见, Planner 将重新生成..."
              className="flex-1 rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-1.5 text-xs text-zinc-200 placeholder:text-zinc-600 focus:border-blue-600 focus:outline-none"
              onKeyDown={(e) => e.key === "Enter" && handleRegenerate()}
              autoFocus
            />
            <button
              onClick={handleRegenerate}
              disabled={!feedback.trim()}
              className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs text-white hover:bg-blue-500 disabled:opacity-40"
            >
              提交
            </button>
            <button
              onClick={() => setFeedbackMode(false)}
              className="rounded-lg border border-zinc-700 px-2 py-1.5 text-xs text-zinc-400 hover:text-zinc-200"
            >
              <X size={12} />
            </button>
          </div>
        </div>
      )}

      {/* DAG 视图 */}
      <div className="flex-1 overflow-auto p-6">
        <div className="space-y-6">
          {dag.groups.map((group, gi) => (
            <div key={gi}>
              {/* 并发组标签 */}
              <div className="mb-2 flex items-center gap-2">
                <div className="h-px flex-1 bg-zinc-800" />
                <span className="text-xs text-zinc-600">
                  {group.concurrent
                    ? `并发组 ${gi + 1} (${group.task_ids.length} 个并行)`
                    : `阶段 ${gi + 1}`}
                </span>
                <div className="h-px flex-1 bg-zinc-800" />
              </div>

              {/* 任务卡片 */}
              <div
                className={`grid gap-3 ${
                  group.task_ids.length > 1
                    ? "grid-cols-2 lg:grid-cols-3"
                    : "grid-cols-1 max-w-lg"
                }`}
              >
                {group.task_ids.map((tid) => {
                  const node = dag.nodes.find((n) => n.id === tid);
                  if (!node) return null;
                  const isEditing = editingId === tid;
                  const isExpanded = expandedId === tid;

                  return (
                    <div
                      key={tid}
                      className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4 space-y-2 hover:border-zinc-700 transition-colors"
                    >
                      {/* 任务头 */}
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <StatusDot status={node.status} />
                          <span className="text-xs font-mono text-zinc-500">
                            {node.id}
                          </span>
                        </div>
                        <div className="flex items-center gap-1">
                          {!isEditing && (
                            <button
                              onClick={() => handleEdit(node)}
                              className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-300"
                              title="编辑标题"
                            >
                              <Edit3 size={12} />
                            </button>
                          )}
                          <button
                            onClick={() =>
                              setExpandedId(isExpanded ? null : tid)
                            }
                            className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-300"
                            title="查看详情"
                          >
                            <FileText size={12} />
                          </button>
                        </div>
                      </div>

                      {/* 标题 (可编辑) */}
                      {isEditing ? (
                        <div className="flex gap-1.5">
                          <input
                            type="text"
                            value={editText}
                            onChange={(e) => setEditText(e.target.value)}
                            className="flex-1 rounded border border-zinc-700 bg-zinc-950 px-2 py-1 text-xs text-zinc-200 focus:border-blue-600 focus:outline-none"
                            autoFocus
                            onKeyDown={(e) => {
                              if (e.key === "Enter") handleSaveEdit();
                              if (e.key === "Escape") setEditingId(null);
                            }}
                          />
                          <button
                            onClick={handleSaveEdit}
                            className="rounded bg-green-600/20 p-1 text-green-400"
                          >
                            <Check size={12} />
                          </button>
                          <button
                            onClick={() => setEditingId(null)}
                            className="rounded bg-zinc-800 p-1 text-zinc-400"
                          >
                            <X size={12} />
                          </button>
                        </div>
                      ) : (
                        <div className="text-sm text-zinc-200">
                          {node.title}
                        </div>
                      )}

                      {/* Agent */}
                      <div className="text-xs text-zinc-500">
                        Agent:{" "}
                        <span className="text-zinc-400">{node.agent}</span>
                      </div>

                      {/* 依赖箭头 */}
                      {dag.edges
                        .filter((e) => e.to === tid)
                        .map((e) => (
                          <div
                            key={`${e.from}-${e.to}`}
                            className="flex items-center gap-1 text-xs text-zinc-600"
                          >
                            <ArrowRight size={10} />
                            依赖 {e.from}
                          </div>
                        ))}

                      {/* 交付物预览 */}
                      {node.deliverables && node.deliverables.length > 0 && (
                        <div className="flex flex-wrap gap-1">
                          {node.deliverables.slice(0, 3).map((d, di) => (
                            <span
                              key={di}
                              className="rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] text-zinc-500"
                            >
                              {d.path.split("/").pop()}
                            </span>
                          ))}
                          {node.deliverables.length > 3 && (
                            <span className="text-[10px] text-zinc-600">
                              +{node.deliverables.length - 3}
                            </span>
                          )}
                        </div>
                      )}

                      {/* 展开详情 */}
                      {isExpanded && (
                        <div className="mt-2 space-y-2 border-t border-zinc-800 pt-2">
                          {node.description && (
                            <div className="text-xs text-zinc-400 leading-relaxed">
                              {node.description}
                            </div>
                          )}
                          {node.deliverables &&
                            node.deliverables.length > 0 && (
                              <div>
                                <div className="mb-1 text-[10px] font-medium text-zinc-500">
                                  交付物
                                </div>
                                {node.deliverables.map((d, di) => (
                                  <div
                                    key={di}
                                    className="text-[10px] text-zinc-500"
                                  >
                                    {d.path}{" "}
                                    <span className="text-zinc-600">
                                      ({d.type})
                                    </span>
                                  </div>
                                ))}
                              </div>
                            )}
                          {node.constraints &&
                            node.constraints.length > 0 && (
                              <div>
                                <div className="mb-1 flex items-center gap-1 text-[10px] font-medium text-yellow-500/70">
                                  <AlertTriangle size={10} />
                                  约束
                                </div>
                                {node.constraints.map((c, ci) => (
                                  <div
                                    key={ci}
                                    className="text-[10px] text-zinc-500"
                                  >
                                    • {c}
                                  </div>
                                ))}
                              </div>
                            )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
