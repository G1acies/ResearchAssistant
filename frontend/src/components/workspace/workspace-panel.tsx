import { useEffect, useMemo, useState } from 'react'
import {
  BookOpen,
  Brain,
  FileCode2,
  PanelRight,
  PanelRightClose,
  Quote,
  ScrollText,
  Sparkles,
} from 'lucide-react'
import { useParams } from 'react-router-dom'
import { CodePanel } from '@/components/workspace/code-panel'
import { LogsPanel } from '@/components/workspace/logs-panel'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ScrollArea } from '@/components/ui/scroll-area'
import { getModelOption } from '@/lib/models'
import {
  cn,
  estimateTokens,
  formatCompactNumber,
  formatDateTime,
  truncate,
} from '@/lib/utils'
import { useChatStore } from '@/stores/chat-store'
import { usePaperStore } from '@/stores/paper-store'
import { useCurrentProvider, useSettingsStore } from '@/stores/settings-store'
import { useUiStore } from '@/stores/ui-store'
import { useWorkspaceStore } from '@/stores/workspace-store'

type WorkspaceTab = 'context' | 'logs' | 'files'

const TABS: Array<{ id: WorkspaceTab; label: string; icon: typeof Brain }> = [
  { id: 'context', label: '上下文', icon: Brain },
  { id: 'logs', label: '日志', icon: ScrollText },
  { id: 'files', label: '代码', icon: FileCode2 },
]

const CONTEXT_ROWS = [
  { label: '论文库', value: '0 篇', icon: BookOpen },
  { label: '引用', value: '0 条', icon: Quote },
]

