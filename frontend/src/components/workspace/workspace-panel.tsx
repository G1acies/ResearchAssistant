import { useMemo, useState } from 'react'
import {
  BookOpen,
  Brain,
  Check,
  CircleDashed,
  FileCode2,
  FlaskConical,
  PanelRight,
  PanelRightClose,
  Quote,
  ScrollText,
  Sparkles,
  TerminalSquare,
} from 'lucide-react'
import { useParams } from 'react-router-dom'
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

type WorkspaceTab = 'context' | 'logs' | 'files' | 'runs' | 'citations'

const TABS: Array<{ id: WorkspaceTab; label: string; icon: typeof Brain; phase?: string }> = [
  { id: 'context', label: '上下文', icon: Brain },
  { id: 'logs', label: '日志', icon: ScrollText },
  { id: 'files', label: '文件', icon: FileCode2, phase: '阶段三' },
  { id: 'runs', label: '运行', icon: TerminalSquare, phase: '阶段三' },
  { id: 'citations', label: '引用', icon: Quote, phase: '阶段二' },
]

const PHASES = [
  { id: 1, title: '应用骨架', detail: '多会话 · 流式 · 持久化', state: 'done' as const },
  {
    id: 2,
    title: '论文与 RAG',
    detail: 'PDF 上传 · 解析 · 检索 · 引用',
    state: 'current' as const,
  },
  { id: 3, title: '代码 Agent', detail: '工具 · 沙箱 · 实验', state: 'next' as const },
  { id: 4, title: '研究工作流', detail: '状态 · 暂停 · 记忆', state: 'next' as const },
]

const CONTEXT_ROWS = [
  { label: '论文库', value: '0 篇', phase: '阶段二', icon: BookOpen },
  { label: '知识库', value: '0 个集合', phase: '阶段二', icon: Brain },
  { label: '实验', value: '0 次', phase: '阶段三', icon: FlaskConical },
  { label: '引用', value: '0 条', phase: '阶段二', icon: Quote },
]

