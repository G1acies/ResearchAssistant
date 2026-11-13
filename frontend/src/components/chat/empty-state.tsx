import {
  ArrowUpRight,
  BookOpenText,
  CalendarRange,
  FlaskConical,
  GitCompareArrows,
  Sparkles,
} from 'lucide-react'
import { Button } from '@/components/ui/button'

interface EmptyStateProps {
  onPrompt: (prompt: string) => void
  providerConfigured: boolean
  onConfigure: () => void
}

const SUGGESTIONS = [
  {
    icon: BookOpenText,
    title: '拆解一篇论文',
    prompt: '帮我梳理这篇论文的研究问题、方法假设和实验证据。',
  },
  {
    icon: GitCompareArrows,
    title: '对比方法取舍',
    prompt: '对比三种 RAG 分块策略的优缺点，并给出选择建议。',
  },
  {
    icon: FlaskConical,
    title: '写一个实验脚本',
    prompt: '写一个最小实验脚本，跑通数据加载、训练和指标记录。',
  },
  {
    icon: CalendarRange,
    title: '制定研究计划',
    prompt: '根据我的研究目标，制定下周的实验计划与检查点。',
  },
]

export function EmptyState({ onPrompt, providerConfigured, onConfigure }: EmptyStateProps) {
  return (
    <div className="flex min-h-full flex-col items-center justify-center px-4 py-10 sm:px-6">
      <div className="w-full max-w-2xl">
        <div className="flex flex-col items-center text-center">
          <div className="relative flex size-14 items-center justify-center rounded-2xl border border-border bg-foreground text-background shadow-2xl shadow-black/10">
            <Sparkles className="size-6" strokeWidth={1.8} />
            <span className="absolute inset-0 rounded-2xl ring-1 ring-inset ring-white/10" />
          </div>
          <h1 className="mt-5 text-[22px] font-semibold tracking-[-0.02em] text-foreground sm:text-[26px]">
            开始一段研究对话
          </h1>
          <p className="mt-2 max-w-lg text-[12.5px] leading-relaxed text-muted-foreground/70">
            当前是阶段一应用骨架：多会话、SSE 流式输出与 PostgreSQL 持久化已经就绪。阶段二会接入论文库、混合检索和带页码的引用。
          </p>
        </div>

        {!providerConfigured ? (
          <div className="mx-auto mt-5 flex w-full max-w-xl items-center gap-3 rounded-xl border border-border/70 bg-muted/30 px-3.5 py-2.5 text-left">
            <span className="size-1.5 shrink-0 rounded-full bg-muted-foreground" />
            <p className="min-w-0 flex-1 text-[11px] leading-relaxed text-muted-foreground/80">
              尚未配置模型 Provider，配置后即可开始对话。
            </p>
            <Button
              variant="ghost"
              size="sm"
              className="h-7 shrink-0 px-2 text-[10.5px] text-foreground/70 hover:bg-accent"
              onClick={onConfigure}
            >
              配置
            </Button>
          </div>
        ) : null}

        <div className="mt-7 grid gap-2.5 sm:grid-cols-2">
          {SUGGESTIONS.map((suggestion) => (
            <button
              key={suggestion.title}
              type="button"
              onClick={() => onPrompt(suggestion.prompt)}
              className="group flex flex-col gap-2 rounded-2xl border border-border/60 bg-card/35 p-3.5 text-left transition-all hover:-translate-y-0.5 hover:border-primary/25 hover:bg-card/70 hover:shadow-lg hover:shadow-black/5"
            >
              <div className="flex items-center gap-2">
                <div className="flex size-7 items-center justify-center rounded-lg bg-primary/10 text-primary">
                  <suggestion.icon className="size-3.5" />
                </div>
                <span className="text-[12px] font-medium text-foreground/90">
                  {suggestion.title}
                </span>
                <ArrowUpRight className="ml-auto size-3.5 text-muted-foreground/30 transition-colors group-hover:text-primary/70" />
              </div>
              <p className="pl-9 text-[11px] leading-relaxed text-muted-foreground/65">
                {suggestion.prompt}
              </p>
            </button>
          ))}
        </div>

        <div className="mt-8 flex flex-wrap items-center justify-center gap-x-4 gap-y-1.5 text-[10px] text-muted-foreground/40">
          <span className="flex items-center gap-1.5">
            <span className="size-1 rounded-full bg-primary/50" />
            多会话管理
          </span>
          <span className="flex items-center gap-1.5">
            <span className="size-1 rounded-full bg-primary/50" />
            流式输出
          </span>
          <span className="flex items-center gap-1.5">
            <span className="size-1 rounded-full bg-primary/50" />
            刷新后恢复
          </span>
        </div>
      </div>
    </div>
  )
}
