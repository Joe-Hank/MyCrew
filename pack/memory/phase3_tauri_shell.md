# Phase 3 记忆压缩 — Tauri 壳层

## 完成清单

### main.rs
- 启动 sidecar: `shell.sidecar("mycrew-backend").spawn()`
- 子进程句柄存入 `SidecarState(Mutex<Option<CommandChild>>)`
- 后台 async 线程收集 stdout/stderr 日志
- 后端意外退出时 emit `backend-crashed` 事件到前端
- 健康检查: `ureq::get` 轮询 `http://localhost:18321/api/health`, 最多 30 次, 间隔 500ms
- 就绪后 emit `backend-ready`, 超时 emit `backend-timeout`
- 窗口标题设为 `MyCrew Desktop v{version}`
- `on_window_event(Destroyed)` 时 `child.kill()` 优雅关闭

### Cargo.toml
- 新增依赖: `ureq = "2.10"` (同步 HTTP 客户端, 用于健康检查)
- 已有: tauri 2 + tauri-plugin-shell 2 + serde + serde_json

### capabilities/default.json
- Tauri 2 权限声明
- 授权: core:default, event, window, webview, shell:allow-spawn/kill/stdin-write
- sidecar 执行权限: `shell:allow-execute` → `mycrew-backend`

### tauri.conf.json (未修改, 已满足需求)
- 窗口: 1440x900, min 1024x680, 居中
- CSP: 允许 localhost:18321 HTTP + WS
- externalBin: `binaries/mycrew-backend`
- bundle targets: msi

### build.rs
- 标准 `tauri_build::build()`, 无需修改

## 前端需监听的 Tauri 事件
- `backend-ready` — 后端就绪, 可开始 WS 连接
- `backend-crashed` — 后端意外退出, 显示错误提示
- `backend-timeout` — 后端启动超时

## 下一步 Phase 4
- 扩展功能: EmployeePage, DocumentPage, SettingsPage 实现
- 后端扩展 API: mcp, agent, document, config, ai, hardware
