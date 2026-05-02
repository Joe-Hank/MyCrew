# ComfyUI MCP 能力边界总结

> 更新日期：2026-04-30
> ComfyUI 版本：0.20.1
> MCP 包版本：comfyui-mcp 全局安装（npm install -g）
> ComfyUI 安装路径：D:\ComfyUI\
> 运行地址：http://localhost:8188

---

## 一、环境概览

| 项目 | 值 |
|------|-----|
| ComfyUI 版本 | 0.20.1 |
| Python | 3.12.11 |
| PyTorch | 2.11.0+cu130 |
| GPU | NVIDIA GeForce RTX 5060 Ti |
| VRAM 总计 | 16 GB |
| VRAM 空闲 | ~14-15 GB |
| 可用节点数 | 1107 个 |
| 安装位置 | D:\ComfyUI\ |
| 工作流位置 | D:\ComfyUI\resources\ComfyUI\user\default\workflows\ |

### 已安装模型

**Checkpoints：**
- `atomixFLUXUnet_v10.safetensors`
- `cyberpunk.safetensors`
- `majicmixRealistic_v7.safetensors`
- `sdpose_wholebody_fp16.safetensors`

**LoRAs：**
- `hourglassv32_FLUX.safetensors`
- `flux.1_lora_colorful_v1.safetensors`
- `flux1_KreaAsian.safetensors`
- 其他见 ComfyUI 内部模型列表

**CLIP：**
- `clip_l.safetensors`
- `t5xxl_fp8_e4m3fn.safetensors`

**VAE：**
- `ae.safetensors`

### 预设 API 工作流

**APIuse/APIPort.json** — 已配置好的文生图 API 专用工作流
- 位置：`D:\ComfyUI\resources\ComfyUI\user\default\workflows\APIuse\APIPort.json`
- 节点 116（CLIPTextEncodeFlux）是提示词输入节点，agent 只需修改其 clip_l 和 t5xxl 文本
- 工作流已包含：Checkpoint加载(atomixFLUXUnet_v10)、LoRA(hourglassv32_FLUX)、CLIP加载(DualCLIPLoader: clip_l + t5xxl_fp8_e4m3fn)、KSampler(euler/simple, 20步)、VAELoader、VAEDecode、SaveImage
- 默认输出分辨率：720x1080

---

## 二、MCP 工具清单（36 个）

> 全局安装 comfyui-mcp 后可用 36 个工具。详见下方表格。

### 工作流执行（5 个）

| 工具名 | 说明 |
|--------|------|
| `enqueue_workflow` | 提交工作流执行，返回 prompt_id（非阻塞） |
| `get_job_status` | 根据 prompt_id 查询执行状态 |
| `get_queue` | 查看当前执行队列 |
| `cancel_job` | 取消当前任务 |
| `get_system_stats` | 获取系统信息（GPU、VRAM、Python 版本、OS） |

### 工作流操作（4 个）

| 工具名 | 说明 |
|--------|------|
| `create_workflow` | 从模板生成工作流：txt2img、img2img、upscale、inpaint |
| `modify_workflow` | 修改工作流：set_input、add_node、remove_node、connect、insert_between |
| `get_node_info` | 获取 /object_info 端点的可用节点 |
| `validate_workflow` | 干运行验证工作流完整性 |

### 工作流库管理（3 个）

| 工具名 | 说明 |
|--------|------|
| `list_workflows` | 列出已保存的工作流 |
| `get_workflow` | 按文件名加载指定工作流 |
| `save_workflow` | 保存工作流到库 |

### 图像管理（3 个）

| 工具名 | 说明 |
|--------|------|
| `upload_image` | 复制本地图片到 ComfyUI input/ 目录 |
| `workflow_from_image` | 从 PNG 元数据中提取工作流 |
| `list_output_images` | 浏览最近的输出图片 |

### 模型管理（3 个）

| 工具名 | 说明 |
|--------|------|
| `search_models` | 在 HuggingFace 搜索模型 |
| `download_model` | 下载模型 |
| `list_local_models` | 列出已安装模型 |