export function WorkspacePanel() {
  const { conversationId } = useParams()
  const [tab, setTab] = useState<WorkspaceTab>('context')

  const conversations = useChatStore((state) => state.conversations)
  const paperCount = usePaperStore((state) => state.papers.length)
  const provider = useCurrentProvider()
  const selectedModelId = useSettingsStore((state) => state.selectedModelId)
  const setWorkspaceOpen = useSettingsStore((state) => state.setWorkspaceOpen)
  const openSettings = useUiStore((state) => state.openSettings)

  const conversation = conversations.find((item) => item.id === conversationId)
  const model = getModelOption(conversation?.modelId ?? selectedModelId, provider)

  const citationCount = useMemo(() => {
    const messages = conversation?.messages ?? []
    const withCitations = [...messages]
      .reverse()
      .find((message) => message.role === 'assistant' && message.citations?.length)
    return withCitations?.citations?.length ?? 0
  }, [conversation])

  const contextRows = CONTEXT_ROWS.map((row) => ({
    ...row,
    value:
      row.label === '论文库'
        ? `${paperCount} 篇`
        : row.label === '引用'
          ? `${citationCount} 条`
          : row.value,
  }))

  const stats = useMemo(() => {
    const messages = conversation?.messages ?? []
    const userMessages = messages.filter((message) => message.role === 'user')
    const assistantMessages = messages.filter((message) => message.role === 'assistant')
    const tokens = messages.reduce((sum, message) => sum + estimateTokens(message.content), 0)
    return {
      messages: messages.length,
      userMessages: userMessages.length,
      assistantMessages: assistantMessages.length,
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
          <Badge variant="outline" className="border-border/60 text-[9px] text-muted-foreground">
            阶段二
          </Badge>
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

      <div className="grid shrink-0 grid-cols-5 gap-1 border-b border-border/60 p-2">
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setTab(item.id)}
            className={cn(
              'relative flex flex-col items-center gap-1 rounded-lg px-1 py-1.5 text-[10px] transition-colors',
              tab === item.id
                ? 'bg-accent text-accent-foreground'
                : 'text-muted-foreground hover:bg-accent/40 hover:text-foreground',
            )}
          >
            <item.icon className="size-3.5" />
            {item.label}
            {item.phase ? (
              <span className="absolute right-1 top-0.5 size-1 rounded-full bg-foreground/30" />
            ) : null}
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
              <h3 className="text-[11px] font-semibold text-foreground/90">研究阶段</h3>
              <div className="mt-2.5 space-y-2">
                {PHASES.map((phase) => {
                  const isCurrent = phase.state === 'current'
                  const isDone = phase.state === 'done'
                  return (
                    <div key={phase.id} className="flex items-start gap-2.5">
                      <div
                        className={cn(
                          'mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full border text-[9px] font-semibold',
                          isCurrent
                            ? 'border-primary/40 bg-primary/15 text-primary'
                            : isDone
                              ? 'border-border/70 bg-muted/60 text-foreground/55'
                              : 'border-border/70 text-muted-foreground/50',
                        )}
                      >
                        {isCurrent || isDone ? (
                          <Check className="size-3" />
                        ) : (
                          <CircleDashed className="size-3" />
                        )}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div
                          className={cn(
                            'text-[11px] font-medium',
                            isCurrent
                              ? 'text-foreground'
                              : isDone
                                ? 'text-foreground/70'
                                : 'text-muted-foreground/70',
                          )}
                        >
                          {phase.title}
                        </div>
                        <div className="text-[9.5px] text-muted-foreground/50">{phase.detail}</div>
                      </div>
                      {isCurrent ? (
                        <Badge variant="default" className="text-[9px]">
                          进行中
                        </Badge>
                      ) : isDone ? (
                        <Badge
                          variant="outline"
                          className="border-border/50 text-[9px] text-muted-foreground/50"
                        >
                          已完成
                        </Badge>
                      ) : null}
                    </div>
                  )
                })}
              </div>
            </section>

            <section className="rounded-xl border border-border/60 bg-card/40 p-3">
              <div className="flex items-center justify-between">
                <h3 className="text-[11px] font-semibold text-foreground/90">研究上下文</h3>
                <span className="text-[9.5px] text-muted-foreground/50">阶段二起启用</span>
              </div>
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
                    <Badge
                      variant="outline"
                      className="border-border/50 px-1.5 py-0 text-[8.5px] text-muted-foreground/45"
                    >
                      {row.phase}
                    </Badge>
                  </div>
                ))}
              </div>
            </section>

            <section className="rounded-xl border border-border/60 bg-card/40 p-3">
              <div className="flex items-center gap-2">
                <Sparkles className="size-3.5 text-foreground/70" />
                <h3 className="text-[11px] font-semibold">后端已接入</h3>
              </div>
              <p className="mt-1.5 text-[10.5px] leading-relaxed text-muted-foreground/75">
                消息保存到 PostgreSQL，回复由你配置的 Provider 通过 SSE 流式返回。论文 PDF
                保存在本地文件系统；解析与检索已接入，工具执行将在后续步骤接入。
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
          <WorkspacePlaceholder tab={tab} />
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

function WorkspacePlaceholder({
  tab,
}: {
  tab: Exclude<WorkspaceTab, 'context' | 'logs'>
}) {
  const config = {
    files: {
      icon: FileCode2,
      title: '文件工作区',
      detail: '阶段三启用：文件树、Monaco 编辑器、Git Diff 与回滚。',
      phase: '阶段三',
    },
    runs: {
      icon: TerminalSquare,
      title: '运行与实验',
      detail: '阶段三启用：终端、执行日志、指标解析与 ECharts 图表。',
      phase: '阶段三',
    },
    citations: {
      icon: Quote,
      title: '引用与来源',
      detail: '阶段二启用：论文页码、原文片段与可点击引用。',
      phase: '阶段二',
    },
  }[tab]

  return (
    <div className="flex h-full min-h-[420px] flex-col items-center justify-center px-8 text-center">
      <div className="flex size-12 items-center justify-center rounded-2xl border border-border/60 bg-card/50 text-muted-foreground/60">
        <config.icon className="size-5" />
      </div>
      <h3 className="mt-3 text-[13px] font-semibold">{config.title}</h3>
      <p className="mt-1.5 max-w-[240px] text-[11px] leading-relaxed text-muted-foreground/65">
        {config.detail}
      </p>
      <Badge variant="outline" className="mt-3 border-border/60 text-[9px]">
        {config.phase}
      </Badge>
    </div>
  )
}
