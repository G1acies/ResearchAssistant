import { create } from 'zustand'
import { ApiError, conversationsApi, toConversation, toConversationDetail } from '@/lib/api'
import type { ChatMessage, Conversation } from '@/types'

interface ChatState {
  conversations: Conversation[]
  loaded: boolean
  loadingList: boolean
  loadingConversationId: string | null
  error: string | null
  loadConversations: () => Promise<void>
  loadConversation: (id: string) => Promise<Conversation | null>
  createConversation: (options?: {
    title?: string
    modelId?: string | null
    providerConfigId?: string | null
    workspaceId?: string | null
    useRag?: boolean
  }) => Promise<string>
  deleteConversation: (id: string) => Promise<void>
  renameConversation: (id: string, title: string) => Promise<void>
  setConversationPinned: (id: string, pinned: boolean) => Promise<void>
  setConversationUseRag: (id: string, useRag: boolean) => Promise<void>
  setConversationWorkspace: (id: string, workspaceId: string) => Promise<void>
  setConversationModel: (
    id: string,
    providerConfigId: string,
    modelId: string,
  ) => Promise<void>
  updateConversationModel: (id: string, modelId: string) => Promise<void>
  clearAllConversations: () => Promise<void>
  addMessage: (conversationId: string, message: ChatMessage) => void
  updateMessage: (
    conversationId: string,
    messageId: string,
    patch: Partial<ChatMessage>,
  ) => void
  appendMessageContent: (conversationId: string, messageId: string, chunk: string) => void
  replaceMessages: (conversationId: string, messages: ChatMessage[]) => void
  setError: (error: string | null) => void
  clearError: () => void
}

function sortConversations(conversations: Conversation[]) {
  return [...conversations].sort(
    (a, b) => Number(b.pinned) - Number(a.pinned) || b.updatedAt - a.updatedAt,
  )
}

function mapConversation(
  conversations: Conversation[],
  id: string,
  updater: (conversation: Conversation) => Conversation,
) {
  return conversations.map((conversation) =>
    conversation.id === id ? updater(conversation) : conversation,
  )
}

function errorMessage(error: unknown) {
  if (error instanceof ApiError) return error.message
  if (error instanceof Error) return error.message
  return '请求失败，请稍后重试。'
}

