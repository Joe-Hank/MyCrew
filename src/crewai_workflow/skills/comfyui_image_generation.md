# ComfyUI Image Generation Skill
# Skill ID: comfyui_image_generation
# Relevant agents: comfyui_agent, concept_artist

> 更新日期：2026-05-01
> ComfyUI 版本：0.20.1
> 输出目录：D:\ComfyUI\resources\ComfyUI\output\

---

## 快速指引 — 使用预设 APIuse/APIPort 工作流生成图像

**这是你（comfyui_agent）最常用的方式。** 工作流已在 ComfyUI 中配置好，你只需要修改提示词。

### 步骤（严格按顺序执行）

#### Step 1: 读取工作流 JSON 文件

```
文件路径: D:\ComfyUI\resources\ComfyUI\user\default\workflows\APIuse\APIPort.json
```

使用 Filesystem MCP 的 `read_file` 工具读取此文件，得到完整的 JSON 对象。

#### Step 2: 修改节点 116 的提示词

在 JSON 中找到 `"116"` 节点（类型为 `CLIPTextEncodeFlux`），修改其 `inputs` 中的文本字段：

```json
"116": {
  "class_type": "CLIPTextEncodeFlux",
  "inputs": {
    "clip_l": "在这里填入正面提示词",
    "t5xxl": "在这里填入正面提示词（与 clip_l 相同或相似）",
    "guidance": 3.5,
    "clip": ["127", 1]
  }
}
```

**重要**：
- `clip_l` 和 `t5xxl` 都是字符串字段，填入你的提示词
- **只改这两个字段**，不要改其他节点
- 不要改变工作流的节点连接关系

#### Step 3: 提交到 ComfyUI API

```
POST http://localhost:8188/api/prompt
Content-Type: application/json

{"prompt": <修改后的完整 JSON 对象>}
```

返回 `{"prompt_id": "xxx"}` 表示提交成功。

#### Step 4: 轮询执行状态

```
GET http://localhost:8188/api/history/{prompt_id}
```

每隔 3-5 秒查询一次，直到 `"status": {"status_str": "success"}`。
通常 8-15 秒完成。如果 `"status_str": "error"`，检查 `status.messages` 中的错误。

#### Step 5: 获取生成的图片

成功后，在 `outputs` 中找到 `images` 数组：
```json
{"outputs": {"119": {"images": [{"filename": "Charactor_Police_Celluloid_00001_.png", "subfolder": "", "type": "output"}]}}}
```

实际文件路径为：
```
D:\ComfyUI\resources\ComfyUI\output\Charactor_Police_Celluloid_00001_.png
```

**文件名格式**：`Charactor_Police_Celluloid_NNNNN_.png`（由工作流中的 SaveImage 节点 119 决定）

#### Step 6: 移动到交付路径

使用 Filesystem MCP 的 `move_file` 工具，将生成的图片从 ComfyUI output 目录移动到任务要求的绝对路径。

**示例**：
```
move_file(
  source: "D:\ComfyUI\resources\ComfyUI\output\Charactor_Police_Celluloid_00001_.png",
  destination: "D:\UnityProjects\Mercy_1910\Assets\Resources\UI\Textures\ChatBubble_User.png"
)
```

---

## 提示词编写规范

### 正面提示词格式（填入 clip_l 和 t5xxl）

```
[质量标签], [风格描述], [主体内容], [灯光/氛围], [构图/视角]
```

**示例（汽水广告图）**：
```
masterpiece, best quality, commercial product photography, glossy soda can with condensation drops, tropical vibrant background, bold modern typography, studio lighting, ultra-detailed, photorealistic, 8k
```

### 负面提示词（如需）

该工作流节点 128 是负面提示，默认为空。如果需要添加：
```
worst quality, low quality, bad anatomy, deformed, ugly, text, watermark, blurry
```

---

## 工作流节点结构（APIuse/APIPort.json 完整清单）

| 节点ID | 类型 | 作用 | 可修改参数 |
|--------|------|------|-----------|
| 126 | CheckpointLoaderSimple | 加载 atomixFLUXUnet_v10 | ckpt_name（通常不改） |
| 124 | DualCLIPLoader | 加载 clip_l + t5xxl_fp8_e4m3fn | 不改 |
| 127 | LoraLoader | 加载 hourglassv32_FLUX | strength_model/clip（通常不改） |
| **116** | **CLIPTextEncodeFlux** | **正面提示词输入** | **clip_l, t5xxl ← 你改这里** |
| 128 | CLIPTextEncode | 负面提示词 | text（可选改） |
| 5 | EmptyLatentImage | 分辨率/批量大小 | width=720, height=1080, batch_size=1 |
| 3 | KSampler | 采样 | seed/steps/cfg/sampler（通常不改） |
| 129 | VAELoader | VAE 加载 | 不改 |
| 8 | VAEDecode | VAE 解码 | 不改 |
| **119** | **SaveImage** | 保存输出 | filename_prefix=Charactor_Police_Celluloid |

**⚠️ 你只需要改节点 116 的 `clip_l` 和 `t5xxl` 字段。其他节点保持原样。**

---

## 使用 MCP 工具调用（替代方案）

如果 Filesystem MCP + HTTP API 方式不可用，可尝试 ComfyUI MCP 工具：

```
1. get_workflow(filename="APIuse/APIPort.json")  → 加载工作流
2. modify_workflow(...)                          → 修改节点参数
3. enqueue_workflow(...)                         → 提交执行
4. get_job_status(prompt_id=...)                 → 查询状态
5. list_output_images()                          → 获取生成的图片
```

但注意：MCP 的 `get_workflow` 可能返回的不是你期望的格式，HTTP API + Filesystem 方式更可靠。

---

## 常见错误及解决

| 错误 | 原因 | 解决 |
|------|------|------|
| `"Node 116 not found"` | JSON 中节点 116 被误删或 key 格式不对 | 确保 JSON 中 `"116"` 是字符串 key |
| `"prompt has no outputs"` | 工作流 JSON 格式错误或无输出节点 | 用 `validate_workflow` 检查后再提交 |
| 文件移动失败 | 源文件不存在 | 先确认 ComfyUI output 目录中确实生成了图片 |
| API 返回 400 | prompt 参数不是合法 JSON | 确保 POST body 是 `{"prompt": {...}}` 格式 |
| 执行超时 | ComfyUI 正在加载模型 | 首次运行需要 30-60s 加载模型，增加轮询超时 |

---

## 关键注意事项

1. **读取 JSON 文件，不要把路径字符串当 JSON 提交** — 必须先 `read_file` 获取 JSON 内容
2. **节点 ID 是字符串** — JSON 中 `"116"` 是字符串 key，不是数字
3. **只改提示词，不改其他参数** — 工作流已验证可用，不要动采样器、模型、VAE 等
4. **输出文件名不是固定的** — SaveImage 节点用了动态前缀，文件名类似 `Charactor_Police_Celluloid_00001_.png`
5. **必须用 move_file 移动** — ComfyUI 只输出到 output 目录，不会自动放到 Unity 项目
6. **使用绝对路径** — 所有文件操作必须使用绝对路径
