export type MessageRole = 'user' | 'assistant' | 'system'

export type MessageStatus = 'streaming' | 'complete' | 'stopped' | 'error'

export type CitationSourceType = 'paper' | 'experiment' | 'memory'

export interface Citation {
  id: string
  sourceType: CitationSourceType
  title: string
  page?: number
  pageEnd?: number
  quote?: string
  href?: string
  paperId?: string
  chunkId?: string
  section?: string[]
}

export interface TokenUsage {
  inputTokens: number
  outputTokens: number
  durationMs?: number
}

export type ToolRisk = 'read' | 'write'

export type ToolStatus =
  | 'running'
  | 'awaiting_approval'
  | 'denied'
  | 'completed'
  | 'failed'

export interface ToolActivity {
  id: string
  runId: string
  name: string
  arguments?: Record<string, unknown>
  risk: ToolRisk
  status: ToolStatus
  summary?: string
  diff?: string
  content?: string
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
  toolCalls?: ToolActivity[]
  error?: string
}

export interface Conversation {
  id: string
  title: string
  createdAt: number
  updatedAt: number
  modelId: string | null
  providerConfigId: string | null
  workspaceId: string | null
  messages: ChatMessage[]
  pinned: boolean
  archived: boolean
  useRag: boolean
  modelConfirmed: boolean
  messageCount: number
}

export interface WorkspaceInfo {
  id: string
  project_id: string
  name: string
  is_default: boolean
  conversation_count: number
  root: string
  display_path: string
  created_at: string
  updated_at: string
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
  workspace_id: string | null
  model_id: string | null
  archived: boolean
  pinned: boolean
  use_rag: boolean
  model_confirmed: boolean
  created_at: string
  updated_at: string
}

export interface ApiConversationDetail extends ApiConversationSummary {
  messages: ApiMessage[]
}

export interface DatasetEntry {
  name: string
  path: string
  is_dir: boolean
  size: number
  file_count: number
  truncated: boolean
}

export interface DatasetInfo {
  root: string
  exists: boolean
  entries: DatasetEntry[]
}

export interface WorkspaceFile {
  path: string
  size: number
  modified_at: number
}

export interface WorkspaceFileContent extends WorkspaceFile {
  content: string
}

export interface WorkspaceRunResult {
  command: string
  cwd: string
  exit_code: number
  stdout: string
  stderr: string
  duration_ms: number
  timed_out: boolean
  truncated: boolean
}

export interface MessageDeleteResponse {
  deleted_message_ids: string[]
}

export interface ApiSendMessageResponse {
  run_id: string
  user_message: ApiMessage
  assistant_message: ApiMessage
}

export interface RunLog {
  id: number
  run_id: string
  conversation_id: string
  stage: string
  event: string
  level: string
  message: string
  payload: Record<string, unknown>
  duration_ms: number | null
  created_at: string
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
  index_error: string | null
  indexed_at: string | null
  chunk_count: number | null
  file_id: string | null
  file_size: number
  original_name: string
  created_at: string
  updated_at: string
}

export interface EmbeddingConfigInfo {
  id: string
  name: string
  protocol: 'openai_compatible'
  base_url: string
  model: string
  dimensions: number
  batch_size: number
  is_default: boolean
  api_key_masked: string
  created_at: string
  updated_at: string
}

export interface EmbeddingConfigDraft {
  name: string
  baseUrl: string
  apiKey: string
  model: string
  batchSize: number
  isDefault?: boolean
}

export interface EmbeddingTestResult {
  ok: boolean
  model: string
  dimensions: number
  latency_ms: number
  message: string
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
  providerConfigId?: string
}
