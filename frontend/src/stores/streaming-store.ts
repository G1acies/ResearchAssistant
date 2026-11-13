import { create } from 'zustand'

interface StreamingState {
  conversationId: string | null
  messageId: string | null
  runId: string | null
  startedAt: number | null
  start: (conversationId: string, messageId: string, runId: string) => void
  finish: (conversationId: string, messageId: string) => void
}

export const useStreamingStore = create<StreamingState>((set) => ({
  conversationId: null,
  messageId: null,
  runId: null,
  startedAt: null,

  start: (conversationId, messageId, runId) =>
    set({ conversationId, messageId, runId, startedAt: Date.now() }),

  finish: (conversationId, messageId) =>
    set((state) =>
      state.conversationId === conversationId && state.messageId === messageId
        ? { conversationId: null, messageId: null, runId: null, startedAt: null }
        : state,
    ),
}))
