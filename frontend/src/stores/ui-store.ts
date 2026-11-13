import { create } from 'zustand'

interface UiState {
  sidebarOpen: boolean
  settingsOpen: boolean
  setSidebarOpen: (open: boolean) => void
  toggleSidebar: () => void
  openSettings: () => void
  closeSettings: () => void
}

export const useUiStore = create<UiState>((set) => ({
  sidebarOpen: false,
  settingsOpen: false,
  setSidebarOpen: (sidebarOpen) => set({ sidebarOpen }),
  toggleSidebar: () => set((state) => ({ sidebarOpen: !state.sidebarOpen })),
  openSettings: () => set({ settingsOpen: true, sidebarOpen: false }),
  closeSettings: () => set({ settingsOpen: false }),
}))
