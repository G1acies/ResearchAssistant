import { lazy, Suspense, useEffect } from 'react'
import { AlertCircle, X } from 'lucide-react'
import { Outlet, useLocation } from 'react-router-dom'
import { Header } from '@/components/layout/header'
import { Sidebar } from '@/components/layout/sidebar'
import { WorkspacePanel } from '@/components/workspace/workspace-panel'
import { Button } from '@/components/ui/button'
import { TooltipProvider } from '@/components/ui/tooltip'
import { useChatStore } from '@/stores/chat-store'
import { usePaperStore } from '@/stores/paper-store'
import { useSettingsStore } from '@/stores/settings-store'
import { useUiStore } from '@/stores/ui-store'
import { useWorkspaceStore } from '@/stores/workspace-store'

const SettingsDialog = lazy(() =>
  import('@/components/settings/settings-dialog').then((module) => ({
    default: module.SettingsDialog,
  })),
)

export function AppShell() {
  const location = useLocation()
  const isPapers = location.pathname.startsWith('/papers')
  const theme = useSettingsStore((state) => state.theme)
  const workspaceOpen = useSettingsStore((state) => state.workspaceOpen)
  const sidebarOpen = useUiStore((state) => state.sidebarOpen)
  const setSidebarOpen = useUiStore((state) => state.setSidebarOpen)
  const openSettings = useUiStore((state) => state.openSettings)

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark')
  }, [theme])

  const loadProviders = useSettingsStore((state) => state.loadProviders)
  const loadConversations = useChatStore((state) => state.loadConversations)
  const loadPapers = usePaperStore((state) => state.loadPapers)
  const loadWorkspaces = useWorkspaceStore((state) => state.loadWorkspaces)
  const chatError = useChatStore((state) => state.error)
  const providerError = useSettingsStore((state) => state.providerError)
  const clearChatError = useChatStore((state) => state.clearError)
  const clearProviderError = useSettingsStore((state) => state.clearProviderError)

  useEffect(() => {
    void loadProviders()
    void loadConversations()
    void loadPapers()
    void loadWorkspaces()
  }, [loadProviders, loadConversations, loadPapers, loadWorkspaces])

  const error = chatError ?? providerError
  const clearError = chatError ? clearChatError : clearProviderError

  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key === ',') {
        event.preventDefault()
        openSettings()
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [openSettings])

  return (
    <TooltipProvider delayDuration={250}>
      <div className="app-background flex h-dvh flex-col overflow-hidden">
        <Header />
        {error ? (
          <div className="flex shrink-0 items-center gap-2 border-b border-border/60 bg-destructive/5 px-4 py-2 text-[11px] text-destructive">
            <AlertCircle className="size-3.5 shrink-0" />
            <span className="min-w-0 flex-1 truncate">{error}</span>
            <Button
              variant="ghost"
              size="icon-sm"
              className="size-6 text-destructive hover:bg-destructive/10"
              onClick={clearError}
              aria-label="关闭错误提示"
            >
              <X className="size-3.5" />
            </Button>
          </div>
        ) : null}
        <div className="relative flex min-h-0 flex-1">
          {sidebarOpen ? (
            <button
              type="button"
              aria-label="关闭侧边栏"
              className="fixed inset-x-0 bottom-0 top-14 z-30 bg-black/55 backdrop-blur-sm lg:hidden"
              onClick={() => setSidebarOpen(false)}
            />
          ) : null}
          <Sidebar />
          <main className="relative flex min-h-0 min-w-0 flex-1 flex-col">
            <Outlet />
          </main>
          {workspaceOpen && !isPapers ? <WorkspacePanel /> : null}
        </div>
        <Suspense fallback={null}>
          <SettingsDialog />
        </Suspense>
      </div>
    </TooltipProvider>
  )
}
