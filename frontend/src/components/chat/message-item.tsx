import { lazy, Suspense, useState } from 'react'
import { Check, Copy, RotateCcw, Sparkles, Trash2, UserRound } from 'lucide-react'
import { Link } from 'react-router-dom'
import { ToolActivityList } from '@/components/chat/tool-activity'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { formatClock, formatCompactNumber } from '@/lib/utils'
import type { ChatMessage } from '@/types'

const Markdown = lazy(() =>
  import('@/components/chat/markdown').then((module) => ({ default: module.Markdown })),
)

interface MessageItemProps {
  message: ChatMessage
  modelLabel?: string
  isStreaming: boolean
  onRetry?: () => void
  onDelete?: () => void
}

export function MessageItem({
  message,
  modelLabel,
  isStreaming,
  onRetry,
  onDelete,
}: MessageItemProps) {
  const [copied, setCopied] = useState(false)

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(message.content)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1500)
    } catch {
      // Clipboard permissions may be unavailable in some browsers.
    }
  }

  if (message.role === 'user') {
    return (
      <div className="animate-fade-in-up flex justify-end gap-2.5 pb-6">
        <div className="flex max-w-[86%] flex-col items-end">
          <div className="whitespace-pre-wrap rounded-2xl rounded-tr-md border border-border/50 bg-secondary/80 px-4 py-2.5 text-[13.5px] leading-relaxed text-secondary-foreground shadow-sm">
            {message.content}
          </div>
          <div className="mt-1 flex items-center gap-2 text-[10px] text-muted-foreground/45">
            <span>{formatClock(message.createdAt)}</span>
          </div>
        </div>
        <div className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-lg border border-border/60 bg-card/60 text-muted-foreground">
          <UserRound className="size-3.5" />
        </div>
      </div>
    )
  }

  const hasContent = message.content.trim().length > 0
  const content = isStreaming ? `${message.content} ▍` : message.content

  return (
    <div className="group animate-fade-in-up flex gap-3 pb-7">
      <div className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-lg bg-foreground text-background shadow-sm">
        <Sparkles className="size-3.5" strokeWidth={2.2} />
      </div>

      <div className="min-w-0 flex-1">
        <div className="mb-1.5 flex min-h-6 items-center gap-2">
          <span className="text-[12px] font-semibold text-foreground/90">ResearchAssistant</span>
          {modelLabel ? (
            <span className="text-[10px] text-muted-foreground/50">{modelLabel}</span>
          ) : null}
          {message.status === 'stopped' ? (
            <Badge variant="warning" className="px-1.5 py-0 text-[9px]">
              已停止
            </Badge>
          ) : null}
          <span className="text-[10px] text-muted-foreground/40">
            {formatClock(message.createdAt)}
          </span>

          <div className="ml-auto flex items-center gap-0.5 opacity-0 transition-opacity focus-within:opacity-100 group-hover:opacity-100">
            {hasContent ? (
              <Button
                variant="ghost"
                size="icon-sm"
                className="size-7 text-muted-foreground"
                onClick={handleCopy}
                aria-label="复制回复"
              >
                {copied ? <Check className="size-3.5 text-primary" /> : <Copy className="size-3.5" />}
              </Button>
            ) : null}
            {onRetry && !isStreaming ? (
              <Button
                variant="ghost"
                size="icon-sm"
                className="size-7 text-muted-foreground"
                onClick={onRetry}
                aria-label="重新生成"
              >
                <RotateCcw className="size-3.5" />
              </Button>
            ) : null}
            {onDelete && !isStreaming ? (
              <Button
                variant="ghost"
                size="icon-sm"
                className="size-7 text-muted-foreground hover:text-destructive"
                onClick={onDelete}
                aria-label="删除这条问答"
                title="删除这条问答"
              >
                <Trash2 className="size-3.5" />
              </Button>
            ) : null}
          </div>
        </div>

        {message.status === 'error' ? (
          <div className="rounded-xl border border-destructive/20 bg-destructive/5 px-3 py-2.5 text-[12px] leading-relaxed text-destructive">
            {message.error ?? '生成失败，请重试。'}
          </div>
        ) : hasContent ? (
          <Suspense
            fallback={
              <div className="whitespace-pre-wrap text-[13.5px] leading-relaxed">{content}</div>
            }
          >
            <Markdown content={content} />
          </Suspense>
        ) : isStreaming ? (
          <div className="flex h-7 items-center gap-1.5">
            <span className="typing-dot" />
            <span className="typing-dot" />
            <span className="typing-dot" />
            <span className="ml-1 text-[10px] text-muted-foreground/50">正在组织回答…</span>
          </div>
        ) : (
          <div className="text-[12px] text-muted-foreground/50">（空回复）</div>
        )}

        {message.toolCalls && message.toolCalls.length > 0 ? (
          <ToolActivityList activities={message.toolCalls} />
        ) : null}

        {message.citations && message.citations.length > 0 ? (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {message.citations.map((citation, index) => {
              const href =
                citation.href ??
                (citation.paperId
                  ? `/papers/${citation.paperId}?page=${citation.page ?? 1}`
                  : null)
              const label = (
                <>
                  <span className="font-medium text-primary">[{index + 1}]</span>
                  <span className="max-w-[220px] truncate">{citation.title}</span>
                  {citation.page ? (
                    <span className="shrink-0 text-muted-foreground/60">
                      · p.{citation.page}
                      {citation.pageEnd && citation.pageEnd !== citation.page
                        ? `-${citation.pageEnd}`
                        : ''}
                    </span>
                  ) : null}
                </>
              )
              const className =
                'inline-flex items-center gap-1 rounded-full border border-border/60 bg-card/50 px-2 py-1 text-[10px] text-muted-foreground transition-colors'
              return href ? (
                <Link
                  key={citation.id}
                  to={href}
                  title={citation.quote ?? citation.title}
                  className={`${className} hover:border-border hover:bg-accent/50 hover:text-foreground`}
                >
                  {label}
                </Link>
              ) : (
                <span key={citation.id} className={className} title={citation.quote}>
                  {label}
                </span>
              )
            })}
          </div>
        ) : null}

        {message.usage ? (
          <div className="mt-2 flex items-center gap-2 text-[10px] text-muted-foreground/40">
            <span>{formatCompactNumber(message.usage.outputTokens)} tokens</span>
            {message.usage.durationMs ? (
              <>
                <span>·</span>
                <span>{(message.usage.durationMs / 1000).toFixed(1)}s</span>
              </>
            ) : null}
            <span>·</span>
            <span>{message.citations?.length ? 'RAG · 带引用' : 'SSE 流式'}</span>
          </div>
        ) : null}
      </div>
    </div>
  )
}
