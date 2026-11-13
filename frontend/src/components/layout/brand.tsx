import { Sparkles } from 'lucide-react'
import { cn } from '@/lib/utils'

export function Brand({ className }: { className?: string }) {
  return (
    <div className={cn('flex items-center gap-2.5', className)}>
      <div className="relative flex size-8 items-center justify-center rounded-xl bg-foreground text-background shadow-sm">
        <Sparkles className="size-4" strokeWidth={2.2} />
        <span className="absolute inset-0 rounded-xl ring-1 ring-inset ring-white/20" />
      </div>
      <div className="min-w-0 leading-none">
        <div className="truncate text-[13px] font-semibold tracking-tight">ResearchAssistant</div>
        <div className="mt-1 text-[10px] font-medium uppercase tracking-[0.16em] text-muted-foreground">
          Research workspace
        </div>
      </div>
    </div>
  )
}
