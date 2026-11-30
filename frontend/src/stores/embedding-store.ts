import { create } from 'zustand'
import { ApiError, embeddingConfigsApi } from '@/lib/api'
import type {
  EmbeddingConfigDraft,
  EmbeddingConfigInfo,
  EmbeddingTestResult,
} from '@/types'

interface EmbeddingState {
  configs: EmbeddingConfigInfo[]
  loading: boolean
  loaded: boolean
  error: string | null
  loadConfigs: () => Promise<void>
  createConfig: (draft: EmbeddingConfigDraft) => Promise<EmbeddingConfigInfo>
  updateConfig: (
    id: string,
    draft: Partial<EmbeddingConfigDraft>,
  ) => Promise<EmbeddingConfigInfo>
  deleteConfig: (id: string) => Promise<void>
  testConfig: (id: string) => Promise<EmbeddingTestResult>
  clearError: () => void
}

function errorMessage(error: unknown) {
  if (error instanceof ApiError) return error.message
  if (error instanceof Error) return error.message
  return 'Embedding 配置请求失败，请稍后重试。'
}

export const useEmbeddingStore = create<EmbeddingState>((set, get) => ({
  configs: [],
  loading: false,
  loaded: false,
  error: null,

  loadConfigs: async () => {
    set({ loading: true })
    try {
      const configs = await embeddingConfigsApi.list()
      set({ configs, loading: false, loaded: true, error: null })
    } catch (error) {
      set({ loading: false, loaded: true, error: errorMessage(error) })
    }
  },

  createConfig: async (draft) => {
    try {
      const config = await embeddingConfigsApi.create(draft)
      await get().loadConfigs()
      return config
    } catch (error) {
      set({ error: errorMessage(error) })
      throw error
    }
  },

  updateConfig: async (id, draft) => {
    try {
      const config = await embeddingConfigsApi.update(id, draft)
      await get().loadConfigs()
      return config
    } catch (error) {
      set({ error: errorMessage(error) })
      throw error
    }
  },

  deleteConfig: async (id) => {
    try {
      await embeddingConfigsApi.remove(id)
      await get().loadConfigs()
    } catch (error) {
      set({ error: errorMessage(error) })
      throw error
    }
  },

  testConfig: async (id) => {
    try {
      return await embeddingConfigsApi.test(id)
    } catch (error) {
      set({ error: errorMessage(error) })
      throw error
    }
  },

  clearError: () => set({ error: null }),
}))

export function useDefaultEmbeddingConfig(): EmbeddingConfigInfo | null {
  return useEmbeddingStore(
    (state) => state.configs.find((config) => config.is_default) ?? state.configs[0] ?? null,
  )
}
