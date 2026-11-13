import type {
  ApiConversationDetail,
  ApiConversationSummary,
  ApiMessage,
  ApiRun,
  ApiSendMessageResponse,
  ChatMessage,
  Conversation,
  ProviderInfo,
  ProviderProtocol,
  ProviderTestResult,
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

  if (!response.ok) {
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

  if (response.status === 204) {
    return undefined as T
  }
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
    messages,
    pinned: summary.pinned,
    archived: summary.archived,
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
    model_id?: string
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
      model_id: string | null
      archived: boolean
      pinned: boolean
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
}

export const runsApi = {
  cancel: (runId: string) =>
    request<ApiRun>(`/runs/${runId}/cancel`, { method: 'POST' }),
  get: (runId: string) => request<ApiRun>(`/runs/${runId}`),
}
