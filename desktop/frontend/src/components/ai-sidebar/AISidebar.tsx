import { useState, useRef, useEffect, useCallback } from "react";
import {
  Send,
  Trash2,
  Paperclip,
  X,
  Brain,
  BrainCircuit,
  TrendingDown,
  ChevronDown,
} from "lucide-react";
import { useAIStore } from "@/stores/useAIStore";
import { useUIStore } from "@/stores/useUIStore";
import { AI_PROVIDERS_FALLBACK } from "@/types/chat";
import { useLLMStore } from "@/stores/useLLMStore";
import { api } from "@/hooks/useApi";

/**
 * AI 侧栏 — 完整对话面板
 *
 * 布局:
 *   ┌─────────────────────────┐
 *   │ [Provider] [Think] [X]  │  ← 顶部: provider + 操作
 *   ├─────────────────────────┤
 *   │                         │
 *   │     消息列表 (flex-1)    │
 *   │                         │
 *   ├─────────────────────────┤
 *   │ [📎] [textarea...] [▶]  │  ← 输入区: 自适应高度
 *   │ [provider] [sub-model]  │  ← 底部: 模型选择
 *   └─────────────────────────┘
 */
export function AISidebar() {
  const [input, setInput] = useState("");
  const [showModelPicker, setShowModelPicker] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const model = useAIStore((s) => s.activeModel);
  const setActiveModel = useAIStore((s) => s.setActiveModel);
  const selectedSubModel = useAIStore((s) => s.selectedSubModel);
  const setSelectedSubModel = useAIStore((s) => s.setSelectedSubModel);
  const sessions = useAIStore((s) => s.sessions);
  const streamingToken = useAIStore((s) => s.streamingToken);
  const addMessage = useAIStore((s) => s.addMessage);
  const clearStream = useAIStore((s) => s.clearStream);
  const thinkingEnabled = useAIStore((s) => s.thinkingEnabled);
  const setThinkingEnabled = useAIStore((s) => s.setThinkingEnabled);
  const compression = useAIStore((s) => s.compressionStatus);
  const addReferenceFile = useAIStore((s) => s.addReferenceFile);
  const removeReferenceFile = useAIStore((s) => s.removeReferenceFile);
  const toggleAIPanel = useUIStore((s) => s.toggleAIPanel);

  const session = sessions[model];
  const messages = session?.messages ?? [];
  const referenceFiles = session?.referenceFiles ?? [];
  const streaming = streamingToken.length > 0;
  const listRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const llmProviders = useLLMStore((s) => s.providers);
  const providerList = llmProviders.length > 0 ? llmProviders : AI_PROVIDERS_FALLBACK;
  const provider = providerList.find((p) => p.id === model) ?? providerList[0];
  const currentSubModel = selectedSubModel[model] ?? provider.default_model;
  const hasSubModels = provider.models.length > 1;

  // 自动滚动
  useEffect(() => {
    if (listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [messages.length, streamingToken]);

  // textarea 自适应高度 (最大 8 行)
  const autoResize = useCallback(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    const lineHeight = 20; // ~text-sm line height
    const maxHeight = lineHeight * 8 + 16; // 8 lines + padding
    el.style.height = `${Math.min(el.scrollHeight, maxHeight)}px`;
  }, []);

  useEffect(() => {
    autoResize();
  }, [input, autoResize]);

  // 发送消息
  const send = useCallback(async () => {
    const text = input.trim();
    if (!text || streaming) return;
    setInput("");
    addMessage(model, { role: "user", content: text });
    clearStream();
    try {
      const res = await api.sendAIMessage(
        model,
        "main",
        text,
        referenceFiles.map((f) => f.path),
        thinkingEnabled,
        currentSubModel
      );
      if (res && !res.ok) {
        addMessage(model, {
          role: "assistant",
          content: `[错误] ${res.error ?? "请求失败，请检查后端日志"}`,
        });
      } else if (res?.ok && res.data) {
        // HTTP fallback: 如果 WS 没有投递消息，用 HTTP 响应
        await new Promise((r) => setTimeout(r, 300));
        const store = useAIStore.getState();
        const currentMessages = store.sessions[model]?.messages ?? [];
        const lastMsg = currentMessages[currentMessages.length - 1];
        const httpResponse = (res.data as any).response;
        if (
          httpResponse &&
          store.streamingToken === "" &&
          (!lastMsg || lastMsg.role !== "assistant" || lastMsg.content !== httpResponse)
        ) {
          addMessage(model, { role: "assistant", content: httpResponse });
        }
      }
    } catch (e: any) {
      addMessage(model, {
        role: "assistant",
        content: `[错误] 网络请求失败: ${e.message ?? e}`,
      });
    }
  }, [input, streaming, model, addMessage, clearStream, referenceFiles, thinkingEnabled, currentSubModel]);

  // 键盘事件
  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  };

  // 添加参考文件
  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files) return;
    for (const f of Array.from(files)) {
      addReferenceFile(model, { path: f.name, name: f.name, size_bytes: f.size });
    }
    e.target.value = "";
  };

  // 压缩进度
  const compressionPct = compression.threshold > 0
    ? Math.round((compression.tokenUsed / compression.threshold) * 100)
    : 0;
  const compressionColor = compressionPct > 85 ? "bg-red-500" : compressionPct > 60 ? "bg-yellow-500" : "bg-blue-500";

  return (
    <div className="flex h-full flex-col">
      {/* ── 顶部: 操作按钮 ── */}
      <div className="flex items-center justify-between border-b border-zinc-800 px-4 py-2">
        <span className="text-xs font-medium text-zinc-400">AI 助手</span>
        <div className="flex items-center gap-1">
          <button
            onClick={() => setThinkingEnabled(!thinkingEnabled)}
            className={`rounded p-1.5 transition ${
              thinkingEnabled
                ? "bg-purple-600/20 text-purple-400"
                : "text-zinc-500 hover:text-zinc-300"
            }`}
            title={thinkingEnabled ? "Thinking: 开启" : "Thinking: 关闭"}
          >
            {thinkingEnabled ? <Brain size={14} /> : <BrainCircuit size={14} />}
          </button>
          <button
            onClick={clearStream}
            className="rounded p-1.5 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-300"
            title="清空缓冲"
          >
            <Trash2 size={14} />
          </button>
          <button
            onClick={toggleAIPanel}
            className="rounded p-1.5 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-300"
            title="关闭面板"
          >
            <X size={14} />
          </button>
        </div>
      </div>

      {/* ── 压缩进度条 ── */}
      {compression.tokenUsed > 0 && (
        <div className="flex items-center gap-2 border-b border-zinc-800 px-4 py-1.5">
          <TrendingDown size={11} className="text-zinc-500" />
          <div className="flex-1">
            <div className="h-1 rounded-full bg-zinc-800">
              <div
                className={`h-full rounded-full transition-all ${compressionColor}`}
                style={{ width: `${Math.min(compressionPct, 100)}%` }}
              />
            </div>
          </div>
          <span className="text-xs text-zinc-600 font-mono">
            {(compression.tokenUsed / 1000).toFixed(0)}k
          </span>
        </div>
      )}

      {/* ── 参考文件 ── */}
      {referenceFiles.length > 0 && (
        <div className="flex flex-wrap gap-1 border-b border-zinc-800 px-4 py-2">
          {referenceFiles.map((f) => (
            <span
              key={f.path}
              className="flex items-center gap-1 rounded bg-zinc-800 px-2 py-0.5 text-xs text-zinc-400"
            >
              <Paperclip size={10} />
              {f.name}
              <button
                onClick={() => removeReferenceFile(model, f.path)}
                className="ml-0.5 text-zinc-600 hover:text-zinc-300"
              >
                <X size={10} />
              </button>
            </span>
          ))}
        </div>
      )}

      {/* ── 消息列表 ── */}
      <div ref={listRef} className="flex-1 space-y-3 overflow-y-auto px-4 py-3">
        {messages.length === 0 && !streaming && (
          <div className="py-8 text-center text-xs text-zinc-600">
            向 {provider.name} 提问...
          </div>
        )}
        {messages.map((msg, i) => (
          <div
            key={i}
            className={`rounded-lg px-3 py-2 text-sm leading-relaxed ${
              msg.role === "user"
                ? "ml-6 bg-blue-600/10 text-zinc-200"
                : "mr-6 bg-zinc-800/60 text-zinc-400"
            }`}
          >
            <div className="mb-0.5 text-xs font-medium text-zinc-500">
              {msg.role === "user" ? "你" : provider.name}
            </div>
            <div className="whitespace-pre-wrap">{msg.content}</div>
          </div>
        ))}
        {streaming && (
          <div className="mr-6 rounded-lg bg-zinc-800/60 px-3 py-2 text-sm leading-relaxed text-zinc-400">
            <div className="mb-0.5 text-xs font-medium text-zinc-500">{provider.name}</div>
            <div className="whitespace-pre-wrap">
              {streamingToken}
              <span className="animate-pulse">▊</span>
            </div>
          </div>
        )}
      </div>

      {/* ── 底部: 输入区 + 模型选择 ── */}
      <div className="shrink-0 border-t border-zinc-800 bg-zinc-950">
        {/* 输入行 */}
        <div className="flex items-end gap-2 px-3 pt-3 pb-2">
          <button
            onClick={() => fileInputRef.current?.click()}
            className="mb-1 rounded p-1.5 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-300"
            title="添加参考文件"
          >
            <Paperclip size={14} />
          </button>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            className="hidden"
            onChange={handleFileSelect}
          />

          <textarea
            ref={textareaRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="输入消息... (Shift+Enter 换行)"
            rows={1}
            className="min-h-[36px] max-h-[176px] w-full resize-none rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-2 text-sm leading-5 text-zinc-100 placeholder-zinc-500 outline-none focus:border-blue-500"
            disabled={streaming}
          />
          <button
            onClick={send}
            disabled={streaming || !input.trim()}
            className="mb-1 rounded-lg bg-blue-600 p-2 text-white hover:bg-blue-500 disabled:opacity-40"
            aria-label="发送"
          >
            <Send size={14} />
          </button>
        </div>

        {/* 模型选择行 */}
        <div className="flex items-center gap-2 px-3 pb-2">
          {/* Provider 选择 */}
          <div className="relative">
            <button
              onClick={() => setShowModelPicker(!showModelPicker)}
              className="flex items-center gap-1 rounded px-2 py-1 text-xs text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200"
            >
              <span className="flex h-5 w-5 items-center justify-center rounded bg-blue-600/20 text-[10px] font-bold text-blue-400">
                {provider.icon}
              </span>
              {provider.name}
              <ChevronDown size={10} className="text-zinc-600" />
            </button>

            {showModelPicker && (
              <div className="absolute bottom-full left-0 z-20 mb-1 w-44 rounded-lg border border-zinc-700 bg-zinc-900 py-1 shadow-xl">
                {providerList.map((p) => (
                  <button
                    key={p.id}
                    onClick={() => {
                      setActiveModel(p.id);
                      setShowModelPicker(false);
                    }}
                    className={`flex w-full items-center gap-2 px-3 py-1.5 text-xs transition ${
                      model === p.id
                        ? "bg-blue-600/15 text-blue-300"
                        : "text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200"
                    }`}
                  >
                    <span className="flex h-4 w-4 items-center justify-center rounded bg-zinc-800 text-[9px] font-bold">
                      {p.icon}
                    </span>
                    {p.name}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* 子模型选择 */}
          {hasSubModels && (
            <select
              value={currentSubModel}
              onChange={(e) => setSelectedSubModel(model, e.target.value)}
              className="rounded bg-zinc-800 border border-zinc-700 px-1.5 py-0.5 text-xs text-zinc-400 outline-none focus:border-blue-500"
              title="切换子模型"
            >
              {provider.models.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          )}

          {/* 单模型时显示模型名 */}
          {!hasSubModels && (
            <span className="text-xs text-zinc-600">{provider.default_model}</span>
          )}
        </div>
      </div>
    </div>
  );
}
