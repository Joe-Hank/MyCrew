import { useNavigate } from "react-router-dom";
import { Activity, Pause, CheckCircle, Cpu, Wifi, WifiOff } from "lucide-react";
import { useShallow } from "zustand/react/shallow";
import { useProjectStore } from "@/stores/useProjectStore";
import { useMCPStore } from "@/stores/useMCPStore";
import { useHardwareStore } from "@/stores/useHardwareStore";
import { StatusDot } from "@/components/common/StatusDot";
import { ProgressFraction } from "@/components/common/ProgressFraction";

/** 统计卡片 */
function StatCard({ icon: Icon, label, value, color }: {
  icon: typeof Activity; label: string; value: number; color: string;
}) {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-zinc-800 bg-zinc-900/60 px-4 py-3">
      <div className={`rounded-lg p-2 ${color}`}><Icon size={18} /></div>
      <div>
        <div className="text-2xl font-semibold text-zinc-100">{value}</div>
        <div className="text-xs text-zinc-500">{label}</div>
      </div>
    </div>
  );
}

/** 硬件指标条 */
function HwBar({ label, pct }: { label: string; pct: number }) {
  const barColor = pct > 85 ? "bg-red-500" : pct > 60 ? "bg-yellow-500" : "bg-blue-500";
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-xs">
        <span className="text-zinc-400">{label}</span>
        <span className="font-mono text-zinc-300">{pct}%</span>
      </div>
      <div className="h-1.5 rounded-full bg-zinc-700">
        <div className={`h-full rounded-full transition-all ${barColor}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function HomePage() {
  const navigate = useNavigate();
  const projects = useProjectStore((s) => s.projects);
  const mcpConnections = useMCPStore((s) => s.connections);
  const hw = useHardwareStore(useShallow((s) => ({
    cpu_pct: Math.round(s.cpu),
    ram_pct: s.ram.total > 0 ? Math.round((s.ram.used / s.ram.total) * 100) : 0,
    gpu_pct: s.gpu ? Math.round(s.gpu.usage) : 0,
    vram_pct: s.vram && s.vram.total > 0 ? Math.round((s.vram.used / s.vram.total) * 100) : 0,
  })));

  const executing = projects.filter((p) => p.state === "EXECUTING").length;
  const paused = projects.filter((p) => p.state === "PAUSED_MANUAL" || p.state === "PAUSED_ENV").length;
  const completed = projects.filter((p) => p.state === "COMPLETE").length;
  const connList = Object.values(mcpConnections);
  const mcpOnline = connList.filter((c) => c.status === "connected").length;
  const mcpStarted = connList.filter((c) => c.status === "started").length;

  return (
    <div className="p-6 space-y-6">
      {/* 标题 */}
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold text-zinc-100">首页</h1>
        <button
          onClick={() => navigate("/tasks")}
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500"
        >
          + 新建任务
        </button>
      </div>

      {/* 任务概览 */}
      <section>
        <h2 className="mb-3 text-sm font-medium text-zinc-400">任务概览</h2>
        <div className="grid grid-cols-3 gap-4">
          <StatCard icon={Activity} label="执行中" value={executing} color="bg-blue-600/20 text-blue-400" />
          <StatCard icon={Pause} label="已暂停" value={paused} color="bg-orange-600/20 text-orange-400" />
          <StatCard icon={CheckCircle} label="已完成" value={completed} color="bg-green-600/20 text-green-400" />
        </div>
      </section>

      {/* 活跃项目 */}
      <section>
        <h2 className="mb-3 text-sm font-medium text-zinc-400">活跃项目</h2>
        {projects.filter((p) => p.state !== "COMPLETE").length === 0 ? (
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 px-4 py-6 text-center text-sm text-zinc-600">
            暂无活跃项目
          </div>
        ) : (
          <div className="space-y-2">
            {projects.filter((p) => p.state !== "COMPLETE").map((p) => (
              <div key={p.id} className="flex items-center gap-3 rounded-lg border border-zinc-800 bg-zinc-900/40 px-4 py-2.5">
                <StatusDot status={p.state} />
                <span className="flex-1 truncate text-sm text-zinc-200">{p.name}</span>
                <ProgressFraction completed={p.task_completed} total={p.task_total} />
              </div>
            ))}
          </div>
        )}
      </section>

      {/* 状态监控 */}
      <section>
        <h2 className="mb-3 text-sm font-medium text-zinc-400">状态监控</h2>
        <div className="grid grid-cols-2 gap-4">
          {/* MCP 连接 */}
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4 space-y-2">
            <div className="flex items-center gap-2 text-sm font-medium text-zinc-300">
              {mcpOnline > 0 ? <Wifi size={14} className="text-green-400" /> : <WifiOff size={14} className="text-red-400" />}
              MCP 连接
            </div>
            <div className="flex items-center gap-3 text-xs text-zinc-500">
              <span className="text-green-400">{mcpOnline} 已连接</span>
              {mcpStarted > 0 && <span className="text-yellow-400">{mcpStarted} 已启动</span>}
              <span>{connList.length - mcpOnline - mcpStarted} 未启动</span>
            </div>
          </div>
          {/* 硬件 */}
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4 space-y-3">
            <div className="flex items-center gap-2 text-sm font-medium text-zinc-300">
              <Cpu size={14} /> 硬件
            </div>
            {hw ? (
              <>
                <HwBar label="CPU" pct={hw.cpu_pct} />
                <HwBar label="RAM" pct={hw.ram_pct} />
                <HwBar label="GPU" pct={hw.gpu_pct} />
                <HwBar label="VRAM" pct={hw.vram_pct} />
              </>
            ) : (
              <div className="text-xs text-zinc-600">等待数据...</div>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