export const useChatStore = create<ChatState>((set, get) => ({
  conversations: [],
  loaded: false,
  loadingList: false,
  loadingConversationId: null,
  error: null,

  loadConversations: async () => {
    set({ loadingList: true })
    try {
      const summaries = await conversationsApi.list()
      set((state) => {
        const existing = new Map(
          state.conversations.map((conversation) => [conversation.id, conversation]),
        )
        const conversations = summaries.map((summary) =>
          toConversation(summary, existing.get(summary.id)?.messages ?? []),
        )
        return {
          conversations: sortConversations(conversations),
          loadingList: false,
          loaded: true,
          error: null,
        }
      })
    } catch (error) {
      set({ loadingList: false, loaded: true, error: errorMessage(error) })
    }
  },

  loadConversation: async (id) => {
    set({ loadingConversationId: id })
    try {
      const detail = await conversationsApi.get(id)
      const conversation = toConversationDetail(detail)
      set((state) => {
        const existing = state.conversations.find((item) => item.id === id)
        // Tool activity cards are streamed but not persisted in the message
        // row yet, so keep them when refreshing the conversation from the DB.
        const existingTools = new Map(
          (existing?.messages ?? [])
            .filter((message) => message.toolCalls?.length)
            .map((message) => [message.id, message.toolCalls!] as const),
        )
        const messages = conversation.messages.map((message) => {
          const toolCalls = existingTools.get(message.id)
          return toolCalls ? { ...message, toolCalls } : message
        })
        const nextConversation = { ...conversation, messages }
        const exists = state.conversations.some((item) => item.id === id)
        const conversations = exists
          ? state.conversations.map((item) =>
              item.id === id ? nextConversation : item,
            )
          : [nextConversation, ...state.conversations]
        return {
          conversations: sortConversations(conversations),
          loadingConversationId: null,
          error: null,
        }
      })
      return conversation
    } catch (error) {
      set({ loadingConversationId: null, error: errorMessage(error) })
      return null
    }
  },

  createConversation: async (options = {}) => {
    try {
      const summary = await conversationsApi.create({
        title: options.title,
        model_id: options.modelId ?? undefined,
        provider_config_id: options.providerConfigId ?? undefined,
        workspace_id: options.workspaceId ?? undefined,
        use_rag: options.useRag,
      })
      const conversation = toConversation(summary)
      set((state) => ({
        conversations: sortConversations([conversation, ...state.conversations]),
        error: null,
      }))
      return conversation.id
    } catch (error) {
      set({ error: errorMessage(error) })
      throw error
    }
  },

  deleteConversation: async (id) => {
    try {
      await conversationsApi.remove(id)
      set((state) => ({
        conversations: state.conversations.filter((item) => item.id !== id),
        error: null,
      }))
    } catch (error) {
      set({ error: errorMessage(error) })
      throw error
    }
  },

  renameConversation: async (id, title) => {
    const nextTitle = title.trim()
    if (!nextTitle) return
    try {
      const summary = await conversationsApi.update(id, { title: nextTitle })
      set((state) => ({
        conversations: sortConversations(
          mapConversation(state.conversations, id, (conversation) => ({
            ...conversation,
            title: summary.title,
            updatedAt: Date.parse(summary.updated_at),
          })),
        ),
        error: null,
      }))
    } catch (error) {
      set({ error: errorMessage(error) })
    }
  },

  setConversationPinned: async (id, pinned) => {
    try {
      const summary = await conversationsApi.update(id, { pinned })
      set((state) => ({
        conversations: sortConversations(
          mapConversation(state.conversations, id, (conversation) => ({
            ...conversation,
            pinned: summary.pinned,
          })),
        ),
        error: null,
      }))
    } catch (error) {
      set({ error: errorMessage(error) })
    }
  },

  setConversationUseRag: async (id, useRag) => {
    try {
      await conversationsApi.update(id, { use_rag: useRag })
      set((state) => ({
        conversations: mapConversation(state.conversations, id, (conversation) => ({
          ...conversation,
          useRag,
        })),
        error: null,
      }))
    } catch (error) {
      set({ error: errorMessage(error) })
    }
  },

  setConversationWorkspace: async (id, workspaceId) => {
    try {
      await conversationsApi.update(id, { workspace_id: workspaceId })
      set((state) => ({
        conversations: mapConversation(state.conversations, id, (conversation) => ({
          ...conversation,
          workspaceId,
        })),
        error: null,
      }))
    } catch (error) {
      set({ error: errorMessage(error) })
    }
  },

  setConversationModel: async (id, providerConfigId, modelId) => {
    try {
      const summary = await conversationsApi.update(id, {
        provider_config_id: providerConfigId,
        model_id: modelId,
      })
      set((state) => ({
        conversations: mapConversation(state.conversations, id, (conversation) => ({
          ...conversation,
          providerConfigId: summary.provider_config_id,
          modelId: summary.model_id,
          modelConfirmed: summary.model_confirmed,
        })),
        error: null,
      }))
    } catch (error) {
      set({ error: errorMessage(error) })
      throw error
    }
  },

  updateConversationModel: async (id, modelId) => {
    try {
      const summary = await conversationsApi.update(id, { model_id: modelId })
      set((state) => ({
        conversations: mapConversation(state.conversations, id, (conversation) => ({
          ...conversation,
          modelId,
          modelConfirmed: summary.model_confirmed,
        })),
        error: null,
      }))
    } catch (error) {
      set({ error: errorMessage(error) })
    }
  },

  clearAllConversations: async () => {
    const conversations = get().conversations
    try {
      await Promise.all(conversations.map((conversation) => conversationsApi.remove(conversation.id)))
      set({ conversations: [], error: null })
    } catch (error) {
      set({ error: errorMessage(error) })
      await get().loadConversations()
    }
  },

  addMessage: (conversationId, message) => {
    set((state) => ({
      conversations: sortConversations(
        mapConversation(state.conversations, conversationId, (conversation) => ({
          ...conversation,
          messages: [...conversation.messages, message],
          messageCount: conversation.messages.length + 1,
          updatedAt: Date.now(),
        })),
      ),
    }))
  },

  updateMessage: (conversationId, messageId, patch) => {
    set((state) => ({
      conversations: mapConversation(state.conversations, conversationId, (conversation) => ({
        ...conversation,
        messages: conversation.messages.map((message) =>
          message.id === messageId ? { ...message, ...patch } : message,
        ),
      })),
    }))
  },

  appendMessageContent: (conversationId, messageId, chunk) => {
    if (!chunk) return
    set((state) => ({
      conversations: mapConversation(state.conversations, conversationId, (conversation) => ({
        ...conversation,
        messages: conversation.messages.map((message) =>
          message.id === messageId
            ? { ...message, content: message.content + chunk }
            : message,
        ),
      })),
    }))
  },

  replaceMessages: (conversationId, messages) => {
    set((state) => ({
      conversations: mapConversation(state.conversations, conversationId, (conversation) => ({
        ...conversation,
        messages,
        messageCount: messages.length,
      })),
    }))
  },

  setError: (error) => set({ error }),
  clearError: () => set({ error: null }),
}))
