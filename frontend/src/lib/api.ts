import type {
  ApiConversationDetail,
  ApiConversationSummary,
  ApiMessage,
  ApiRun,
  ApiSendMessageResponse,
  ChatMessage,
  Conversation,
  DatasetInfo,
  EmbeddingConfigDraft,
  EmbeddingConfigInfo,
  EmbeddingTestResult,
  MessageDeleteResponse,
  PaperInfo,
  ProviderInfo,
  RunLog,
  ProviderProtocol,
  ProviderTestResult,
  WorkspaceFile,
  WorkspaceFileContent,
  WorkspaceInfo,
  WorkspaceRunResult,
} from '@/types'

export const API_BASE = (
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? 'http://127.0.0.1:8000/api'
).replace(/\/$/, '')

export class ApiError extends Error {
  status: number
  retryable: boolean

  constructor(message: string, status: number, retryable = false) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.retryable = retryable
  }
}

async function throwApiError(response: Response): Promise<never> {
  let message = `请求失败（HTTP ${response.status}）`
  let retryable = response.status >= 500 || response.status === 429
  try {
    const body = (await response.json()) as {
      detail?: unknown
      code?: string
      retryable?: boolean
    }
    if (typeof body.detail === 'string') {
      message = body.detail
    } else if (Array.isArray(body.detail)) {
      const parts = body.detail.map((item) => {
        if (item && typeof item === 'object' && 'msg' in item) {
          return String((item as { msg: unknown }).msg)
        }
        return String(item)
      })
      if (parts.length) message = parts.join('；')
    }
    if (typeof body.retryable === 'boolean') retryable = body.retryable
  } catch {
    // Keep the HTTP fallback.
  }
  throw new ApiError(message, response.status, retryable)
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        'Content-Type': 'application/json',
        ...(init.headers ?? {}),
      },
    })
  } catch {
    throw new ApiError(
      `无法连接后端服务（${API_BASE}）。请确认后端已启动。`,
      0,
      true,
    )
  }

  if (!response.ok) await throwApiError(response)

  if (response.status === 204) {
    return undefined as T
  }
  return (await response.json()) as T
}

async function requestText(path: string): Promise<string> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`)
  } catch {
    throw new ApiError(
      `无法连接后端服务（${API_BASE}）。请确认后端已启动。`,
      0,
      true,
    )
  }
  if (!response.ok) await throwApiError(response)
  return await response.text()
}

async function uploadRequest<T>(path: string, formData: FormData): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: 'POST',
      body: formData,
    })
  } catch {
    throw new ApiError(
      `无法连接后端服务（${API_BASE}）。请确认后端已启动。`,
      0,
      true,
    )
  }

  if (!response.ok) await throwApiError(response)
  return (await response.json()) as T
}

export function toChatMessage(message: ApiMessage): ChatMessage {
  return {
    id: message.id,
    role: message.role,
    content: message.content,
    createdAt: Date.parse(message.created_at),
    status: message.status,
    modelId: message.model_id,
    usage: message.usage
      ? {
          inputTokens: message.usage.input_tokens ?? 0,
          outputTokens: message.usage.output_tokens ?? 0,
        }
      : undefined,
    citations: message.citations ?? undefined,
    error: message.error ?? undefined,
  }
}

export function toConversation(
  summary: ApiConversationSummary,
  messages: ChatMessage[] = [],
): Conversation {
  return {
    id: summary.id,
    title: summary.title,
    createdAt: Date.parse(summary.created_at),
    updatedAt: Date.parse(summary.updated_at),
    modelId: summary.model_id,
    providerConfigId: summary.provider_config_id,
    workspaceId: summary.workspace_id,
    messages,
    pinned: summary.pinned,
    archived: summary.archived,
    useRag: summary.use_rag,
    modelConfirmed: summary.model_confirmed,
    messageCount: summary.message_count,
  }
}

export function toConversationDetail(detail: ApiConversationDetail): Conversation {
  return toConversation(detail, detail.messages.map(toChatMessage))
}

export const providersApi = {
  list: () => request<ProviderInfo[]>('/providers'),
  create: (input: {
    name: string
    protocol: ProviderProtocol
    base_url: string
    api_key: string
    model: string
    is_default?: boolean
  }) =>
    request<ProviderInfo>('/providers', {
      method: 'POST',
      body: JSON.stringify(input),
    }),
  update: (
    id: string,
    input: Partial<{
      name: string
      protocol: ProviderProtocol
      base_url: string
      api_key: string
      model: string
      is_default: boolean
      capabilities: Record<string, unknown>
    }>,
  ) =>
    request<ProviderInfo>(`/providers/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(input),
    }),
  remove: (id: string) => request<void>(`/providers/${id}`, { method: 'DELETE' }),
  test: (id: string) =>
    request<ProviderTestResult>(`/providers/${id}/test`, { method: 'POST' }),
}

