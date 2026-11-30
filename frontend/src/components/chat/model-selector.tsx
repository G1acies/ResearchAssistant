import { useState, type FormEvent } from 'react'
import { Check, ChevronDown, Plus, Settings2, Sparkles } from 'lucide-react'
import { useParams } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { getModelOption, getProviderModelOptions } from '@/lib/models'
import { cn } from '@/lib/utils'
import { useChatStore } from '@/stores/chat-store'
import { useSettingsStore } from '@/stores/settings-store'
import { useUiStore } from '@/stores/ui-store'

export function ModelSelector({ compact = false }: { compact?: boolean }) {
  const { conversationId } = useParams()
  const providers = useSettingsStore((state) => state.providers)
  const selectedProviderId = useSettingsStore((state) => state.selectedProviderId)
  const selectedModelId = useSettingsStore((state) => state.selectedModelId)
  const setSelectedProviderId = useSettingsStore((state) => state.setSelectedProviderId)
  const setSelectedModelId = useSettingsStore((state) => state.setSelectedModelId)
  const openSettings = useUiStore((state) => state.openSettings)
  const conversations = useChatStore((state) => state.conversations)
  const setConversationModel = useChatStore((state) => state.setConversationModel)

  const [customOpen, setCustomOpen] = useState(false)
  const [customModel, setCustomModel] = useState('')
  const [customError, setCustomError] = useState('')

  const conversation = conversations.find((item) => item.id === conversationId)
  const conversationProvider = conversation?.providerConfigId
    ? (providers.find((item) => item.id === conversation.providerConfigId) ?? null)
    : null
  const activeProvider =
    conversationProvider ??
    providers.find((provider) => provider.id === selectedProviderId) ??
    providers.find((provider) => provider.is_default) ??
    providers[0] ??
    null
  const activeModelId = conversation?.modelId ?? selectedModelId
  const options = getProviderModelOptions(providers)
  const current =
    options.find(
      (model) =>
        model.id === activeModelId && model.providerConfigId === activeProvider?.id,
    ) ?? getModelOption(activeModelId, activeProvider)
  const activeIsCustom =
    Boolean(activeProvider && activeModelId) &&
    !options.some(
      (model) =>
        model.id === activeModelId && model.providerConfigId === activeProvider?.id,
    )

  async function selectModel(providerId: string, modelId: string) {
    const provider = providers.find((item) => item.id === providerId)
    if (!provider) {
      openSettings()
      throw new Error('请先配置模型 Provider')
    }
    const nextModel = modelId.trim()
    if (!nextModel) throw new Error('模型名称不能为空')

    setSelectedProviderId(provider.id)
    setSelectedModelId(nextModel)
    if (conversation) {
      await setConversationModel(conversation.id, provider.id, nextModel)
    }
  }

  async function submitCustom(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setCustomError('')
    if (!activeProvider) {
      setCustomError('请先配置模型 Provider。')
      return
    }
    if (!customModel.trim()) {
      setCustomError('请输入模型名称。')
      return
    }
    try {
      await selectModel(activeProvider.id, customModel)
      setCustomOpen(false)
    } catch (error) {
      setCustomError(error instanceof Error ? error.message : '切换模型失败。')
    }
  }

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="sm"
            title={
              activeProvider
                ? `本次对话使用 ${current.label} · ${activeProvider.name}`
                : '尚未配置模型 Provider'
            }
            className={cn(
              'gap-1.5 rounded-lg border border-transparent text-muted-foreground hover:border-border hover:text-foreground',
              compact
                ? 'h-7 max-w-[165px] px-2 text-[10px]'
                : 'h-8 max-w-[190px] px-2.5 text-xs',
            )}
          >
            <Sparkles
              className={cn('shrink-0 text-primary', compact ? 'size-3' : 'size-3.5')}
            />
            <span className="truncate">{current.shortLabel}</span>
            <ChevronDown className="size-3.5 shrink-0 opacity-60" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-80">
          <DropdownMenuLabel>本次对话使用的模型</DropdownMenuLabel>
          {providers.length === 0 ? (
            <div className="px-2.5 py-2 text-[11px] text-muted-foreground">
              还没有配置模型 Provider。
            </div>
          ) : null}
          {providers.map((provider) => {
            const isActiveProvider = activeProvider?.id === provider.id
            return (
              <div key={provider.id}>
                <DropdownMenuLabel className="flex items-center gap-1.5 pb-1 pt-2 text-[10px] font-medium uppercase tracking-wider text-muted-foreground/55">
                  <span className="truncate">{provider.name}</span>
                  {provider.is_default ? (
                    <span className="rounded bg-foreground/10 px-1 text-[8px] normal-case tracking-normal text-foreground/70">
                      默认
                    </span>
                  ) : null}
                </DropdownMenuLabel>
                <DropdownMenuItem
                  onSelect={() => void selectModel(provider.id, provider.model).catch(() => undefined)}
                  className="items-start gap-2.5 py-2"
                >
                  <div className="mt-0.5 flex size-4 items-center justify-center">
                    {isActiveProvider && activeModelId === provider.model ? (
                      <Check className="size-4 text-primary" />
                    ) : (
                      <span className="size-1.5 rounded-full bg-border" />
                    )}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-[12.5px] font-medium">
                      {provider.model}
                    </div>
                    <div className="mt-0.5 truncate text-[10.5px] text-muted-foreground">
                      {provider.protocol === 'anthropic'
                        ? 'Anthropic Messages'
                        : 'OpenAI 兼容'}{' '}
                      · {provider.base_url}
                    </div>
                  </div>
                </DropdownMenuItem>
                {isActiveProvider && activeIsCustom ? (
                  <DropdownMenuItem
                    onSelect={() => void selectModel(provider.id, activeModelId).catch(() => undefined)}
                    className="items-start gap-2.5 py-2"
                  >
                    <div className="mt-0.5 flex size-4 items-center justify-center">
                      <Check className="size-4 text-primary" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <span className="truncate text-[12.5px] font-medium">
                          {activeModelId}
                        </span>
                        <span className="rounded-full bg-primary/10 px-1.5 py-0.5 text-[9px] font-medium text-primary">
                          自定义
                        </span>
                      </div>
                      <div className="mt-0.5 text-[10.5px] text-muted-foreground">
                        当前会话保存的模型
                      </div>
                    </div>
                  </DropdownMenuItem>
                ) : null}
              </div>
            )
          })}
          <DropdownMenuSeparator />
          <DropdownMenuItem
            onSelect={() => {
              if (!activeProvider) {
                openSettings()
                return
              }
              setCustomModel(activeModelId)
              setCustomError('')
              setCustomOpen(true)
            }}
            className="gap-2 text-[12px]"
          >
            <Plus className="size-4" />
            自定义模型
          </DropdownMenuItem>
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
            切换后立即用于下一次消息；模型确认会保存在当前会话中。
          </div>
        </DropdownMenuContent>
      </DropdownMenu>

      <Dialog open={customOpen} onOpenChange={setCustomOpen}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle className="text-[16px]">自定义模型</DialogTitle>
            <DialogDescription className="text-[11.5px]">
              输入当前 Provider 支持的模型名称。切换后本次会话的下一条消息立即使用该模型。
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={submitCustom}>
            <Input
              autoFocus
              value={customModel}
              onChange={(event) => setCustomModel(event.target.value)}
              placeholder="例如 qwen4-max"
              className="mt-4"
              aria-label="自定义模型名称"
            />
            {activeProvider ? (
              <p className="mt-2 text-[10.5px] text-muted-foreground/60">
                Provider：{activeProvider.name} · {activeProvider.base_url}
              </p>
            ) : null}
            {customError ? (
              <p className="mt-2 text-[10.5px] text-destructive">{customError}</p>
            ) : null}
            <DialogFooter>
              <Button type="button" variant="outline" size="sm" onClick={() => setCustomOpen(false)}>
                取消
              </Button>
              <Button type="submit" size="sm">
                使用此模型
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  )
}