### 模型与可视化（2 个）

| 工具名 | 说明 |
|--------|------|
| `visualize_workflow` | 工作流转 Mermaid 图 |
| `mermaid_to_workflow` | Mermaid 图转工作流 |

### 内存管理（2 个）

| 工具名 | 说明 |
|--------|------|
| `clear_vram` | 释放 GPU VRAM |
| `get_embeddings` | 列出 Textual Inversion 嵌入 |

### 注册表与发现（3 个）

| 工具名 | 说明 |
|--------|------|
| `search_custom_nodes` | 搜索自定义节点包 |
| `get_node_pack_details` | 获取节点包详情 |
| `generate_node_skill` | 生成技能 .md 文件 |

### 诊断（2 个）

| 工具名 | 说明 |
|--------|------|
| `get_logs` | 获取 ComfyUI 服务器日志 |
| `get_history` | 获取执行历史 |

### 进程控制（3 个）

| 工具名 | 说明 |
|--------|------|
| `stop_comfyui` | 停止 ComfyUI |
| `start_comfyui` | 启动 ComfyUI |
| `restart_comfyui` | 重启 ComfyUI |

### 生成追踪器（2 个）

| 工具名 | 说明 |
|--------|------|
| `suggest_settings` | 根据历史建议采样器/步数/CFG |
| `generation_stats` | 生成统计 |

---

## 三、Agent 能力边界

### ✅ 能做的事

| 能力 | 涉及工具 |
|------|----------|
| 加载预设工作流（如 APIuse/APIPort） | `get_workflow` |
| 修改工作流参数（提示词、分辨率等） | `modify_workflow` |
| 提交工作流执行 | `enqueue_workflow` |
| 查询执行状态 | `get_job_status` |
| 查看/搜索可用模型 | `list_local_models`, `search_models` |
| 查询节点信息 | `get_node_info` |
| 列出已保存工作流 | `list_workflows` |
| 获取系统/VRAM 状态 | `get_system_stats` |
| 浏览已生成图片 | `list_output_images` |
| 获取服务器日志 | `get_logs` |
| 验证工作流合法性 | `validate_workflow` |

### ❌ 做不到的事

| 限制 | 原因 |
|------|------|
| 无法直接指定输出路径 | ComfyUI SaveImage 节点固定输出到 `ComfyUI/output/` |
| 无法自动复制输出到目标目录 | 需要 filesystem_mcp 或手动从 ComfyUI output/ 复制到目标目录 |
| 无法使用未安装的自定义节点 | 如「模型中台」「抽卡机」不在标准生态中 |

---

## 四、CrewAI 集成要点

### 4.1 comfyui_mcp 安装方式

**问题**：使用 `npx -y comfyui-mcp` 时，连续调用 2 次后第 3 次必定 hang 死（npx 缓存/检查机制导致）。

**解决**：全局安装 `npm install -g comfyui-mcp`，配置改为 `command="comfyui-mcp", args=[]`。
- 连接耗时从 ~1.6s 降到 ~0.2s，快 8 倍
- 稳定性从 3 次后必 hang 变为 5+ 次稳定

### 4.2 模型选择

**问题**：使用 `qwen-turbo` 模型时，`modify_workflow` 工具的大 JSON 参数容易生成损坏的 JSON，导致 API 400 报错：
```
The "function.arguments" parameter of the code model must be in JSON format
```

**解决**：
- 处理工作流/大 JSON 的 agent（comfyui_agent）使用 `qwen-plus`
- `.env` 中避免重复定义 `OPENAI_MODEL_NAME`（最后一个会覆盖前面）
- 各 agent 的 YAML 中 `model` 字段优先级高于 `.env` 的 fallback

### 4.3 文件系统写入能力

**问题**：comfyui_agent 没有 filesystem_mcp，只能生成图片但无法写入到 Unity 项目目录。

