import { useState, useRef, useEffect } from "react";
import { Send, Trash2 } from "lucide-react";
import { useAIStore } from "@/stores/useAIStore";
import { api } from "@/hooks/useApi";

/**
 * AI 侧栏 — 独立对话面板，支持流式输出
 * Phase 4 完善: 模型选择、参考文件、上下文压缩
 */
export function AISidebar() {
  const [input, setInput] = useState("");
  const model = useAIStore((s) => s.activeModel);
  const sessions = useAIStore((s) => s.sessions);
  const streamingToken = useAIStore((s) => s.streamingToken);
  const addMessage = useAIStore((s) => s.addMessage);
  const clearStream = useAIStore((s) => s.clearStream);
  const listRef = useRef<HTMLDivElement>(null);

  const session = sessions[model];
  const messages = session?.messages ?? [];
  const streaming = streamingToken.length > 0;

  useEffect(() => {
    if (listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [messages.length, streamingToken]);

  const send = async () => {
    const text = input.trim();
    if (!text || streaming) return;
    setInput("");
    addMessage(model, { role: "user", content: text });
    clearStream();
    await api.sendAIMessage(model, "main", text, []);
  };

  return (
    <div className="flex h-full flex-col">
      {/* 头部 */}
      <div className="flex h-12 items-center justify-between border-b border-zinc-800 px-4">
        <span className="text-sm font-medium text-zinc-200">AI 助手</span>
        <button
          onClick={clearStream}
          className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-300"
          aria-label="清空流式缓冲"
        >
          <Trash2 size={14} />
        </button>
      </div>

      {/* 消息列表 */}
      <div ref={listRef} className="flex-1 space-y-3 overflow-y-auto px-4 py-3">
        {messages.length === 0 && !streaming && (
          <div className="py-8 text-center text-xs text-zinc-600">
            向 AI 助手提问...
          </div>
        )}
        {messages.map((msg, i) => (
          <div
            key={i}
            className={`text-sm leading-relaxed ${
              msg.role === "user" ? "text-zinc-200" : "text-zinc-400"
            }`}
          >
            <span className="mr-1.5 text-xs font-medium text-zinc-500">
              {msg.role === "user" ? "你" : "AI"}
            </span>
            {msg.content}
          </div>
        ))}
        {streaming && (
          <div className="text-sm leading-relaxed text-zinc-400">
            <span className="mr-1.5 text-xs font-medium text-zinc-500">AI</span>
            {streamingToken}
            <span className="animate-pulse">▊</span>
          </div>
        )}
      </div>

      {/* 输入框 */}
      <div className="border-t border-zinc-800 p-3">
        <div className="flex items-center gap-2">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && send()}
            placeholder="输入消息..."
            className="flex-1 rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-2 text-sm text-zinc-100 placeholder-zinc-500 outline-none focus:border-blue-500"
            disabled={streaming}
          />
          <button
            onClick={send}
            disabled={streaming || !input.trim()}
            className="rounded-lg bg-blue-600 p-2 text-white hover:bg-blue-500 disabled:opacity-40"
            aria-label="发送"
          >
            <Send size={14} />
          </button>
        </div>
      </div>
    </div>
  );
}
