# MyCrew Desktop - 构建指南

## 开发模式

```bash
# 终端 1: 启动后端
cd desktop/backend
python main.py
# → FastAPI on http://localhost:18321

# 终端 2: 启动前端 (Vite HMR)
cd desktop/frontend
pnpm dev
# → React on http://localhost:5173

# 终端 3: 启动 Tauri 开发模式 (可选, 也可直接用浏览器调试)
cd desktop
cargo tauri dev
```

## 生产构建

```bash
# 1. 前端编译
cd desktop/frontend
pnpm build
# 产物 → desktop/frontend/dist/

# 2. 后端打包
cd desktop/backend
pyinstaller --onedir --name mycrew-backend main.py
# 产物 → desktop/backend/dist/mycrew-backend/

# 3. Tauri 打包 (整合前端 + 后端 sidecar)
cd desktop
cargo tauri build
# 产物 → desktop/src-tauri/target/release/bundle/msi/
```

## 产物结构

```
MyCrew-Desktop-Setup-x.y.z.msi
  ├── MyCrew Desktop.exe       (Tauri 壳层, ~5 MB)
  ├── resources/
  │   ├── frontend/            (React 静态文件, ~3 MB)
  │   └── mycrew-backend/      (PyInstaller 产物, ~150 MB)
  └── WebView2Loader.dll
```

## 环境变量

| 变量 | 用途 | 默认值 |
|---|---|---|
| `MYCREW_PORT` | FastAPI 端口 | 18321 |
| `MYCREW_DATA_DIR` | 运行时数据目录 | `./data` |
| `OPENAI_API_KEY` | Dashscope API Key | (必填) |
| `ZHIPUAI_API_KEY` | ZhipuAI API Key | (可选) |