export const conversationsApi = {
  list: () => request<ApiConversationSummary[]>('/conversations'),
  create: (input: {
    title?: string
    provider_config_id?: string
    workspace_id?: string
    model_id?: string
    use_rag?: boolean
  }) =>
    request<ApiConversationSummary>('/conversations', {
      method: 'POST',
      body: JSON.stringify(input),
    }),
  get: (id: string) => request<ApiConversationDetail>(`/conversations/${id}`),
  update: (
    id: string,
    input: Partial<{
      title: string
      provider_config_id: string | null
      workspace_id: string | null
      model_id: string | null
      archived: boolean
      pinned: boolean
      use_rag: boolean
    }>,
  ) =>
    request<ApiConversationSummary>(`/conversations/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(input),
    }),
  remove: (id: string) => request<void>(`/conversations/${id}`, { method: 'DELETE' }),
}

export const messagesApi = {
  send: (
    conversationId: string,
    input: { content: string; provider_config_id?: string; model_id?: string },
  ) =>
    request<ApiSendMessageResponse>(`/conversations/${conversationId}/messages`, {
      method: 'POST',
      body: JSON.stringify(input),
    }),
  retry: (conversationId: string, messageId: string) =>
    request<ApiSendMessageResponse>(
      `/conversations/${conversationId}/messages/${messageId}/retry`,
      { method: 'POST' },
    ),
  remove: (conversationId: string, messageId: string) =>
    request<MessageDeleteResponse>(
      `/conversations/${conversationId}/messages/${messageId}`,
      { method: 'DELETE' },
    ),
}

export const logsApi = {
  list: (conversationId: string, limit = 200) =>
    request<RunLog[]>(`/conversations/${conversationId}/logs?limit=${limit}`),
}

export const runsApi = {
  cancel: (runId: string) =>
    request<ApiRun>(`/runs/${runId}/cancel`, { method: 'POST' }),
  get: (runId: string) => request<ApiRun>(`/runs/${runId}`),
  resolveToolApproval: (runId: string, callId: string, approved: boolean) =>
    request<{ ok: boolean }>(
      `/runs/${runId}/tool-calls/${encodeURIComponent(callId)}/approval`,
      {
        method: 'POST',
        body: JSON.stringify({ approved }),
      },
    ),
}

export const datasetsApi = {
  list: () => request<DatasetInfo>('/datasets'),
}

export const workspacesApi = {
  list: () => request<WorkspaceInfo[]>('/workspaces'),
  create: (name: string) =>
    request<WorkspaceInfo>('/workspaces', {
      method: 'POST',
      body: JSON.stringify({ name }),
    }),
  update: (id: string, name: string) =>
    request<WorkspaceInfo>(`/workspaces/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ name }),
    }),
  remove: (id: string) =>
    request<void>(`/workspaces/${id}`, { method: 'DELETE' }),
}

function workspaceQuery(workspaceId?: string | null) {
  return workspaceId ? `workspace_id=${encodeURIComponent(workspaceId)}` : ''
}

