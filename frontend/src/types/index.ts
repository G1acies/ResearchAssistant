export type MessageRole = 'user' | 'assistant' | 'system'

export type MessageStatus = 'streaming' | 'complete' | 'stopped' | 'error'

export type CitationSourceType = 'paper' | 'experiment' | 'memory'

export interface Citation {
  id: string
  sourceType: CitationSourceType
  title: string
  page?: number
  quote?: string
  href?: string
}

export interface TokenUsage {
  inputTokens: number
  outputTokens: number
  durationMs?: number
}

export interface ChatMessage {
  id: string
  role: MessageRole
  content: string
  createdAt: number
  status: MessageStatus
  modelId?: string | null
  usage?: TokenUsage
  citations?: Citation[]
  error?: string
}

export interface Conversation {
  id: string
  title: string
  createdAt: number
  updatedAt: number
  modelId: string | null
  providerConfigId: string | null
  messages: ChatMessage[]
  pinned: boolean
  archived: boolean
  messageCount: number
}

export type ProviderProtocol = 'anthropic' | 'openai_compatible'

export interface ProviderInfo {
  id: string
  name: string
  protocol: ProviderProtocol
  base_url: string
  model: string
  is_default: boolean
  capabilities: Record<string, unknown>
  api_key_masked: string
  created_at: string
  updated_at: string
}

export interface ProviderDraft {
  name: string
  protocol: ProviderProtocol
  baseUrl: string
  apiKey: string
  model: string
}

export interface ProviderTestResult {
  ok: boolean
  protocol: string
  model: string
  latency_ms: number
  response_preview: string
  message: string
}

export interface ApiMessage {
  id: string
  role: MessageRole
  content: string
  status: MessageStatus
  model_id: string | null
  usage: {
    input_tokens?: number
    output_tokens?: number
    total_tokens?: number
  } | null
  error: string | null
  citations: Citation[] | null
  created_at: string
}

export interface ApiConversationSummary {
  id: string
  title: string
  message_count: number
  provider_config_id: string | null
  model_id: string | null
  archived: boolean
  pinned: boolean
  created_at: string
  updated_at: string
}

export interface ApiConversationDetail extends ApiConversationSummary {
  messages: ApiMessage[]
}

export interface ApiSendMessageResponse {
  run_id: string
  user_message: ApiMessage
  assistant_message: ApiMessage
}

export interface ApiRun {
  id: string
  conversation_id: string
  user_message_id: string | null
  assistant_message_id: string | null
  status: string
  model_id: string | null
  error: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
}

export interface PaperInfo {
  id: string
  title: string
  authors: string[]
  year: number | null
  venue: string | null
  doi: string | null
  arxiv_id: string | null
  abstract: string | null
  status: string
  page_count: number | null
  parse_error: string | null
  parsed_at: string | null
  parse_warnings: string[]
  file_id: string | null
  file_size: number
  original_name: string
  created_at: string
  updated_at: string
}

export type Theme = 'dark' | 'light'

export interface ModelOption {
  id: string
  label: string
  shortLabel: string
  provider: string
  protocol: ProviderProtocol | 'local'
  contextWindow: number
  description: string
  tag?: string
}
