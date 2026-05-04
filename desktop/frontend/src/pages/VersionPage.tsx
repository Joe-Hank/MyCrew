/**
 * 版本信息页
 *
 * 内容:
 * - 当前版本号
 * - 更新日志 (Changelog)
 * - 可用更新通知 (根据后台配置)
 * - 开源许可信息
 *
 * TODO: 接入后台版本检查 API
 */
export function VersionPage() {
  return (
    <div className="p-6">
      <h1 className="mb-6 text-xl font-semibold text-zinc-100">版本信息</h1>
      <div className="space-y-2 text-sm text-zinc-400">
        <p>MyCrew Desktop v0.1.0</p>
        <p>Build: development</p>
      </div>
    </div>
  );
}