**解决**：给 comfyui_agent 配置添加 `"filesystem"` MCP，permission_mode 改为 `"create"`：
```yaml
mcps: ["comfyui", "filesystem"]
permission_mode: "create"
```

### 4.4 Agent 任务分配

**问题**：Planner 初始生成 PRD 时可能把 ComfyUI/Blender 任务分配给 `project_manager` 而非专用 agent。

**解决**：
1. 在指令文件的 `dependencies_context` 中明确说明各工具/服务对应哪个 agent
2. 或在 PRD 预览环节（`[r] 修改`）手动指定 agent 分配

### 4.5 ComfyUI API 异步执行流程

ComfyUI 的 API 是异步的：
1. POST `/prompt` → 返回 200 + prompt_id（**不立即生成图像**）
2. 轮询 `/history/{prompt_id}` → 最多 30 秒
3. 通常在 8-12s 后完成

这是正常行为，不是失败。agent 报告里描述的这个流程说明它在正确工作。

---

## 五、配置要点

### ComfyUI 路径

- 运行地址：http://localhost:8188
- 工作流目录：`D:\ComfyUI\resources\ComfyUI\user\default\workflows\`
- 输出目录：`D:\ComfyUI\output\`
- 输入目录：`D:\ComfyUI\input\`

### .env 模型配置最佳实践

```env
# 全局默认模型（fallback，当 agent YAML 未指定时使用）
OPENAI_MODEL_NAME=qwen-plus

# 其他模型注释掉，避免最后一个覆盖前面的
# OPENAI_MODEL_NAME=qwen-coder-plus
# OPENAI_MODEL_NAME=qwen-turbo
```

各 agent 的 YAML 中通过 `model` 字段独立配置：
```yaml
# comfyui_agent.yaml — 处理大 JSON，用 plus
model: "qwen-plus"

# project_manager.yaml — 任务拆解，turbo 够用
model: "qwen-turbo"

# unity_developer.yaml — 写代码，用 coder-plus
model: "qwen-coder-plus"
```

---

## 六、常见问题与解决方案

### Q1: comfyui_mcp 连接 hang 死

**原因**：`npx -y comfyui-mcp` 连续调用时缓存/检查机制导致第 3 次必 hang。

**解决**：`npm install -g comfyui-mcp`，mcp_config.py 中改为 `command="comfyui-mcp"`。

### Q2: modify_workflow 报错 JSON 格式不合法

**原因**：`qwen-turbo` 是轻量模型，处理大 JSON payload 时容易生成损坏的参数。

**解决**：改用 `qwen-plus` 模型。

### Q3: 生成的图像没有保存到 Unity 项目目录

**原因**：ComfyUI 的 SaveImage 节点输出到 `ComfyUI/output/` 固定目录。

**解决方案**：
1. 给 comfyui_agent 添加 filesystem_mcp
2. agent 从 `list_output_images` 获取实际路径后，用 filesystem_mcp 复制到 Unity 项目目录

### Q4: 自定义节点依赖缺失导致启动失败

**常见缺失依赖**：cv2 (opencv-python)、lark、matplotlib、gguf、diffusers

**解决**：在 ComfyUI 的虚拟环境中安装：
```bash
pip install opencv-python lark matplotlib gguf diffusers
```

---

## 七、最佳实践

1. **全局安装 comfyui-mcp**，不要用 npx 动态下载
2. **用 qwen-plus 处理工作流操作**，turbo 不适合大 JSON
3. **给 comfyui_agent 加 filesystem_mcp**，否则无法写文件到目标目录
4. **生成前先检查模型**：用 `list_local_models` 确认所需 checkpoint 已安装
5. **使用 `validate_workflow`**：提交前验证工作流完整性
6. **监控 VRAM**：用 `get_system_stats` 检查空闲 VRAM
7. **记录输出路径**：生成后用 `list_output_images` 获取实际文件位置
8. **明确 agent 分配**：Planner 可能分错 agent，需在指令文件或 review 环节明确指定
