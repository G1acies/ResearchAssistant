import { create } from 'zustand'
import { workspacesApi } from '@/lib/api'
import type { WorkspaceInfo } from '@/types'

const ACTIVE_WORKSPACE_KEY = 'ra.activeWorkspaceId'

function storedWorkspaceId() {
  try {
    return window.localStorage.getItem(ACTIVE_WORKSPACE_KEY)
  } catch {
    return null
  }
}

interface WorkspaceState {
  openFilePath: string | null
  workspaces: WorkspaceInfo[]
  activeWorkspaceId: string | null
  loading: boolean
  requestOpenFile: (path: string) => void
  clearOpenFile: () => void
  loadWorkspaces: (preferredId?: string | null) => Promise<void>
  createWorkspace: (name: string) => Promise<WorkspaceInfo>
  renameWorkspace: (id: string, name: string) => Promise<WorkspaceInfo>
  deleteWorkspace: (id: string) => Promise<WorkspaceInfo | null>
  setActiveWorkspace: (id: string) => void
}

export const useWorkspaceStore = create<WorkspaceState>((set, get) => ({
  openFilePath: null,
  workspaces: [],
  activeWorkspaceId: storedWorkspaceId(),
  loading: false,

  requestOpenFile: (path) => set({ openFilePath: path }),
  clearOpenFile: () => set({ openFilePath: null }),

  loadWorkspaces: async (preferredId) => {
    set({ loading: true })
    try {
      const workspaces = await workspacesApi.list()
      const candidates = [
        preferredId,
        get().activeWorkspaceId,
        storedWorkspaceId(),
      ]
      const active =
        workspaces.find((workspace) =>
          candidates.includes(workspace.id),
        ) ??
        workspaces.find((workspace) => workspace.is_default) ??
        workspaces[0] ??
        null
      if (active) {
        try {
          window.localStorage.setItem(ACTIVE_WORKSPACE_KEY, active.id)
        } catch {
          // localStorage may be unavailable.
        }
      }
      set({
        workspaces,
        activeWorkspaceId: active?.id ?? null,
        loading: false,
      })
    } catch {
      set({ loading: false })
    }
  },

  createWorkspace: async (name) => {
    const workspace = await workspacesApi.create(name)
    set((state) => ({
      workspaces: [...state.workspaces, workspace],
      activeWorkspaceId: workspace.id,
    }))
    try {
      window.localStorage.setItem(ACTIVE_WORKSPACE_KEY, workspace.id)
    } catch {
      // localStorage may be unavailable.
    }
    return workspace
  },

  renameWorkspace: async (id, name) => {
    const updated = await workspacesApi.update(id, name)
    set((state) => ({
      workspaces: state.workspaces.map((workspace) =>
        workspace.id === id ? updated : workspace,
      ),
    }))
    return updated
  },

  deleteWorkspace: async (id) => {
    await workspacesApi.remove(id)
    const state = get()
    const remaining = state.workspaces.filter((workspace) => workspace.id !== id)
    const fallback =
      remaining.find((workspace) => workspace.is_default) ?? remaining[0] ?? null
    const nextActive =
      state.activeWorkspaceId === id
        ? (fallback?.id ?? null)
        : state.activeWorkspaceId
    set({ workspaces: remaining, activeWorkspaceId: nextActive })
    try {
      if (nextActive) {
        window.localStorage.setItem(ACTIVE_WORKSPACE_KEY, nextActive)
      } else {
        window.localStorage.removeItem(ACTIVE_WORKSPACE_KEY)
      }
    } catch {
      // localStorage may be unavailable.
    }
    return fallback
  },

  setActiveWorkspace: (id) => {
    set({ activeWorkspaceId: id })
    try {
      window.localStorage.setItem(ACTIVE_WORKSPACE_KEY, id)
    } catch {
      // localStorage may be unavailable.
    }
  },
}))
