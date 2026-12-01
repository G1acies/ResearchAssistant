import { create } from 'zustand'

interface WorkspaceState {
  openFilePath: string | null
  requestOpenFile: (path: string) => void
  clearOpenFile: () => void
}

export const useWorkspaceStore = create<WorkspaceState>((set) => ({
  openFilePath: null,
  requestOpenFile: (path) => set({ openFilePath: path }),
  clearOpenFile: () => set({ openFilePath: null }),
}))
