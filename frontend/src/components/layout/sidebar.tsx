import { useMemo, useState } from 'react'
import {
  Check,
  ChevronDown,
  FolderKanban,
  Library,
  Plus,
  Search,
  Settings2,
  Sparkles,
} from 'lucide-react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import { ConversationList } from '@/features/conversations/conversation-list'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { cn } from '@/lib/utils'
import { useChatStore } from '@/stores/chat-store'
import { usePaperStore } from '@/stores/paper-store'
import { useCurrentProvider, useSettingsStore } from '@/stores/settings-store'
import { useUiStore } from '@/stores/ui-store'
import { useWorkspaceStore } from '@/stores/workspace-store'

const RESOURCES: Array<{
  label: string
  icon: typeof Library
  to: string
}> = [{ label: '论文库', icon: Library, to: '/papers' }]

export function Sidebar() {
  const navigate = useNavigate()
  const location = useLocation()
  const { conversationId } = useParams()
  const [query, setQuery] = useState('')

  const conversations = useChatStore((state) => state.conversations)
  const loadingList = useChatStore((state) => state.loadingList)
  const createConversation = useChatStore((state) => state.createConversation)
  const deleteConversation = useChatStore((state) => state.deleteConversation)
  const renameConversation = useChatStore((state) => state.renameConversation)
  const setConversationPinned = useChatStore((state) => state.setConversationPinned)
  const setConversationWorkspace = useChatStore(
    (state) => state.setConversationWorkspace,
  )
  const papers = usePaperStore((state) => state.papers)
  const papersActive = location.pathname.startsWith('/papers')

  const workspaces = useWorkspaceStore((state) => state.workspaces)
  const activeWorkspaceId = useWorkspaceStore((state) => state.activeWorkspaceId)
  const setActiveWorkspace = useWorkspaceStore((state) => state.setActiveWorkspace)
  const createWorkspace = useWorkspaceStore((state) => state.createWorkspace)
  const activeWorkspace = workspaces.find(
    (workspace) => workspace.id === activeWorkspaceId,
  )
  const activeWorkspacePath = activeWorkspace
    ? (activeWorkspace.display_path ??
      `./data/workspace/${activeWorkspace.id}`)
    : './data'

  const provider = useCurrentProvider()
  const selectedModelId = useSettingsStore((state) => state.selectedModelId)
  const selectedProviderId = useSettingsStore((state) => state.selectedProviderId)

  const sidebarOpen = useUiStore((state) => state.sidebarOpen)
  const setSidebarOpen = useUiStore((state) => state.setSidebarOpen)
  const openSettings = useUiStore((state) => state.openSettings)

  const filtered = useMemo(() => {
    const normalized = query.trim().toLowerCase()
    if (!normalized) return conversations
    return conversations.filter((conversation) => {
      if (conversation.title.toLowerCase().includes(normalized)) return true
      return conversation.messages.some((message) =>
        message.content.toLowerCase().includes(normalized),
      )
    })
  }, [conversations, query])

  async function handleNewConversation() {
    setQuery('')
    try {
      const id = await createConversation({
        modelId: selectedModelId,
        providerConfigId: selectedProviderId,
        workspaceId: activeWorkspaceId,
      })
      navigate(`/c/${id}`)
      setSidebarOpen(false)
    } catch {
      // The store surfaces the error in the app shell.
    }
  }

  function handleSwitchWorkspace(workspaceId: string) {
    if (!workspaceId || workspaceId === activeWorkspaceId) return
    setActiveWorkspace(workspaceId)
    if (conversationId) {
      void setConversationWorkspace(conversationId, workspaceId)
    }
  }

  async function handleCreateWorkspace() {
    const name = window.prompt('新建工作区名称', '新工作区')
    const cleaned = name?.trim()
    if (!cleaned) return
    try {
      const workspace = await createWorkspace(cleaned)
      handleSwitchWorkspace(workspace.id)
    } catch {
      // The store surfaces the error in the app shell.
    }
  }

  function handleSelect(id: string) {
    navigate(`/c/${id}`)
    setSidebarOpen(false)
  }

  async function handleDelete(id: string) {
    try {
      await deleteConversation(id)
      if (id === conversationId) navigate('/')
    } catch {
      // The store surfaces the error in the app shell.
    }
  }

  return (
    <aside
      className={cn(
        'fixed bottom-0 left-0 top-14 z-40 flex w-[280px] shrink-0 flex-col border-r border-border/70 bg-sidebar/95 backdrop-blur-xl transition-transform duration-200 ease-out',
        'lg:static lg:top-0 lg:z-auto lg:translate-x-0',
        sidebarOpen ? 'translate-x-0' : '-translate-x-full',
      )}
    >
      <div className="space-y-3 p-3 pb-2">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              className="flex w-full items-center gap-2.5 rounded-xl border border-border/60 bg-card/40 px-2.5 py-2 text-left transition-colors hover:border-border hover:bg-card/70"
            >
              <div className="flex size-8 items-center justify-center rounded-lg bg-primary/10 text-primary">
                <FolderKanban className="size-4" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="truncate text-[12px] font-semibold">
                  {activeWorkspace?.name ?? '工作区'}
                </div>
                <div
                  className="mt-0.5 whitespace-normal break-all font-mono text-[8.5px] leading-relaxed text-muted-foreground"
                  title={activeWorkspace?.root ?? activeWorkspacePath}
                >
                  {activeWorkspacePath}
                </div>
              </div>
              <ChevronDown className="size-3.5 text-muted-foreground/60" />
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start" className="w-[252px]">
            <DropdownMenuLabel>代码工作区</DropdownMenuLabel>
            {workspaces.map((workspace) => (
              <DropdownMenuItem
                key={workspace.id}
                onSelect={() => handleSwitchWorkspace(workspace.id)}
                className="gap-2"
              >
                <FolderKanban className="size-3.5 text-muted-foreground/60" />
                <span className="min-w-0 flex-1 truncate text-[12px]">
                  {workspace.name}
                </span>
                {workspace.is_default ? (
                  <span className="text-[9px] text-muted-foreground/45">默认</span>
                ) : null}
                {workspace.id === activeWorkspaceId ? (
                  <Check className="size-3.5 text-foreground/70" />
                ) : null}
              </DropdownMenuItem>
            ))}
            <DropdownMenuSeparator />
            <DropdownMenuItem
              onSelect={() => void handleCreateWorkspace()}
              className="gap-2"
            >
              <Plus className="size-3.5 text-muted-foreground/60" />
              <span className="text-[12px]">新建工作区</span>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>

        <Button className="w-full justify-start gap-2" onClick={handleNewConversation}>
          <Plus className="size-4" />
          新建会话
          <span className="ml-auto hidden rounded border border-primary-foreground/20 bg-primary-foreground/10 px-1.5 py-0.5 text-[9px] font-medium tracking-wide opacity-80 sm:inline">
            N
          </span>
        </Button>

        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground/60" />
          <Input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="搜索会话与消息…"
            className="h-8 border-border/60 bg-background/40 pl-8 text-[12px]"
            aria-label="搜索会话"
          />
        </div>
      </div>

      <ScrollArea className="min-h-0 flex-1">
        <div className="px-3 pb-1">
          <div className="flex items-center justify-between px-1 pb-1.5 pt-1">
            <span className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground/55">
              工作区资源
            </span>
          </div>
          <div className="space-y-0.5">
            {RESOURCES.map((resource) => (
              <button
                key={resource.label}
                type="button"
                onClick={() => {
                  navigate(resource.to)
                  setSidebarOpen(false)
                }}
                className={cn(
                  'flex w-full items-center gap-2.5 rounded-lg px-2 py-1.5 text-left text-[12px] transition-colors',
                  papersActive && resource.to === '/papers'
                    ? 'bg-accent text-foreground'
                    : 'text-muted-foreground/75 hover:bg-accent/40 hover:text-foreground',
                )}
              >
                <resource.icon className="size-3.5" />
                <span>{resource.label}</span>
                <Badge
                  variant={papersActive && resource.to === '/papers' ? 'default' : 'outline'}
                  className="ml-auto px-1.5 py-0 text-[9px] tabular-nums"
                >
                  {papers.length}
                </Badge>
              </button>
            ))}
          </div>
        </div>

        <div className="mt-3 flex items-center justify-between px-4 pb-1">
          <span className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground/55">
            会话
          </span>
          <span className="text-[10px] tabular-nums text-muted-foreground/45">
            {filtered.length}
          </span>
        </div>

        {loadingList && conversations.length === 0 ? (
          <div className="mx-2 rounded-xl border border-dashed border-border/60 px-4 py-6 text-center text-[11px] text-muted-foreground">
            正在加载会话…
          </div>
        ) : query && filtered.length === 0 ? (
          <div className="mx-2 rounded-xl border border-dashed border-border/60 px-4 py-6 text-center text-[11px] text-muted-foreground">
            没有匹配的会话
          </div>
        ) : (
          <ConversationList
            conversations={filtered}
            activeId={conversationId}
            onSelect={handleSelect}
            onRename={renameConversation}
            onDelete={handleDelete}
            onTogglePin={(id) => {
              const conversation = conversations.find((item) => item.id === id)
              if (conversation) {
                void setConversationPinned(id, !conversation.pinned)
              }
            }}
          />
        )}
      </ScrollArea>

      <div className="border-t border-border/60 p-3">
        <div className="rounded-xl border border-border/60 bg-card/40 p-2.5">
          <div className="flex items-center gap-2">
            <span
              className={cn(
                'size-1.5 rounded-full',
                provider ? 'bg-foreground' : 'bg-muted-foreground',
              )}
            />
            <span className="text-[11px] font-medium">
              {provider ? 'Provider 已配置' : '未配置 Provider'}
            </span>
            <Sparkles className="ml-auto size-3 text-primary/70" />
          </div>
          <p className="mt-1 truncate text-[10px] text-muted-foreground/65">
            {provider
              ? `${provider.name} · ${provider.protocol === 'anthropic' ? 'Anthropic' : 'OpenAI 兼容'}`
              : '请先配置模型 Provider'}
          </p>
          <Button
            variant="outline"
            size="sm"
            className="mt-2 h-7 w-full text-[11px]"
            onClick={openSettings}
          >
            {provider ? '管理模型接入' : '配置 Provider'}
          </Button>
        </div>

        <Button
          variant="ghost"
          size="sm"
          className="mt-2 w-full justify-start gap-2 text-[11px] text-muted-foreground"
          onClick={openSettings}
        >
          <Settings2 className="size-3.5" />
          设置
          <span className="ml-auto text-[10px] text-muted-foreground/40">⌘,</span>
        </Button>
      </div>
    </aside>
  )
}
