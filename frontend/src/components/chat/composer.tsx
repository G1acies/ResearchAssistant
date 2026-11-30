import { useEffect, useRef } from 'react'
import { ArrowUp, BookOpen, Paperclip, Sparkles, Square } from 'lucide-react'
import { ModelSelector } from '@/components/chat/model-selector'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'

interface ComposerProps {
  value: string
  onChange: (value: string) => void
  onSubmit: () => void
  onStop: () => void
  isStreaming: boolean
  placeholder?: string
  disabled?: boolean
  disabledHint?: string
  useRag: boolean
  ragAvailable: boolean
  onToggleRag: () => void
}

export function Composer({
  value,
  onChange,
  onSubmit,
  onStop,
  isStreaming,
  placeholder = '提出一个研究问题，或让 Agent 规划下一步…',
  disabled = false,
  disabledHint = '请先在设置中配置模型 Provider。',
  useRag,
  ragAvailable,
  onToggleRag,
}: ComposerProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const composingRef = useRef(false)

  useEffect(() => {
    const element = textareaRef.current
    if (!element) return
    element.style.height = '0px'
    element.style.height = `${Math.min(element.scrollHeight, 200)}px`
  }, [value])

  function submit() {
    if (disabled || isStreaming || !value.trim()) return
    onSubmit()
    window.requestAnimationFrame(() => textareaRef.current?.focus())
  }

  return (
    <div className="shrink-0 border-t border-border/50 bg-background/35 px-3 pb-3 pt-2 backdrop-blur-sm sm:px-6 sm:pb-5">
      <div className="mx-auto w-full max-w-3xl">
        <div
          className={cn(
            'rounded-2xl border border-border/70 bg-card/75 shadow-2xl shadow-black/10 backdrop-blur-xl transition-colors',
            'focus-within:border-ring/60 focus-within:ring-2 focus-within:ring-ring/10',
          )}
        >
          <Textarea
            ref={textareaRef}
            value={value}
            onChange={(event) => onChange(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && !event.shiftKey && !composingRef.current) {
                event.preventDefault()
                submit()
              }
            }}
            onCompositionStart={() => {
              composingRef.current = true
            }}
            onCompositionEnd={() => {
              composingRef.current = false
            }}
            placeholder={disabled ? disabledHint : placeholder}
            rows={1}
            disabled={disabled}
            className="max-h-[200px] min-h-[54px] rounded-2xl border-0 bg-transparent px-3.5 pb-1 pt-3.5 text-[13.5px] leading-relaxed focus-visible:border-0 focus-visible:ring-0"
            aria-label="消息输入"
          />

          <div className="flex items-center gap-1.5 px-2 pb-2">
            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  className="size-7 text-muted-foreground/55"
                  disabled
                  aria-label="添加附件"
                >
                  <Paperclip className="size-3.5" />
                </Button>
              </TooltipTrigger>
              <TooltipContent>论文库已支持 PDF 上传；对话附件将在后续接入</TooltipContent>
            </Tooltip>

            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className={cn(
                    'h-7 gap-1 px-2 text-[10px]',
                    useRag && ragAvailable
                      ? 'bg-accent/70 text-foreground'
                      : 'text-muted-foreground/55',
                  )}
                  onClick={onToggleRag}
                  disabled={!ragAvailable}
                  aria-pressed={useRag && ragAvailable}
                >
                  <BookOpen className="size-3.5" />
                  论文库
                </Button>
              </TooltipTrigger>
              <TooltipContent>
                {ragAvailable
                  ? useRag
                    ? '关闭论文库检索'
                    : '开启论文库检索'
                  : '论文库还没有可检索的论文，请先上传并完成索引'}
              </TooltipContent>
            </Tooltip>

            <ModelSelector compact />

            <div className="flex items-center gap-1 text-[10px] text-muted-foreground/45">
              <Sparkles className="size-3 text-foreground/35" />
              SSE 流式
            </div>

            <div className="ml-auto flex items-center gap-2">
              <span className="hidden text-[10px] text-muted-foreground/40 sm:inline">
                Enter 发送 · Shift + Enter 换行
              </span>
              {isStreaming ? (
                <Button
                  type="button"
                  size="icon"
                  className="size-8 rounded-xl bg-secondary text-secondary-foreground hover:bg-secondary/80"
                  onClick={onStop}
                  aria-label="停止生成"
                >
                  <Square className="size-3 fill-current" />
                </Button>
              ) : (
                <Button
                  type="button"
                  size="icon"
                  className="size-8 rounded-xl"
                  disabled={disabled || !value.trim()}
                  onClick={submit}
                  aria-label="发送消息"
                >
                  <ArrowUp className="size-4" strokeWidth={2.4} />
                </Button>
              )}
            </div>
          </div>
        </div>

        <p className="mt-1.5 text-center text-[9.5px] leading-relaxed text-muted-foreground/35">
          回答由你配置的模型 Provider 生成，消息保存到本地 PostgreSQL
        </p>
      </div>
    </div>
  )
}
