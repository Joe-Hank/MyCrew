# MyCrew Desktop - Agent 实施规范

## 项目定位

这是 MyCrew CrewAI 工作流的桌面应用打包项目。架构为 Tauri 2.0 + React + FastAPI。

## 关键引用文档

- `../docs/desktop_architecture.md` — 完整架构设计 (必读 Section 5 前端设计)
- `IMPLEMENTATION_GUIDE.md` — 实施蓝图、文件清单、接口约定
- `BUILD.md` — 构建和打包指南

## 核心代码在 `../src/crewai_workflow/`

**不要复制源码到 `backend/core/`**。通过 `sys.path` 引用现有代码：
```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
```

## 编码规范

### Python (后端)
- 使用 async/await，所有 API handler 都是 async
- Harness.run() 等同步操作用 `asyncio.to_thread()` 包装
- 类型注解必须完整
- 日志统一用 `structlog` 或 Python `logging` + JSON formatter
- 不要使用 `input()` — 全部通过 `InteractionProvider` 接口

### TypeScript (前端)
- 严格模式 (`strict: true`)
- 组件用函数式 + hooks
- 状态管理用 Zustand，每个 store 一个文件
- WebSocket 事件类型定义在 `types/events.ts`
- 样式用 Tailwind CSS，不写自定义 CSS（除 globals.css）
- 组件文件名 PascalCase，hooks 文件名 camelCase

### Rust (Tauri 壳层)
- 只写脚手架代码（约 50 行），不写业务逻辑
- sidecar 管理用 Tauri 2.0 原生 API

## WebSocket 事件约定

所有消息格式: `{ "type": "domain.action", "data": {...} }`

事件类型枚举见 `frontend/src/types/events.ts`。

## API 约定

- 基础路径: `/api/`
- 响应格式: `{ "ok": true, "data": ... }` 或 `{ "ok": false, "error": "..." }`
- 后端端口: 18321

## 踩坑经验 (Lessons Learned)

### Zustand selector 返回新引用 → 无限循环
- **症状**: `Maximum update depth exceeded`，`getSnapshot should be cached`
- **根因**: Zustand 默认用 `===` 比较 selector 返回值。如果 selector 返回新对象 `(s) => ({a: s.x, b: s.y})` 或新数组 `?? []`，每次渲染都是新引用 → 判定状态变了 → 重渲染 → 死循环
- **修复方案**:
  - 返回对象: 用 `useShallow` 包裹 selector → `useStore(useShallow((s) => ({...})))`
  - fallback 空数组: 提取为模块级常量 `const EMPTY: readonly never[] = []`，用 `?? EMPTY` 代替 `?? []`
  - 或者拆成多个原子 selector，每个只返回原始值

### WebSocket + React Strict Mode
- **症状**: `WebSocket is closed before the connection is established`
- **根因**: 开发模式 StrictMode 会 mount → unmount → remount，第一次 mount 创建的 WS 在 unmount 时被 cleanup 关掉
- **修复方案**: useEffect 内用 `let disposed = false` 标志位，cleanup 时设 true，connect/onopen/onclose 内检查 disposed 再决定是否继续
- **注意**: 这个错误在 StrictMode 下仍会出现一次（第一次 mount 的 WS 被关），属于正常行为，不影响功能

### 前端 fetch 跨端口
- **症状**: 前端 5173 → `fetch("/api/...")` 请求到 Vite dev server 而非后端 18321
- **修复**: 用绝对 URL `http://${hostname}:18321/api/...`，或配置 Vite proxy

## 不要做的事

- 不要修改 `../src/crewai_workflow/` 下的任何文件
- 不要在后端使用 `input()`，全部走 `InteractionProvider`
- 不要引入 Electron 相关依赖
- 不要编写单元测试（后续单独处理）
- 不要创建 README.md 或其他文档文件（已有）
