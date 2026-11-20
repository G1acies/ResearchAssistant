import { Menu, PanelRight, Settings2, Sparkles } from 'lucide-react'
import { useLocation, useParams } from 'react-router-dom'
import { ModelSelector } from '@/components/chat/model-selector'
import { Brand } from '@/components/layout/brand'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'
import { useChatStore } from '@/stores/chat-store'
import { usePaperStore } from '@/stores/paper-store'
import { useSettingsStore } from '@/stores/settings-store'
import { useUiStore } from '@/stores/ui-store'

export function Header() {
  const { conversationId } = useParams()
  const location = useLocation()
  const conversations = useChatStore((state) => state.conversations)
  const papers = usePaperStore((state) => state.papers)
  const workspaceOpen = useSettingsStore((state) => state.workspaceOpen)
  const toggleWorkspace = useSettingsStore((state) => state.toggleWorkspace)
  const toggleSidebar = useUiStore((state) => state.toggleSidebar)
  const openSettings = useUiStore((state) => state.openSettings)

  const conversation = conversations.find((item) => item.id === conversationId)
  const isPapers = location.pathname.startsWith('/papers')
  const paperId = isPapers ? location.pathname.split('/')[2] : undefined
  const paper = paperId ? papers.find((item) => item.id === paperId) : undefined
  const title = isPapers
    ? (paper?.title ?? (paperId ? '论文' : '论文库'))
    : (conversation?.title ?? '新对话')

  return (
    <header className="relative z-30 flex h-14 shrink-0 items-center gap-2 border-b border-border/70 bg-background/65 px-2.5 backdrop-blur-xl sm:gap-3 sm:px-4">
      <Button
        variant="ghost"
        size="icon-sm"
        className="lg:hidden"
        onClick={toggleSidebar}
        aria-label="打开侧边栏"
      >
        <Menu />
      </Button>

      <Brand className="hidden sm:flex" />
      <div className="flex size-8 items-center justify-center rounded-xl bg-foreground text-background sm:hidden">
        <Sparkles className="size-4" />
      </div>

      <div className="hidden h-5 w-px bg-border/80 sm:block" />

      <div className="flex min-w-0 flex-1 items-center gap-2 text-[12px] text-muted-foreground">
        <span className="hidden shrink-0 sm:inline">默认研究项目</span>
        <span className="hidden shrink-0 text-border sm:inline">/</span>
        <span className="truncate font-medium text-foreground/85">{title}</span>
      </div>

      <Badge
        variant="outline"
        className="hidden shrink-0 items-center gap-1 border-border/60 bg-muted/40 text-muted-foreground md:inline-flex"
      >
        <Sparkles className="size-3" />
        {isPapers ? '阶段二 · 论文库' : '阶段二 · 后端'}
      </Badge>

      {!isPapers ? <ModelSelector /> : null}

      {!isPapers ? (
        <Tooltip>
          <TooltipTrigger asChild>
            <Button
              variant="ghost"
              size="icon-sm"
              className={cn(
                'hidden text-muted-foreground xl:inline-flex',
                workspaceOpen && 'bg-accent/60 text-accent-foreground',
              )}
              onClick={toggleWorkspace}
              aria-label={workspaceOpen ? '收起工作区' : '展开工作区'}
            >
              <PanelRight />
            </Button>
          </TooltipTrigger>
          <TooltipContent>{workspaceOpen ? '收起工作区' : '展开工作区'}</TooltipContent>
        </Tooltip>
      ) : null}

      <Tooltip>
        <TooltipTrigger asChild>
          <Button
            variant="ghost"
            size="icon-sm"
            className="text-muted-foreground"
            onClick={openSettings}
            aria-label="设置"
          >
            <Settings2 />
          </Button>
        </TooltipTrigger>
        <TooltipContent>Provider 与外观设置</TooltipContent>
      </Tooltip>
    </header>
  )
}