export const workspaceApi = {
  files: (workspaceId?: string | null) => {
    const query = workspaceQuery(workspaceId)
    return request<WorkspaceFile[]>(`/workspace/files${query ? `?${query}` : ''}`)
  },
  read: (path: string, workspaceId?: string | null) => {
    const query = workspaceQuery(workspaceId)
    return request<WorkspaceFileContent>(
      `/workspace/file?path=${encodeURIComponent(path)}${query ? `&${query}` : ''}`,
    )
  },
  write: (path: string, content: string, workspaceId?: string | null) =>
    request<WorkspaceFileContent>('/workspace/file', {
      method: 'PUT',
      body: JSON.stringify({
        path,
        content,
        ...(workspaceId ? { workspace_id: workspaceId } : {}),
      }),
    }),
  remove: (path: string, workspaceId?: string | null) => {
    const query = workspaceQuery(workspaceId)
    return request<void>(
      `/workspace/file?path=${encodeURIComponent(path)}${query ? `&${query}` : ''}`,
      { method: 'DELETE' },
    )
  },
  run: (command: string, timeoutSeconds?: number, workspaceId?: string | null) =>
    request<WorkspaceRunResult>('/workspace/run', {
      method: 'POST',
      body: JSON.stringify({
        command,
        ...(timeoutSeconds ? { timeout_seconds: timeoutSeconds } : {}),
        ...(workspaceId ? { workspace_id: workspaceId } : {}),
      }),
    }),
}

export const papersApi = {
  list: (query?: string) => {
    const suffix = query?.trim() ? `?query=${encodeURIComponent(query.trim())}` : ''
    return request<PaperInfo[]>(`/papers${suffix}`)
  },
  get: (id: string) => request<PaperInfo>(`/papers/${id}`),
  upload: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return uploadRequest<PaperInfo>('/papers', form)
  },
  parse: (id: string) =>
    request<PaperInfo>(`/papers/${id}/parse`, { method: 'POST' }),
  markdown: (id: string) => requestText(`/papers/${id}/markdown`),
  update: (
    id: string,
    input: Partial<{
      title: string
      authors: string[]
      year: number | null
      venue: string | null
      doi: string | null
      arxiv_id: string | null
      abstract: string | null
    }>,
  ) =>
    request<PaperInfo>(`/papers/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(input),
    }),
  index: (id: string) =>
    request<PaperInfo>(`/papers/${id}/index`, { method: 'POST' }),
  indexAll: () =>
    request<{ queued: number }>('/papers/index-all', { method: 'POST' }),
  remove: (id: string) => request<void>(`/papers/${id}`, { method: 'DELETE' }),
  fileUrl: (id: string, download = false) =>
    `${API_BASE}/papers/${id}/file${download ? '?download=1' : ''}`,
}

export const embeddingConfigsApi = {
  list: () => request<EmbeddingConfigInfo[]>('/embedding-configs'),
  create: (draft: EmbeddingConfigDraft) =>
    request<EmbeddingConfigInfo>('/embedding-configs', {
      method: 'POST',
      body: JSON.stringify({
        name: draft.name.trim(),
        base_url: draft.baseUrl.trim(),
        api_key: draft.apiKey.trim(),
        model: draft.model.trim(),
        batch_size: draft.batchSize,
        is_default: draft.isDefault ?? false,
      }),
    }),
  update: (
    id: string,
    draft: Partial<EmbeddingConfigDraft>,
  ) =>
    request<EmbeddingConfigInfo>(`/embedding-configs/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({
        ...(draft.name !== undefined ? { name: draft.name.trim() } : {}),
        ...(draft.baseUrl !== undefined ? { base_url: draft.baseUrl.trim() } : {}),
        ...(draft.apiKey?.trim() ? { api_key: draft.apiKey.trim() } : {}),
        ...(draft.model !== undefined ? { model: draft.model.trim() } : {}),
        ...(draft.batchSize !== undefined ? { batch_size: draft.batchSize } : {}),
        ...(draft.isDefault !== undefined ? { is_default: draft.isDefault } : {}),
      }),
    }),
  remove: (id: string) =>
    request<void>(`/embedding-configs/${id}`, { method: 'DELETE' }),
  test: (id: string) =>
    request<EmbeddingTestResult>(`/embedding-configs/${id}/test`, {
      method: 'POST',
    }),
}