export function WorkspacePanel() {
  const { conversationId } = useParams()
  const [tab, setTab] = useState<WorkspaceTab>('context')
  const openFilePath = useWorkspaceStore((state) => state.openFilePath)
  const activeWorkspaceId = useWorkspaceStore((state) => state.activeWorkspaceId)
  const setActiveWorkspace = useWorkspaceStore((state) => state.setActiveWorkspace)

  useEffect(() => {
    if (openFilePath) setTab('files')
  }, [openFilePath])

  const conversations = useChatStore((state) => state.conversations)
  const setConversationWorkspace = useChatStore(
    (state) => state.setConversationWorkspace,
  )
  const paperCount = usePaperStore((state) => state.papers.length)
  const provider = useCurrentProvider()
  const selectedModelId = useSettingsStore((state) => state.selectedModelId)
  const setWorkspaceOpen = useSettingsStore((state) => state.setWorkspaceOpen)
  const openSettings = useUiStore((state) => state.openSettings)

  const conversation = conversations.find((item) => item.id === conversationId)
  const model = getModelOption(conversation?.modelId ?? selectedModelId, provider)
  const currentWorkspaceId = conversation?.workspaceId ?? activeWorkspaceId

  async function handleWorkspaceChange(workspaceId: string) {
    setActiveWorkspace(workspaceId)
    if (conversation) {
      await setConversationWorkspace(conversation.id, workspaceId)
    }
  }

  const citationCount = useMemo(() => {
    const messages = conversation?.messages ?? []
    const withCitations = [...messages]
      .reverse()
      .find((message) => message.role === 'assistant' && message.citations?.length)
    return withCitations?.citations?.length ?? 0
  }, [conversation])

  const contextRows = CONTEXT_ROWS.map((row) => ({
    ...row,
    value: row.label === '论文库' ? `${paperCount} 篇` : `${citationCount} 条`,
  }))

  const stats = useMemo(() => {
    const messages = conversation?.messages ?? []
    const userMessages = messages.filter((message) => message.role === 'user')
    const tokens = messages.reduce((sum, message) => sum + estimateTokens(message.content), 0)
    return {
      messages: messages.length,
      userMessages: userMessages.length,
      tokens,
      lastQuestion: userMessages.at(-1)?.content,
    }
  }, [conversation])

  return (
    <aside className="hidden w-[360px] shrink-0 flex-col border-l border-border/70 bg-sidebar/55 xl:flex">
      <div className="flex h-12 shrink-0 items-center gap-2 border-b border-border/60 px-4">
        <div className="flex min-w-0 flex-1 items-center gap-2">
          <PanelRight className="size-3.5 text-muted-foreground/60" />
          <span className="text-[12px] font-semibold">工作区</span>
        </div>
        <Button
          variant="ghost"
          size="icon-sm"
          className="size-7 text-muted-foreground"
          onClick={() => setWorkspaceOpen(false)}
          aria-label="收起工作区"
        >
          <PanelRightClose className="size-3.5" />
        </Button>
      </div>

      <div className="grid shrink-0 grid-cols-3 gap-1 border-b border-border/60 p-2">
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setTab(item.id)}
            className={cn(
              'flex flex-col items-center gap-1 rounded-lg px-1 py-1.5 text-[10px] transition-colors',
              tab === item.id
                ? 'bg-accent text-accent-foreground'
                : 'text-muted-foreground hover:bg-accent/40 hover:text-foreground',
            )}
          >
            <item.icon className="size-3.5" />
            {item.label}
          </button>
        ))}
      </div>

      <ScrollArea className="min-h-0 flex-1">
        {tab === 'context' ? (
          <div className="space-y-3 p-3">
            <section className="rounded-xl border border-border/60 bg-card/40 p-3">
              <div className="flex items-center justify-between">
                <h3 className="text-[11px] font-semibold text-foreground/90">当前会话</h3>
                {conversation ? (
                  <Badge variant="success" className="text-[9px]">
                    已保存
                  </Badge>
                ) : (
                  <Badge variant="muted" className="text-[9px]">
                    未选择
                  </Badge>
                )}
              </div>
              <div className="mt-2.5 flex items-center gap-2 rounded-lg bg-background/40 px-2.5 py-2">
                <div className="flex size-7 items-center justify-center rounded-lg bg-primary/10 text-primary">
                  <Sparkles className="size-3.5" />
                </div>
                <div className="min-w-0">
                  <div className="truncate text-[11px] font-medium">{model.label}</div>
                  <div className="truncate text-[10px] text-muted-foreground">
                    {model.provider} · {Math.round(model.contextWindow / 1000)}K
                  </div>
                </div>
              </div>

              <dl className="mt-3 grid grid-cols-3 gap-2">
                <Stat label="消息" value={String(stats.messages)} />
                <Stat label="问题" value={String(stats.userMessages)} />
                <Stat label="Tokens" value={formatCompactNumber(stats.tokens)} />
              </dl>

              {stats.lastQuestion ? (
                <div className="mt-3 rounded-lg border border-border/50 bg-background/30 px-2.5 py-2">
                  <div className="text-[9px] font-medium uppercase tracking-wider text-muted-foreground/55">
                    最近问题
                  </div>
                  <p className="mt-1 line-clamp-2 text-[11px] leading-relaxed text-foreground/75">
                    {truncate(stats.lastQuestion, 90)}
                  </p>
                </div>
              ) : null}

              {conversation ? (
                <div className="mt-2 text-[9.5px] text-muted-foreground/50">
                  创建于 {formatDateTime(conversation.createdAt)}
                </div>
              ) : null}
            </section>

            <section className="rounded-xl border border-border/60 bg-card/40 p-3">
              <h3 className="text-[11px] font-semibold text-foreground/90">研究上下文</h3>
              <div className="mt-2 space-y-1">
                {contextRows.map((row) => (
                  <div
                    key={row.label}
                    className="flex items-center gap-2 rounded-lg px-1.5 py-1.5 text-[11px]"
                  >
                    <row.icon className="size-3.5 text-muted-foreground/55" />
                    <span className="text-muted-foreground/80">{row.label}</span>
                    <span className="ml-auto tabular-nums text-muted-foreground/55">
                      {row.value}
                    </span>
                  </div>
                ))}
              </div>
            </section>

            <section className="rounded-xl border border-border/60 bg-card/40 p-3">
              <div className="flex items-center gap-2">
                <Sparkles className="size-3.5 text-foreground/70" />
                <h3 className="text-[11px] font-semibold">本地数据</h3>
              </div>
              <p className="mt-1.5 text-[10.5px] leading-relaxed text-muted-foreground/75">
                消息保存到 PostgreSQL，回复由你配置的 Provider 通过 SSE 流式返回。论文
                PDF、解析结果与代码工作区保存在本地文件系统。
              </p>
              <Button
                variant="outline"
                size="sm"
                className="mt-2.5 h-7 w-full border-border/60 text-[10.5px] text-foreground/75 hover:bg-accent"
                onClick={openSettings}
              >
                管理模型 Provider
              </Button>
            </section>
          </div>
        ) : tab === 'logs' ? (
          <LogsPanel conversationId={conversationId} />
        ) : (
          <CodePanel
            initialPath={openFilePath}
            workspaceId={currentWorkspaceId}
            onWorkspaceChange={handleWorkspaceChange}
          />
        )}
      </ScrollArea>
    </aside>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-border/50 bg-background/30 px-2 py-1.5">
      <dt className="text-[9px] text-muted-foreground/55">{label}</dt>
      <dd className="mt-0.5 text-[13px] font-semibold tabular-nums">{value}</dd>
    </div>
  )
}
