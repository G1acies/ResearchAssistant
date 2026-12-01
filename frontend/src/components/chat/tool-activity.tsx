import { useEffect, useState } from 'react'
import {
  Check,
  ChevronDown,
  ChevronRight,
  Loader2,
  Pencil,
  Search,
  ShieldAlert,
  X,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { runsApi } from '@/lib/api'
import { cn } from '@/lib/utils'
import type { ToolActivity, ToolStatus } from '@/types'

const TOOL_LABELS: Record<string, string> = {
  list_files: '列出文件',
  read_file: '读取文件',
  search_code: '搜索代码',
  write_file: '写入文件',
  edit_file: '修改文件',
}

const STATUS_META: Record<
  ToolStatus,
  { label: string; variant: 'default' | 'success' | 'warning' | 'destructive' | 'muted' }
> = {
  running: { label: '执行中', variant: 'muted' },
  awaiting_approval: { label: '等待确认', variant: 'warning' },
  denied: { label: '已拒绝', variant: 'warning' },
  completed: { label: '完成', variant: 'success' },
  failed: { label: '失败', variant: 'destructive' },
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : String(error)
}

export function ToolActivityList({ activities }: { activities: ToolActivity[] }) {
  if (activities.length === 0) return null
  return (
    <div className="mt-3 space-y-1.5">
      {activities.map((activity) => (
        <ToolActivityCard key={activity.id} activity={activity} />
      ))}
    </div>
  )
}

function ToolActivityCard({ activity }: { activity: ToolActivity }) {
  const [open, setOpen] = useState(activity.status === 'awaiting_approval')
  const [resolving, setResolving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (activity.status === 'awaiting_approval') setOpen(true)
  }, [activity.status])

  const meta = STATUS_META[activity.status]
  const label = TOOL_LABELS[activity.name] ?? activity.name
  const Icon = activity.risk === 'write' ? Pencil : Search
  const hasDetails =
    Boolean(activity.diff) || Boolean(activity.arguments) || Boolean(activity.content)

  async function resolve(approved: boolean) {
    setResolving(true)
    setError('')
    try {
      await runsApi.resolveToolApproval(activity.runId, activity.id, approved)
    } catch (reason) {
      setError(errorMessage(reason))
    } finally {
      setResolving(false)
    }
  }

  return (
    <div
      className={cn(
        'overflow-hidden rounded-lg border bg-card/35',
        activity.status === 'awaiting_approval'
          ? 'border-foreground/20'
          : 'border-border/60',
      )}
    >
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="flex w-full items-center gap-2 px-2.5 py-1.5 text-left"
      >
        {open ? (
          <ChevronDown className="size-3 shrink-0 text-muted-foreground/45" />
        ) : (
          <ChevronRight className="size-3 shrink-0 text-muted-foreground/45" />
        )}
        <Icon className="size-3.5 shrink-0 text-muted-foreground/60" />
        <span className="text-[10.5px] font-medium text-foreground/80">{label}</span>
        <span className="min-w-0 truncate font-mono text-[9.5px] text-muted-foreground/50">
          {typeof activity.arguments?.path === 'string'
            ? activity.arguments.path
            : activity.name}
        </span>
        {activity.status === 'running' ? (
          <Loader2 className="ml-auto size-3 shrink-0 animate-spin text-muted-foreground/60" />
        ) : null}
        <Badge
          variant={meta.variant}
          className={cn('ml-auto shrink-0 px-1.5 py-0 text-[8.5px]', activity.status === 'running' && 'ml-1')}
        >
          {meta.label}
        </Badge>
        {activity.durationMs ? (
          <span className="shrink-0 text-[8.5px] tabular-nums text-muted-foreground/40">
            {activity.durationMs} ms
          </span>
        ) : null}
      </button>

      {open && hasDetails ? (
        <div className="border-t border-border/50 px-2.5 py-2">
          {activity.diff ? (
            <pre className="max-h-56 overflow-auto rounded-md bg-background/60 p-2 font-mono text-[9.5px] leading-relaxed">
              {activity.diff.split('\n').map((line, index) => (
                <div
                  key={index}
                  className={cn(
                    line.startsWith('+') && !line.startsWith('+++')
                      ? 'text-foreground/85'
                      : line.startsWith('-') && !line.startsWith('---')
                        ? 'text-muted-foreground/65'
                        : 'text-muted-foreground/55',
                  )}
                >
                  {line || ' '}
                </div>
              ))}
            </pre>
          ) : activity.arguments ? (
            <pre className="max-h-48 overflow-auto whitespace-pre-wrap rounded-md bg-background/60 p-2 font-mono text-[9.5px] leading-relaxed text-muted-foreground/65">
              {JSON.stringify(activity.arguments, null, 2)}
            </pre>
          ) : null}
          {activity.content && !activity.diff ? (
            <pre className="mt-1 max-h-40 overflow-auto whitespace-pre-wrap rounded-md bg-background/60 p-2 font-mono text-[9px] leading-relaxed text-muted-foreground/55">
              {activity.content}
            </pre>
          ) : null}
          {activity.summary ? (
            <div className="mt-1.5 text-[9.5px] text-muted-foreground/55">
              {activity.summary}
            </div>
          ) : null}
        </div>
      ) : null}

      {activity.status === 'awaiting_approval' ? (
        <div className="border-t border-border/50 bg-muted/20 px-2.5 py-2">
          <div className="flex items-center gap-1.5 text-[9.5px] text-muted-foreground/65">
            <ShieldAlert className="size-3 shrink-0" />
            Agent 请求修改工作区文件，请确认 Diff。
          </div>
          <div className="mt-1.5 flex items-center gap-1.5">
            <Button
              size="sm"
              className="h-6 gap-1 px-2 text-[9.5px]"
              onClick={() => void resolve(true)}
              disabled={resolving}
            >
              {resolving ? (
                <Loader2 className="size-3 animate-spin" />
              ) : (
                <Check className="size-3" />
              )}
              允许
            </Button>
            <Button
              variant="outline"
              size="sm"
              className="h-6 gap-1 px-2 text-[9.5px]"
              onClick={() => void resolve(false)}
              disabled={resolving}
            >
              <X className="size-3" />
              拒绝
            </Button>
          </div>
          {error ? (
            <div className="mt-1.5 text-[9.5px] text-destructive">{error}</div>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}
