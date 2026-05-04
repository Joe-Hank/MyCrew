const BASE_URL = `http://${window.location.hostname}:18321/api`;

interface ApiResponse<T> {
  ok: boolean;
  data?: T;
  error?: string;
}

async function request<T>(
  method: string,
  path: string,
  body?: unknown,
): Promise<ApiResponse<T>> {
  const res = await fetch(`${BASE_URL}${path}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  return res.json();
}

export const api = {
  // 项目
  startProject: (instructionYaml: string) =>
    request<{ project_id: string }>("POST", "/project/start", { instruction_yaml: instructionYaml }),
  confirmProject: (projectId: string) =>
    request("POST", `/project/${projectId}/confirm`),
  pauseProject: (projectId: string) =>
    request("POST", `/project/${projectId}/pause`),
  getProjects: () =>
    request<unknown[]>("GET", "/projects"),

  // 任务
  getTasks: (projectId: string) =>
    request("GET", `/project/${projectId}/tasks`),
  respondToInput: (projectId: string, taskId: string, response: string) =>
    request("POST", `/task/${taskId}/respond`, { project_id: projectId, response }),
  chatWithAgent: (taskId: string, message: string) =>
    request("POST", `/task/${taskId}/chat`, { message }),

  // MCP
  getMCPStatus: () =>
    request("GET", "/mcp/status"),
  connectMCP: (name: string) =>
    request("POST", `/mcp/${name}/connect`),
  disconnectMCP: (name: string) =>
    request("POST", `/mcp/${name}/disconnect`),
  reconnectAllMCP: () =>
    request("POST", "/mcp/reconnect-all"),

  // AI 对话
  sendAIMessage: (model: string, sessionId: string, message: string, referenceFiles: string[], thinking: boolean = false, subModel?: string) =>
    request("POST", "/chat/send", { model, session_id: sessionId, message, reference_files: referenceFiles, thinking, sub_model: subModel }),

  // 配置
  getConfig: (category: string) =>
    request("GET", `/config/${category}`),
  updateConfig: (category: string, content: string) =>
    request("PUT", `/config/${category}`, { content }),

  // Agent/Crew
  getAgents: () => request("GET", "/agents"),
  getCrews: () => request("GET", "/crews"),
  updateAgent: (key: string, config: unknown) =>
    request("PUT", `/agents/${key}`, config),

  // 文档
  getDocTree: () => request("GET", "/docs/tree"),
  getDocContent: (path: string) =>
    request<{ content: string }>("GET", `/docs/content?path=${encodeURIComponent(path)}`),

  // 硬件
  getHardwareStats: () => request("GET", "/hardware/stats"),

  // 全量状态
  getSnapshot: () => request("GET", "/state/snapshot"),
};
