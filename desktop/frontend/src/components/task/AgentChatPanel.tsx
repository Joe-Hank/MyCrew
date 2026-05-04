import { useState, useRef, useEffect } from "react";
import { Send, X, Brain, BrainCircuit } from "lucide-react";

const API = "http://localhost:18321/api";

interface Message {
  role: "user" | "agent";
  content: string;
  timestamp: string;
}

interface Props {
  taskId: string;
  agentName: string;
  projectId: string;
  onClose: () => void;
}

/**
 * 与当前执行 Agent 的对话窗口
 * 任务卡顿时打开, 带入任务上下文
 */
export function AgentChatPanel({ taskId, agentName, projectId: _projectId, onClose }: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [thinkingEnabled, setThinkingEnabled] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages]);

  const handleSend = async () => {
    if (!input.trim() || sending) return;
    const userMsg: Message = {
      role: "user",
      content: input.trim(),
      timestamp: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setSending(true);

    try {
      const r = await fetch(`${API}/task/${taskId}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: userMsg.content }),
      });
      const d = await r.json();
      if (d.ok) {
        setMessages((prev) => [
          ...prev,
          {
            role: "agent",
            content: d.data?.message ?? "已收到指导, 正在处理...",
            timestamp: new Date().toISOString(),
          },
        ]);
      }
    } catch {
      setMessages((prev) => [
        ...prev,
        { role: "agent", content: "发送失败, 请重试", timestamp: new Date().toISOString() },
      ]);
    }
    setSending(false);
  };

  return (
    <div className="flex h-full flex-col border-l border-zinc-800 bg-zinc-900/80">
      {/* 头部 */}
      <div className="flex items-center justify-between border-b border-zinc-800 px-4 py-2.5">
        <div>
          <div className="text-sm font-medium text-zinc-200">
            与 {agentName} 对话
          </div>
          <div className="text-xs text-zinc-500">任务 {taskId}</div>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setThinkingEnabled(!thinkingEnabled)}
            className={`rounded p-1.5 text-xs transition ${
              thinkingEnabled
                ? "bg-purple-600/20 text-purple-400"
                : "text-zinc-500 hover:text-zinc-300"
            }`}
            title={thinkingEnabled ? "关闭 Thinking" : "开启 Thinking"}
          >
            {thinkingEnabled ? <Brain size={14} /> : <BrainCircuit size={14} />}
          </button>
          <button
            onClick={onClose}
            className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-300"
          >
            <X size={14} />
          </button>
        </div>
      </div>

      {/* 上下文提示 */}
      <div className="border-b border-zinc-800 bg-zinc-950/50 px-4 py-2 text-xs text-zinc-600">
        上下文已注入: 当前任务描述 + 已执行步骤 + 最近 Agent 输出
      </div>

      {/* 消息列表 */}
      <div ref={scrollRef} className="flex-1 overflow-y-auto p-4 space-y-3">
        {messages.length === 0 && (
          <div className="py-8 text-center text-xs text-zinc-600">
            输入对 Agent 的指导, 帮助解决任务卡顿
          </div>
        )}
        {messages.map((msg, i) => (
          <div
            key={i}
            className={`rounded-lg px-3 py-2 text-xs leading-relaxed ${
              msg.role === "user"
                ? "ml-8 bg-blue-600/15 text-blue-200"
                : "mr-8 bg-zinc-800 text-zinc-300"
            }`}
          >
            <div className="mb-1 text-xs font-medium text-zinc-500">
              {msg.role === "user" ? "你" : agentName}
            </div>
            <div className="whitespace-pre-wrap">{msg.content}</div>
          </div>
        ))}
      </div>

      {/* 输入框 */}
      <div className="border-t border-zinc-800 p-3">
        <div className="flex gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="输入对 Agent 的指导..."
            className="flex-1 rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-xs text-zinc-200 placeholder:text-zinc-600 focus:border-blue-600 focus:outline-none"
            onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && handleSend()}
            disabled={sending}
          />
          <button
            onClick={handleSend}
            disabled={!input.trim() || sending}
            className="rounded-lg bg-blue-600 px-3 py-2 text-xs text-white hover:bg-blue-500 disabled:opacity-40"
          >
            <Send size={14} />
          </button>
        </div>
      </div>
    </div>
  );
}
