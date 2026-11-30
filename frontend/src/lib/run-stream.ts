import { API_BASE } from '@/lib/api'
import type { Citation, TokenUsage } from '@/types'

interface RunEventEnvelope {
  seq: number
  run_id: string
  type: string
  ts: string
  data: Record<string, unknown>
}

export interface RunStreamHandlers {
  onDelta: (delta: string, messageId: string) => void
  onCitations?: (citations: Citation[], messageId: string) => void
  onCompleted: (usage?: TokenUsage) => void
  onFailed: (message: string) => void
  onCancelled: () => void
  onConnectionError?: (message: string) => void
}

function parseEvent(event: Event): RunEventEnvelope | null {
  const messageEvent = event as MessageEvent<string>
  try {
    return JSON.parse(messageEvent.data) as RunEventEnvelope
  } catch {
    return null
  }
}

function parseUsage(data: Record<string, unknown>): TokenUsage | undefined {
  const usage = data.usage
  if (!usage || typeof usage !== 'object') return undefined
  const record = usage as Record<string, unknown>
  const inputTokens = Number(record.input_tokens ?? 0)
  const outputTokens = Number(record.output_tokens ?? 0)
  if (!Number.isFinite(inputTokens) || !Number.isFinite(outputTokens)) return undefined
  return { inputTokens, outputTokens }
}

/**
 * 订阅一个 Run 的 SSE 事件。返回的函数用于主动关闭连接。
 * EventSource 自身会重连；只在终止事件后手动关闭。
 */
export function openRunStream(runId: string, handlers: RunStreamHandlers): () => void {
  let closed = false
  let terminal = false
  let completed = false
  let failed = false

  const source = new EventSource(`${API_BASE}/runs/${runId}/events?after_seq=0`)

  const close = () => {
    if (closed) return
    closed = true
    source.close()
  }

  source.onopen = () => {
    terminal = false
  }

  source.addEventListener('message.delta', (event) => {
    const envelope = parseEvent(event)
    if (!envelope) return
    const delta = envelope.data.delta
    const messageId = envelope.data.message_id
    if (typeof delta === 'string' && typeof messageId === 'string') {
      handlers.onDelta(delta, messageId)
    }
  })

  source.addEventListener('message.citations', (event) => {
    const envelope = parseEvent(event)
    if (!envelope) return
    const citations = envelope.data.citations
    const messageId = envelope.data.message_id
    if (Array.isArray(citations) && typeof messageId === 'string') {
      handlers.onCitations?.(citations as Citation[], messageId)
    }
  })

  source.addEventListener('message.completed', (event) => {
    const envelope = parseEvent(event)
    if (!envelope) return
    completed = true
    handlers.onCompleted(parseUsage(envelope.data))
  })

  source.addEventListener('message.failed', (event) => {
    const envelope = parseEvent(event)
    if (!envelope || failed) return
    failed = true
    terminal = true
    handlers.onFailed(
      typeof envelope.data.error === 'string'
        ? envelope.data.error
        : '模型生成失败，请稍后重试。',
    )
  })

  source.addEventListener('run.completed', (event) => {
    const envelope = parseEvent(event)
    if (!envelope) return
    terminal = true
    if (!completed) {
      completed = true
      handlers.onCompleted(parseUsage(envelope.data))
    }
    close()
  })

  source.addEventListener('run.failed', (event) => {
    const envelope = parseEvent(event)
    if (!envelope) return
    terminal = true
    if (!failed) {
      failed = true
      handlers.onFailed(
        typeof envelope.data.error === 'string'
          ? envelope.data.error
          : '模型生成失败，请稍后重试。',
      )
    }
    close()
  })

  source.addEventListener('run.cancelled', () => {
    terminal = true
    handlers.onCancelled()
    close()
  })

  source.onerror = () => {
    if (closed || terminal) return
    handlers.onConnectionError?.('事件流连接中断，正在尝试重连…')
  }

  return close
}
