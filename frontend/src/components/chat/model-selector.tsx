import { Check, ChevronDown, Settings2, Sparkles } from 'lucide-react'
import { useParams } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { getAvailableModels, getModelOption } from '@/lib/models'
import { useChatStore } from '@/stores/chat-store'
import { useCurrentProvider, useSettingsStore } from '@/stores/settings-store'
import { useUiStore } from '@/stores/ui-store'

export function ModelSelector() {
  const { conversationId } = useParams()
  const provider = useCurrentProvider()
  const providers = useSettingsStore((state) => state.providers)
  const selectedModelId = useSettingsStore((state) => state.selectedModelId)
  const setSelectedModelId = useSettingsStore((state) => state.setSelectedModelId)
  const openSettings = useUiStore((state) => state.openSettings)
  const updateConversationModel = useChatStore((state) => state.updateConversationModel)
  const conversations = useChatStore((state) => state.conversations)

  const conversation = conversations.find((item) => item.id === conversationId)
  const conversationProvider = conversation?.providerConfigId
    ? (providers.find((item) => item.id === conversation.providerConfigId) ?? null)
    : null
  const modelProvider = conversationProvider ?? provider
  const models = getAvailableModels(modelProvider)
  const activeModelId = conversation?.modelId ?? selectedModelId
  const current =
    models.find((model) => model.id === activeModelId) ??
    getModelOption(activeModelId, modelProvider)

  function selectModel(modelId: string) {
    setSelectedModelId(modelId)
    if (conversation) {
      void updateConversationModel(conversation.id, modelId)
    }
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          className="h-8 max-w-[190px] gap-1.5 rounded-lg border border-transparent px-2.5 text-xs text-muted-foreground hover:border-border hover:text-foreground"
        >
          <Sparkles className="size-3.5 text-primary" />
          <span className="truncate">{current.shortLabel}</span>
          <ChevronDown className="size-3.5 opacity-60" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80">
        <DropdownMenuLabel>选择模型</DropdownMenuLabel>
        {models.map((model) => (
          <DropdownMenuItem
            key={model.id}
            onSelect={() => selectModel(model.id)}
            className="items-start gap-2.5 py-2.5"
          >
            <div className="mt-0.5 flex size-4 items-center justify-center">
              {selectedModelId === model.id ? (
                <Check className="size-4 text-primary" />
              ) : (
                <span className="size-1.5 rounded-full bg-border" />
              )}
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <span className="truncate text-[13px] font-medium">{model.label}</span>
                {model.tag ? (
                  <span className="rounded-full bg-primary/10 px-1.5 py-0.5 text-[9px] font-medium uppercase tracking-wide text-primary">
                    {model.tag}
                  </span>
                ) : null}
              </div>
              <div className="mt-0.5 truncate text-[11px] text-muted-foreground">
                {model.provider} · {Math.round(model.contextWindow / 1000)}K 上下文
              </div>
              <div className="mt-0.5 truncate text-[11px] text-muted-foreground/70">
                {model.description}
              </div>
            </div>
          </DropdownMenuItem>
        ))}
        <DropdownMenuSeparator />
        <DropdownMenuItem
          onSelect={() => {
            window.setTimeout(openSettings, 0)
          }}
          className="gap-2 text-[12px] text-muted-foreground"
        >
          <Settings2 className="size-4" />
          配置模型 Provider
        </DropdownMenuItem>
        <div className="px-2.5 py-1.5 text-[10px] leading-relaxed text-muted-foreground/60">
          模型由后端 Provider 提供；不同模型的能力与上下文窗口不同。
        </div>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
