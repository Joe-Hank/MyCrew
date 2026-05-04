import { useState, useRef, useEffect } from "react";
import { Send, X, Bot, Loader2 } from "lucide-react";

const API = "http://localhost:18321/api";

interface Message {
  role: "user" | "planner";
  content: string;
  timestamp: string;
}

interface Props {
  projectId: string;
  onClose: () => void;
}

/**
 * 与 Planner 直接对话的聊天窗口
 * 在 REVIEW 状态下，用户可以通过此窗口向 Planner 发送反馈
 * Planner 会根据反馈重新生成 PRD
 */
export function PlannerChatPanel({ projectId, onClose }: Props) {
  const [messages, setMessages] = useState<Message[]>([
    {
      role: "planner",
      content:
        "我是 Plan Maker，已完成任务拆解。你可以在这里告诉我需要调整的地方，我会重新生成方案。",
      timestamp: new Date().toISOString(),
    },
  ]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    scrollRef.current?.scrollTo({
      top: scrollRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [messages]);

  const handleSend = async () => {
    if (!input.trim() || sending) return;
    const userMsg: Message = {
      role: "user",
      content: input.trim(),
      timestamp: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, userMsg]);
    const text = input.trim();
    setInput("");
    setSending(true);

    try {
      const r = await fetch(`${API}/project/${projectId}/planner-chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text }),
      });
      const d = await r.json();
      if (d.ok) {
        setMessages((prev) => [
          ...prev,
          {
            role: "planner",
            content:
              d.data?.message ?? "反馈已收到，正在重新生成方案...",
            timestamp: new Date().toISOString(),
          },
        ]);
      } else {
        setMessages((prev) => [
          ...prev,
          {
            role: "planner",
            content: `发送失败: ${d.message ?? "未知错误"}`,
            timestamp: new Date().toISOString(),
          },
        ]);
      }
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          role: "planner",
          content: "网络错误，请重试",
          timestamp: new Date().toISOString(),
        },
      ]);
    }
    setSending(false);
  };

  return (
    <div className="flex h-full flex-col border-l border-zinc-800 bg-zinc-900/80">
      {/* 头部 */}
      <div className="flex items-center justify-between border-b border-zinc-800 px-4 py-2.5">
        <div className="flex items-center gap-2">
          <Bot size={16} className="text-blue-400" />
          <div>
            <div className="text-sm font-medium text-zinc-200">
              与 Planner 对话
            </div>
            <div className="text-xs text-zinc-500">发送反馈以调整任务方案</div>
          </div>
        </div>
        <button
          onClick={onClose}
          className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-300"
        >
          <X size={14} />
        </button>
      </div>

      {/* 消息列表 */}
      <div ref={scrollRef} className="flex-1 overflow-y-auto p-4 space-y-3">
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
              {msg.role === "user" ? "你" : "Plan Maker"}
            </div>
            <div className="whitespace-pre-wrap">{msg.content}</div>
          </div>
        ))}
        {sending && (
          <div className="mr-8 flex items-center gap-2 rounded-lg bg-zinc-800 px-3 py-2 text-xs text-zinc-500">
            <Loader2 size={12} className="animate-spin" />
            Planner 正在处理...
          </div>
        )}
      </div>

      {/* 输入框 */}
      <div className="border-t border-zinc-800 p-3">
        <div className="flex gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="输入对方案的调整意见..."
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
