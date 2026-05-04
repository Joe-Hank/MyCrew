interface Props {
  completed: number;
  total: number;
}

/** 分数进度显示: 3/7 */
export function ProgressFraction({ completed, total }: Props) {
  const pct = total > 0 ? Math.round((completed / total) * 100) : 0;
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-zinc-400">
      <span className="font-mono">
        {completed}/{total}
      </span>
      <span className="h-1.5 w-16 overflow-hidden rounded-full bg-zinc-700">
        <span
          className="block h-full rounded-full bg-blue-500 transition-all duration-300"
          style={{ width: `${pct}%` }}
        />
      </span>
    </span>
  );
}
