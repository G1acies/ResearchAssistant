import { useEffect, useMemo, useState } from 'react'
import { AlertCircle, RefreshCw, ScrollText } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { logsApi } from '@/lib/api'
import { cn, formatClock, formatDateTime } from '@/lib/utils'
import type { RunLog } from '@/types'

const STAGE_STYLES: Record<string, string> = {
  run: 'bg-muted text-foreground/70',
  rag: 'bg-foreground/10 text-foreground',
  llm: 'bg-primary/10 text-primary',
  tool: 'bg-foreground/10 text-foreground/80',
}

function stageLabel(stage: string) {
  if (stage === 'rag') return 'RAG'
  if (stage === 'llm') return 'LLM'
  if (stage === 'run') return 'RUN'
  if (stage === 'tool') return 'TOOL'
  return stage.toUpperCase()
}

function messageOf(error: unknown) {
  return error instanceof Error && error.message ? error.message : '日志加载失败'
}

export function LogsPanel({ conversationId }: { conversationId?: string }) {
  const [logs, setLogs] = useState<RunLog[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [refreshToken, setRefreshToken] = useState(0)

  useEffect(() => {
    if (!conversationId) {
      setLogs([])
      return
    }
    let cancelled = false

    async function load() {
      try {
        const data = await logsApi.list(conversationId!)
        if (!cancelled) {
          setLogs(data)
          setError(null)
        }
      } catch (reason) {
        if (!cancelled) setError(messageOf(reason))
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    setLoading(true)
    void load()
    const timer = window.setInterval(() => {
      void load()
    }, 3000)
    return () => {
      cancelled = true
      window.clearInterval(timer)
    }
  }, [conversationId, refreshToken])

  const groups = useMemo(() => {
    const result: Array<{ runId: string; logs: RunLog[] }> = []
    for (const log of logs) {
      const last = result.at(-1)
      if (last && last.runId === log.run_id) {
        last.logs.push(log)
      } else {
        result.push({ runId: log.run_id, logs: [log] })
      }
    }
    for (const group of result) group.logs.reverse()
    return result
  }, [logs])

  if (!conversationId) {
    return (
      <div className="flex min-h-[360px] flex-col items-center justify-center px-6 text-center">
        <ScrollText className="size-5 text-muted-foreground/40" />
        <p className="mt-2 text-[11.5px] text-muted-foreground/65">选择会话后查看日志</p>
      </div>
    )
  }

  return (
    <div className="space-y-3 p-3">
      <div className="flex items-center gap-2">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5">
            <ScrollText className="size-3.5 text-muted-foreground/60" />
            <h3 className="text-[11px] font-semibold">对话日志</h3>
            <Badge variant="outline" className="border-border/60 text-[9px]">
              {logs.length}
            </Badge>
          </div>
          <p className="mt-0.5 text-[9.5px] text-muted-foreground/50">
            每 3 秒刷新 · 记录 RAG、工具调用与 LLM 调用
          </p>
        </div>
        <Button
          variant="ghost"
          size="sm"
          className="h-7 gap-1 px-2 text-[10px] text-muted-foreground"
          onClick={() => setRefreshToken((value) => value + 1)}
          disabled={loading}
        >
          <RefreshCw className={cn('size-3', loading && 'animate-spin')} />
          刷新
        </Button>
      </div>

      {error ? (
        <div className="flex items-start gap-2 rounded-lg border border-destructive/20 bg-destructive/5 px-2.5 py-2 text-[10px] text-destructive">
          <AlertCircle className="mt-0.5 size-3 shrink-0" />
          <span className="min-w-0 flex-1">{error}</span>
        </div>
      ) : null}

      {groups.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border/60 px-4 py-10 text-center">
          <ScrollText className="mx-auto size-5 text-muted-foreground/35" />
          <p className="mt-2 text-[11px] text-muted-foreground/65">还没有日志</p>
          <p className="mt-1 text-[10px] leading-relaxed text-muted-foreground/45">
            发送一条消息后，这里会记录检索命中的论文、LLM 请求、首 token 延迟、token 用量与错误。
          </p>
        </div>
      ) : (
        groups.map((group) => {
          const modelLog = group.logs.find(
            (log) => log.event === 'llm.request' || log.event === 'run.started',
          )
          const model =
            typeof modelLog?.payload?.model === 'string' ? modelLog.payload.model : null
          const startedAt = group.logs[0]?.created_at
          return (
            <section
              key={group.runId}
              className="overflow-hidden rounded-xl border border-border/60 bg-card/30"
            >
              <div className="flex items-center gap-2 border-b border-border/50 bg-background/30 px-2.5 py-1.5">
                <span className="font-mono text-[9px] text-muted-foreground/45">
                  {group.runId.slice(0, 8)}
                </span>
                {model ? (
                  <span className="truncate text-[9.5px] text-muted-foreground/65">
                    {model}
                  </span>
                ) : null}
                <span className="ml-auto text-[9px] text-muted-foreground/40">
                  {startedAt ? formatDateTime(Date.parse(startedAt)) : ''}
                </span>
              </div>
              <div className="divide-y divide-border/40">
                {group.logs.map((log) => {
                  const payload = log.payload ?? {}
                  const hasPayload = Object.keys(payload).length > 0
                  const isError = log.level === 'error'
                  const isWarning = log.level === 'warning'
                  return (
                    <div
                      key={log.id}
                      className={cn(
                        'px-2.5 py-2',
                        isError && 'bg-destructive/5',
                        isWarning && 'bg-muted/30',
                      )}
                    >
                      <div className="flex items-center gap-1.5">
                        <span
                          className={cn(
                            'rounded px-1 py-0.5 text-[8.5px] font-semibold tracking-wide',
                            STAGE_STYLES[log.stage] ?? 'bg-muted text-muted-foreground',
                          )}
                        >
                          {stageLabel(log.stage)}
                        </span>
                        <span
                          className={cn(
                            'truncate text-[10.5px] font-medium',
                            isError ? 'text-destructive' : 'text-foreground/85',
                          )}
                        >
                          {log.message}
                        </span>
                        {log.duration_ms !== null ? (
                          <span className="ml-auto shrink-0 text-[9px] tabular-nums text-muted-foreground/45">
                            {log.duration_ms} ms
                          </span>
                        ) : null}
                      </div>
                      <div className="mt-0.5 flex items-center gap-2 text-[9px] text-muted-foreground/40">
                        <span className="font-mono">{log.event}</span>
                        <span>{formatClock(Date.parse(log.created_at))}</span>
                      </div>
                      {hasPayload ? (
                        <details className="mt-1">
                          <summary className="cursor-pointer select-none text-[9px] text-muted-foreground/45 hover:text-foreground/70">
                            详情
                          </summary>
                          <pre className="mt-1 max-h-56 overflow-auto rounded-md border border-border/50 bg-background/60 p-2 font-mono text-[9px] leading-relaxed text-foreground/65">
                            {JSON.stringify(payload, null, 2)}
                          </pre>
                        </details>
                      ) : null}
                    </div>
                  )
                })}
              </div>
            </section>
          )
        })
      )}
    </div>
  )
}
