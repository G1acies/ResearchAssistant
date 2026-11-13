import { useEffect, useRef, useState } from 'react'
import { AlertCircle, Loader2, MessageSquareDashed, Plus } from 'lucide-react'
import { useNavigate, useParams } from 'react-router-dom'
import { Composer } from '@/components/chat/composer'
import { EmptyState } from '@/components/chat/empty-state'
import { MessageItem } from '@/components/chat/message-item'
import { Button } from '@/components/ui/button'
import {
  ApiError,
  messagesApi,
  runsApi,
  toChatMessage,
} from '@/lib/api'
import { getModelOption } from '@/lib/models'
import { openRunStream } from '@/lib/run-stream'
import { isNearBottom } from '@/lib/utils'
import { useChatStore } from '@/stores/chat-store'
import { useCurrentProvider, useSettingsStore } from '@/stores/settings-store'
import { useStreamingStore } from '@/stores/streaming-store'
import { useUiStore } from '@/stores/ui-store'
import type { ChatMessage } from '@/types'

function messageOf(error: unknown) {
  if (error instanceof ApiError) return error.message
  if (error instanceof Error) return error.message
  return '请求失败，请稍后重试。'
}

export function ChatView() {
  const { conversationId } = useParams()
  const navigate = useNavigate()
  const [input, setInput] = useState('')
  const [sendError, setSendError] = useState<string | null>(null)
  const [streamNotice, setStreamNotice] = useState<string | null>(null)
  const scrollRef = useRef<HTMLDivElement>(null)
  const stickToBottom = useRef(true)
  const closeStreamRef = useRef<(() => void) | null>(null)

  const conversations = useChatStore((state) => state.conversations)
  const loadingConversationId = useChatStore((state) => state.loadingConversationId)
  const createConversation = useChatStore((state) => state.createConversation)
  const deleteConversation = useChatStore((state) => state.deleteConversation)
  const loadConversation = useChatStore((state) => state.loadConversation)
  const loadConversations = useChatStore((state) => state.loadConversations)
  const addMessage = useChatStore((state) => state.addMessage)
  const updateMessage = useChatStore((state) => state.updateMessage)
  const appendMessageContent = useChatStore((state) => state.appendMessageContent)
  const replaceMessages = useChatStore((state) => state.replaceMessages)

  const provider = useCurrentProvider()
  const providers = useSettingsStore((state) => state.providers)
  const selectedModelId = useSettingsStore((state) => state.selectedModelId)
  const openSettings = useUiStore((state) => state.openSettings)

  const streamingConversationId = useStreamingStore((state) => state.conversationId)
  const streamingMessageId = useStreamingStore((state) => state.messageId)

  const conversation = conversations.find((item) => item.id === conversationId)
  const messages = conversation?.messages ?? []
  const isStreaming = streamingConversationId === conversation?.id
  const isOtherStreaming = Boolean(
    streamingConversationId && streamingConversationId !== conversation?.id,
  )
  const conversationProvider = conversation?.providerConfigId
    ? (providers.find((item) => item.id === conversation.providerConfigId) ?? null)
    : null
  const sendProvider = conversationProvider ?? provider
  const sendModelId = conversation?.modelId ?? selectedModelId
  const activeModelId = sendModelId
  const activeModel = getModelOption(activeModelId, sendProvider)
  const lastMessage = messages.at(-1)
  const lastContentLength = lastMessage?.content.length ?? 0
  const isLoadingConversation =
    Boolean(conversationId) &&
    loadingConversationId === conversationId &&
    (!conversation || conversation.messages.length === 0)

  useEffect(() => {
    if (!conversationId) return
    if (streamingConversationId === conversationId) return
    void loadConversation(conversationId)
  }, [conversationId, streamingConversationId, loadConversation])

  useEffect(() => {
    stickToBottom.current = true
    const element = scrollRef.current
    if (element) {
      window.requestAnimationFrame(() => {
        element.scrollTop = element.scrollHeight
      })
    }
  }, [conversationId])

  useEffect(() => {
    if (!stickToBottom.current) return
    const element = scrollRef.current
    if (!element) return
    element.scrollTop = element.scrollHeight
  }, [messages.length, lastContentLength])

  useEffect(() => {
    return () => {
      closeStreamRef.current?.()
      closeStreamRef.current = null
    }
  }, [])

  function startAssistantStream(
    targetConversationId: string,
    assistant: ChatMessage,
    runId: string,
  ) {
    const startedAt = Date.now()
    useStreamingStore.getState().start(targetConversationId, assistant.id, runId)
    closeStreamRef.current?.()
    closeStreamRef.current = openRunStream(runId, {
      onDelta: (delta, messageId) => {
        setStreamNotice(null)
        appendMessageContent(targetConversationId, messageId, delta)
      },
      onCompleted: (usage) => {
        updateMessage(targetConversationId, assistant.id, {
          status: 'complete',
          usage: usage
            ? { ...usage, durationMs: Date.now() - startedAt }
            : undefined,
        })
        useStreamingStore.getState().finish(targetConversationId, assistant.id)
        void loadConversation(targetConversationId)
        void loadConversations()
      },
      onFailed: (message) => {
        updateMessage(targetConversationId, assistant.id, {
          status: 'error',
          error: message,
        })
        useStreamingStore.getState().finish(targetConversationId, assistant.id)
        void loadConversation(targetConversationId)
        void loadConversations()
      },
      onCancelled: () => {
        updateMessage(targetConversationId, assistant.id, { status: 'stopped' })
        useStreamingStore.getState().finish(targetConversationId, assistant.id)
        void loadConversation(targetConversationId)
        void loadConversations()
      },
      onConnectionError: (message) => {
        setStreamNotice(message)
      },
    })
  }

  async function sendMessage(raw: string) {
    const text = raw.trim()
    if (!text) return

    if (!sendProvider) {
      setSendError('请先在设置中配置模型 Provider。')
      openSettings()
      return
    }
    if (isOtherStreaming) {
      setSendError('另一个会话正在生成回复，请先等待或停止该会话。')
      return
    }

    setSendError(null)
    setStreamNotice(null)
    let targetId = conversation?.id
    let createdNew = false

    try {
      if (!targetId) {
        targetId = await createConversation({
          modelId: selectedModelId,
          providerConfigId: provider?.id ?? null,
        })
        createdNew = true
      }

      const response = await messagesApi.send(targetId, {
        content: text,
        model_id: sendModelId,
        provider_config_id: sendProvider.id,
      })
      setInput('')
      stickToBottom.current = true

      // Use the POST response instead of re-fetching, so SSE replay cannot
      // duplicate content into an already-complete assistant message.
      addMessage(targetId, toChatMessage(response.user_message))
      const assistant = toChatMessage(response.assistant_message)
      addMessage(targetId, assistant)
      startAssistantStream(targetId, assistant, response.run_id)

      if (createdNew) {
        navigate(`/c/${targetId}`, { replace: true })
      }
    } catch (error) {
      if (createdNew && targetId) {
        void deleteConversation(targetId)
      }
      setSendError(messageOf(error))
    }
  }

  function handleStop() {
    const {
      conversationId: targetConversationId,
      messageId,
      runId,
    } = useStreamingStore.getState()

    closeStreamRef.current?.()
    closeStreamRef.current = null
    setStreamNotice(null)

    if (targetConversationId && messageId) {
      updateMessage(targetConversationId, messageId, { status: 'stopped' })
      useStreamingStore.getState().finish(targetConversationId, messageId)
    }

    if (runId) {
      void runsApi
        .cancel(runId)
        .then(() => {
          if (targetConversationId) {
            void loadConversation(targetConversationId)
          }
        })
        .catch(() => {
          if (targetConversationId) {
            void loadConversation(targetConversationId)
          }
        })
    }
  }

  async function retryMessage(assistantMessageId: string) {
    if (!conversation || !sendProvider || streamingConversationId) return
    setSendError(null)
    setStreamNotice(null)

    try {
      const response = await messagesApi.retry(conversation.id, assistantMessageId)
      const userMessage = toChatMessage(response.user_message)
      const assistant = toChatMessage(response.assistant_message)
      const currentMessages =
        useChatStore
          .getState()
          .conversations.find((item) => item.id === conversation.id)?.messages ?? []
      const userIndex = currentMessages.findIndex((message) => message.id === userMessage.id)
      const prefix = userIndex >= 0 ? currentMessages.slice(0, userIndex + 1) : [userMessage]
      replaceMessages(conversation.id, [...prefix, assistant])
      startAssistantStream(conversation.id, assistant, response.run_id)
    } catch (error) {
      setSendError(messageOf(error))
    }
  }

  function handleScroll() {
    const element = scrollRef.current
    if (element) {
      stickToBottom.current = isNearBottom(element)
    }
  }

  if (conversationId && !conversation && !isLoadingConversation) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center px-6 text-center">
        <div className="flex size-12 items-center justify-center rounded-2xl border border-border/60 bg-card/50 text-muted-foreground/60">
          <MessageSquareDashed className="size-5" />
        </div>
        <h2 className="mt-3 text-[14px] font-semibold">会话不存在或加载失败</h2>
        <p className="mt-1.5 max-w-sm text-[11.5px] leading-relaxed text-muted-foreground/65">
          它可能已被删除，或后端服务当前不可用。
        </p>
        <div className="mt-4 flex items-center gap-2">
          <Button
            size="sm"
            className="gap-1.5"
            onClick={async () => {
              try {
                const id = await createConversation({
                  modelId: selectedModelId,
                  providerConfigId: provider?.id ?? null,
                })
                navigate(`/c/${id}`, { replace: true })
              } catch {
                // Error is surfaced in the app shell.
              }
            }}
          >
            <Plus className="size-3.5" />
            新建会话
          </Button>
          <Button variant="ghost" size="sm" onClick={() => navigate('/')}>
            返回首页
          </Button>
        </div>
      </div>
    )
  }

  const hasMessages = messages.length > 0
  const composerDisabled = !sendProvider || isOtherStreaming
  const composerHint = !sendProvider
    ? '请先在设置中配置模型 Provider。'
    : isOtherStreaming
      ? '另一个会话正在生成回复，请先等待或停止。'
      : undefined

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div
        ref={scrollRef}
        onScroll={handleScroll}
        className="min-h-0 flex-1 overflow-y-auto overscroll-contain"
      >
        {isLoadingConversation ? (
          <div className="flex min-h-full items-center justify-center gap-2 text-[12px] text-muted-foreground/60">
            <Loader2 className="size-4 animate-spin" />
            正在加载会话…
          </div>
        ) : hasMessages ? (
          <div className="mx-auto w-full max-w-3xl px-4 pb-6 pt-6 sm:px-6">
            {messages.map((message) => (
              <MessageItem
                key={message.id}
                message={message}
                modelLabel={
                  message.role === 'assistant'
                    ? getModelOption(message.modelId ?? activeModelId, sendProvider).shortLabel
                    : undefined
                }
                isStreaming={isStreaming && message.id === streamingMessageId}
                onRetry={
                  message.role === 'assistant'
                    ? () => {
                        void retryMessage(message.id)
                      }
                    : undefined
                }
              />
            ))}
          </div>
        ) : (
          <EmptyState
            onPrompt={(prompt) => {
              void sendMessage(prompt)
            }}
            providerConfigured={Boolean(sendProvider)}
            onConfigure={openSettings}
          />
        )}
      </div>

      {sendError ? (
        <div className="mx-auto w-full max-w-3xl px-3 sm:px-6">
          <div className="flex items-start gap-2 rounded-lg border border-destructive/20 bg-destructive/5 px-3 py-2 text-[11px] leading-relaxed text-destructive">
            <AlertCircle className="mt-0.5 size-3.5 shrink-0" />
            <span className="min-w-0 flex-1">{sendError}</span>
          </div>
        </div>
      ) : null}

      {streamNotice ? (
        <div className="mx-auto w-full max-w-3xl px-3 sm:px-6">
          <div className="flex items-center gap-2 rounded-lg border border-border/60 bg-muted/40 px-3 py-1.5 text-[10.5px] text-muted-foreground">
            <Loader2 className="size-3 animate-spin" />
            {streamNotice}
          </div>
        </div>
      ) : null}

      <Composer
        value={input}
        onChange={setInput}
        onSubmit={() => {
          void sendMessage(input)
        }}
        onStop={handleStop}
        isStreaming={isStreaming}
        disabled={composerDisabled}
        disabledHint={composerHint}
        placeholder={
          hasMessages
            ? '继续追问，或让 Agent 展开某一步…'
            : `向 ${activeModel.shortLabel} 提问，或选择一个建议…`
        }
      />
    </div>
  )
}
