import { useEffect, useMemo, useRef, useState } from 'react'
import { MessageSquare, MoreHorizontal, Pencil, Pin, PinOff, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { cn, formatRelativeTime, groupLabel } from '@/lib/utils'
import type { Conversation } from '@/types'

interface ConversationListProps {
  conversations: Conversation[]
  activeId?: string
  onSelect: (id: string) => void
  onRename: (id: string, title: string) => void
  onDelete: (id: string) => void
  onTogglePin: (id: string) => void
}

export function ConversationList({
  conversations,
  activeId,
  onSelect,
  onRename,
  onDelete,
  onTogglePin,
}: ConversationListProps) {
  const groups = useMemo(() => {
    const sorted = [...conversations].sort((a, b) => b.updatedAt - a.updatedAt)
    const pinned = sorted.filter((conversation) => conversation.pinned)
    const rest = sorted.filter((conversation) => !conversation.pinned)
    const grouped = new Map<string, Conversation[]>()

    if (pinned.length > 0) grouped.set('置顶', pinned)

    for (const conversation of rest) {
      const label = groupLabel(conversation.updatedAt)
      const current = grouped.get(label) ?? []
      current.push(conversation)
      grouped.set(label, current)
    }

    return [...grouped.entries()]
  }, [conversations])

  if (conversations.length === 0) {
    return (
      <div className="mx-2 mt-4 rounded-xl border border-dashed border-border/70 px-4 py-6 text-center">
        <MessageSquare className="mx-auto size-5 text-muted-foreground/50" />
        <p className="mt-2 text-[12px] font-medium text-muted-foreground">还没有会话</p>
        <p className="mt-1 text-[11px] leading-relaxed text-muted-foreground/60">
          点击「新建会话」开始一段研究对话
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-4 px-2 pb-3">
      {groups.map(([label, items]) => (
        <section key={label}>
          <div className="px-2 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground/55">
            {label}
          </div>
          <div className="space-y-0.5">
            {items.map((conversation) => (
              <ConversationItem
                key={conversation.id}
                conversation={conversation}
                active={conversation.id === activeId}
                onSelect={() => onSelect(conversation.id)}
                onRename={(title) => onRename(conversation.id, title)}
                onDelete={() => onDelete(conversation.id)}
                onTogglePin={() => onTogglePin(conversation.id)}
              />
            ))}
          </div>
        </section>
      ))}
    </div>
  )
}

interface ConversationItemProps {
  conversation: Conversation
  active: boolean
  onSelect: () => void
  onRename: (title: string) => void
  onDelete: () => void
  onTogglePin: () => void
}

function ConversationItem({
  conversation,
  active,
  onSelect,
  onRename,
  onDelete,
  onTogglePin,
}: ConversationItemProps) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(conversation.title)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (editing) {
      inputRef.current?.focus()
      inputRef.current?.select()
    }
  }, [editing])

  function commitRename() {
    const next = draft.trim()
    if (next && next !== conversation.title) onRename(next)
    setEditing(false)
  }

  function cancelRename() {
    setDraft(conversation.title)
    setEditing(false)
  }

  const messageCount = conversation.messageCount

  return (
    <div
      className={cn(
        'group relative rounded-xl border border-transparent transition-colors',
        active
          ? 'border-border/70 bg-accent/60'
          : 'hover:border-border/50 hover:bg-accent/30',
      )}
    >
      {active ? (
        <span className="absolute left-0 top-1/2 h-5 w-0.5 -translate-y-1/2 rounded-full bg-primary" />
      ) : null}

      {editing ? (
        <div className="px-2 py-1.5">
          <input
            ref={inputRef}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onBlur={commitRename}
            onKeyDown={(event) => {
              if (event.key === 'Enter') commitRename()
              if (event.key === 'Escape') cancelRename()
            }}
            className="h-7 w-full rounded-md border border-input bg-background/70 px-2 text-[12px] outline-none focus:border-ring"
            aria-label="重命名会话"
          />
        </div>
      ) : (
        <button
          type="button"
          onClick={onSelect}
          className="flex w-full flex-col items-start gap-0.5 rounded-xl px-2.5 py-2 pr-9 text-left"
        >
          <div className="flex w-full min-w-0 items-center gap-1.5">
            {conversation.pinned ? (
              <Pin className="size-3 shrink-0 text-primary/80" />
            ) : null}
            <span
              className={cn(
                'truncate text-[12.5px] font-medium leading-5',
                active ? 'text-foreground' : 'text-foreground/85',
              )}
            >
              {conversation.title}
            </span>
          </div>
          <span className="truncate text-[10.5px] text-muted-foreground/65">
            {messageCount > 0 ? `${messageCount} 条消息` : '空会话'} ·{' '}
            {formatRelativeTime(conversation.updatedAt)}
          </span>
        </button>
      )}

      {!editing ? (
        <div className="absolute right-1 top-1.5 opacity-0 transition-opacity focus-within:opacity-100 group-hover:opacity-100">
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                variant="ghost"
                size="icon-sm"
                className="size-7 text-muted-foreground"
                aria-label="会话操作"
              >
                <MoreHorizontal className="size-3.5" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-40">
              <DropdownMenuItem onSelect={() => setEditing(true)} className="gap-2">
                <Pencil className="size-3.5" />
                重命名
              </DropdownMenuItem>
              <DropdownMenuItem onSelect={onTogglePin} className="gap-2">
                {conversation.pinned ? (
                  <>
                    <PinOff className="size-3.5" />
                    取消置顶
                  </>
                ) : (
                  <>
                    <Pin className="size-3.5" />
                    置顶会话
                  </>
                )}
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem
                variant="destructive"
                className="gap-2"
                onSelect={() => {
                  if (window.confirm('确认删除这个会话？此操作不可撤销。')) {
                    onDelete()
                  }
                }}
              >
                <Trash2 className="size-3.5" />
                删除会话
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      ) : null}
    </div>
  )
}
