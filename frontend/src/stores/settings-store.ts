import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import { ApiError, providersApi } from '@/lib/api'
import { createDebouncedStorage } from '@/lib/storage'
import { DEFAULT_MODEL_ID } from '@/lib/models'
import type {
  ProviderDraft,
  ProviderInfo,
  ProviderTestResult,
  Theme,
} from '@/types'

interface SettingsState {
  providers: ProviderInfo[]
  providersLoaded: boolean
  providersLoading: boolean
  providerError: string | null
  selectedProviderId: string | null
  selectedModelId: string
  theme: Theme
  workspaceOpen: boolean
  loadProviders: () => Promise<void>
  setSelectedProviderId: (id: string | null) => void
  setSelectedModelId: (id: string) => void
  setTheme: (theme: Theme) => void
  toggleWorkspace: () => void
  setWorkspaceOpen: (open: boolean) => void
  createProvider: (draft: ProviderDraft) => Promise<ProviderInfo>
  updateProvider: (id: string, draft: Partial<ProviderDraft>) => Promise<ProviderInfo>
  deleteProvider: (id: string) => Promise<void>
  testProvider: (id: string) => Promise<ProviderTestResult>
  clearProviderError: () => void
}

function errorMessage(error: unknown) {
  if (error instanceof ApiError) return error.message
  if (error instanceof Error) return error.message
  return 'Provider 请求失败，请稍后重试。'
}

function chooseProvider(providers: ProviderInfo[], currentId: string | null) {
  return (
    providers.find((provider) => provider.id === currentId) ??
    providers.find((provider) => provider.is_default) ??
    providers[0] ??
    null
  )
}

export const useSettingsStore = create<SettingsState>()(
  persist(
    (set, get) => ({
      providers: [],
      providersLoaded: false,
      providersLoading: false,
      providerError: null,
      selectedProviderId: null,
      selectedModelId: DEFAULT_MODEL_ID,
      theme: 'light',
      workspaceOpen: true,

      loadProviders: async () => {
        set({ providersLoading: true })
        try {
          const providers = await providersApi.list()
          const previousSelectedId = get().selectedProviderId
          const selected = chooseProvider(providers, previousSelectedId)
          const keepModel = providers.some(
            (provider) => provider.id === previousSelectedId,
          )
          set({
            providers,
            providersLoading: false,
            providersLoaded: true,
            providerError: null,
            selectedProviderId: selected?.id ?? null,
            selectedModelId: keepModel
              ? get().selectedModelId
              : (selected?.model ?? get().selectedModelId),
          })
        } catch (error) {
          set({
            providersLoading: false,
            providersLoaded: true,
            providerError: errorMessage(error),
          })
        }
      },

      setSelectedProviderId: (id) => {
        const provider = get().providers.find((item) => item.id === id)
        set({
          selectedProviderId: id,
          selectedModelId: provider?.model ?? get().selectedModelId,
        })
      },

      setSelectedModelId: (selectedModelId) => set({ selectedModelId }),

      setTheme: (theme) => set({ theme }),

      toggleWorkspace: () => set((state) => ({ workspaceOpen: !state.workspaceOpen })),

      setWorkspaceOpen: (workspaceOpen) => set({ workspaceOpen }),

      createProvider: async (draft) => {
        try {
          const provider = await providersApi.create({
            name: draft.name.trim() || '我的 Provider',
            protocol: draft.protocol,
            base_url: draft.baseUrl.trim(),
            api_key: draft.apiKey.trim(),
            model: draft.model.trim(),
            is_default: get().providers.length === 0,
          })
          set((state) => ({
            providers: [...state.providers, provider],
            selectedProviderId: provider.id,
            selectedModelId: provider.model,
            providerError: null,
          }))
          return provider
        } catch (error) {
          set({ providerError: errorMessage(error) })
          throw error
        }
      },

      updateProvider: async (id, draft) => {
        try {
          const payload: Parameters<typeof providersApi.update>[1] = {}
          if (draft.name !== undefined) payload.name = draft.name.trim()
          if (draft.protocol !== undefined) payload.protocol = draft.protocol
          if (draft.baseUrl !== undefined) payload.base_url = draft.baseUrl.trim()
          if (draft.model !== undefined) payload.model = draft.model.trim()
          if (draft.apiKey?.trim()) payload.api_key = draft.apiKey.trim()

          const provider = await providersApi.update(id, payload)
          set((state) => ({
            providers: state.providers.map((item) => (item.id === id ? provider : item)),
            selectedProviderId:
              state.selectedProviderId === id ? provider.id : state.selectedProviderId,
            selectedModelId:
              state.selectedProviderId === id ? provider.model : state.selectedModelId,
            providerError: null,
          }))
          return provider
        } catch (error) {
          set({ providerError: errorMessage(error) })
          throw error
        }
      },

      deleteProvider: async (id) => {
        try {
          await providersApi.remove(id)
          set((state) => {
            const providers = state.providers.filter((provider) => provider.id !== id)
            const selected =
              state.selectedProviderId === id
                ? chooseProvider(providers, null)
                : chooseProvider(providers, state.selectedProviderId)
            return {
              providers,
              selectedProviderId: selected?.id ?? null,
              selectedModelId:
                state.selectedProviderId === id
                  ? (selected?.model ?? state.selectedModelId)
                  : state.selectedModelId,
              providerError: null,
            }
          })
        } catch (error) {
          set({ providerError: errorMessage(error) })
          throw error
        }
      },

      testProvider: async (id) => {
        try {
          const result = await providersApi.test(id)
          return result
        } catch (error) {
          set({ providerError: errorMessage(error) })
          throw error
        }
      },

      clearProviderError: () => set({ providerError: null }),
    }),
    {
      name: 'ra-settings-store',
      version: 2,
      storage: createDebouncedStorage(),
      partialize: (state) => ({
        selectedProviderId: state.selectedProviderId,
        selectedModelId: state.selectedModelId,
        theme: state.theme,
        workspaceOpen: state.workspaceOpen,
      }),
    },
  ),
)

export function useCurrentProvider(): ProviderInfo | null {
  return useSettingsStore(
    (state) =>
      state.providers.find((provider) => provider.id === state.selectedProviderId) ??
      state.providers.find((provider) => provider.is_default) ??
      state.providers[0] ??
      null,
  )
}
