import { useEffect, useMemo, useState, type ReactNode } from 'react'
import {
  AlertCircle,
  Check,
  CheckCircle2,
  Database,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  Moon,
  Plus,
  RefreshCw,
  Server,
  ShieldAlert,
  Sparkles,
  Sun,
  Trash2,
} from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { EmbeddingSettings } from '@/components/settings/embedding-settings'
import { cn } from '@/lib/utils'
import { useChatStore } from '@/stores/chat-store'
import { usePaperStore } from '@/stores/paper-store'
import { useSettingsStore } from '@/stores/settings-store'
import { useUiStore } from '@/stores/ui-store'
import type {
  ProviderDraft,
  ProviderInfo,
  ProviderProtocol,
  ProviderTestResult,
} from '@/types'

const PROTOCOL_OPTIONS: Array<{
  value: ProviderProtocol
  label: string
  hint: string
  baseUrl: string
  model: string
}> = [
  {
    value: 'anthropic',
    label: 'Anthropic Messages API',
    hint: 'Claude 官方或兼容网关',
    baseUrl: 'https://api.anthropic.com',
    model: 'claude-sonnet-5-5',
  },
  {
    value: 'openai_compatible',
    label: 'OpenAI 兼容（Chat Completions）',
    hint: 'DeepSeek、Qwen、OpenRouter、Ollama、vLLM 等',
    baseUrl: 'https://api.openai.com/v1',
    model: 'deepseek-chat',
  },
]

function blankDraft(): ProviderDraft {
  return {
    name: '我的 Provider',
    protocol: 'anthropic',
    baseUrl: '',
    apiKey: '',
    model: 'claude-sonnet-5-5',
  }
}

function draftFromProvider(provider: ProviderInfo): ProviderDraft {
  return {
    name: provider.name,
    protocol: provider.protocol,
    baseUrl: provider.base_url,
    apiKey: '',
    model: provider.model,
  }
}

function protocolLabel(protocol: ProviderProtocol) {
  return protocol === 'anthropic' ? 'Anthropic' : 'OpenAI 兼容'
}

export function SettingsDialog() {
  const navigate = useNavigate()
  const open = useUiStore((state) => state.settingsOpen)
  const closeSettings = useUiStore((state) => state.closeSettings)

  const providers = useSettingsStore((state) => state.providers)
  const providersLoading = useSettingsStore((state) => state.providersLoading)
  const selectedProviderId = useSettingsStore((state) => state.selectedProviderId)
  const providerError = useSettingsStore((state) => state.providerError)
  const loadProviders = useSettingsStore((state) => state.loadProviders)
  const setSelectedProviderId = useSettingsStore((state) => state.setSelectedProviderId)
  const createProvider = useSettingsStore((state) => state.createProvider)
  const updateProvider = useSettingsStore((state) => state.updateProvider)
  const deleteProvider = useSettingsStore((state) => state.deleteProvider)
  const testProvider = useSettingsStore((state) => state.testProvider)
  const clearProviderError = useSettingsStore((state) => state.clearProviderError)
  const theme = useSettingsStore((state) => state.theme)
  const setTheme = useSettingsStore((state) => state.setTheme)

  const conversations = useChatStore((state) => state.conversations)
  const conversationLoading = useChatStore((state) => state.loadingList)
  const loadConversations = useChatStore((state) => state.loadConversations)
  const clearAllConversations = useChatStore((state) => state.clearAllConversations)
  const paperCount = usePaperStore((state) => state.papers.length)
  const loadPapers = usePaperStore((state) => state.loadPapers)

  const [editingId, setEditingId] = useState<string | null>(null)
  const [isNew, setIsNew] = useState(false)
  const [creatingNew, setCreatingNew] = useState(false)
  const [form, setForm] = useState<ProviderDraft>(blankDraft)
  const [showKey, setShowKey] = useState(false)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [testResult, setTestResult] = useState<ProviderTestResult | null>(null)
  const [formError, setFormError] = useState('')
  const [saved, setSaved] = useState(false)

  const editingProvider = providers.find((provider) => provider.id === editingId) ?? null
  const protocolMeta =
    PROTOCOL_OPTIONS.find((item) => item.value === form.protocol) ?? PROTOCOL_OPTIONS[0]
  const messageCount = useMemo(
    () => conversations.reduce((sum, conversation) => sum + conversation.messageCount, 0),
    [conversations],
  )

  useEffect(() => {
    if (!open) return
    void loadProviders()
    setIsNew(providers.length === 0)
    setCreatingNew(false)
    setEditingId(null)
    if (providers.length === 0) {
      setForm(blankDraft())
    }
    setShowKey(false)
    setTesting(false)
    setTestResult(null)
    setFormError('')
    setSaved(false)
    clearProviderError()
    // Reset only when the dialog opens; later provider updates must not wipe edits.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  useEffect(() => {
    if (!open || creatingNew || editingId) return
    const provider =
      providers.find((item) => item.id === selectedProviderId) ?? providers[0] ?? null
    if (provider) {
      setIsNew(false)
      setCreatingNew(false)
      setEditingId(provider.id)
      setForm(draftFromProvider(provider))
    }
  }, [open, creatingNew, editingId, providers, selectedProviderId])

  function selectProvider(provider: ProviderInfo) {
    setIsNew(false)
    setCreatingNew(false)
    setEditingId(provider.id)
    setForm(draftFromProvider(provider))
    setSelectedProviderId(provider.id)
    setTestResult(null)
    setFormError('')
    setSaved(false)
    setShowKey(false)
  }

  function startNew() {
    setIsNew(true)
    setCreatingNew(true)
    setEditingId(null)
    setForm(blankDraft())
    setTestResult(null)
    setFormError('')
    setSaved(false)
    setShowKey(false)
  }

  function validate() {
    if (!form.name.trim()) return '请填写 Provider 名称。'
    if (!form.baseUrl.trim()) return '请填写 Base URL。'
    if (!/^https?:\/\//i.test(form.baseUrl.trim())) {
      return 'Base URL 需要以 http:// 或 https:// 开头。'
    }
    if (!form.model.trim()) return '请填写模型名称。'
    if (isNew && !form.apiKey.trim()) return '新建 Provider 需要填写 API Key。'
    return ''
  }

  async function handleSave() {
    const error = validate()
    if (error) {
      setFormError(error)
      return
    }

    setSaving(true)
    setFormError('')
    setSaved(false)
    try {
      const provider = isNew
        ? await createProvider(form)
        : await updateProvider(editingId!, {
            name: form.name,
            protocol: form.protocol,
            baseUrl: form.baseUrl,
            model: form.model,
            apiKey: form.apiKey,
          })

      setIsNew(false)
      setCreatingNew(false)
      setEditingId(provider.id)
      setForm(draftFromProvider(provider))
      setSelectedProviderId(provider.id)
      setShowKey(false)
      setTestResult(null)
      setSaved(true)
      window.setTimeout(() => setSaved(false), 1800)
    } catch (error) {
      setFormError(error instanceof Error ? error.message : '保存失败，请稍后重试。')
    } finally {
      setSaving(false)
    }
  }

  async function handleTest() {
    if (!editingId) {
      setFormError('请先保存 Provider，再测试连接。')
      return
    }
    setTesting(true)
    setFormError('')
    setTestResult(null)
    try {
      const result = await testProvider(editingId)
      setTestResult(result)
    } catch (error) {
      setFormError(error instanceof Error ? error.message : '测试连接失败。')
    } finally {
      setTesting(false)
    }
  }

  async function handleDelete() {
    if (!editingId) return
    if (
      !window.confirm(
        '删除这个 Provider？已保存的会话仍会保留，但再次发送消息前需要配置 Provider。',
      )
    ) {
      return
    }
    try {
      await deleteProvider(editingId)
      const remaining = useSettingsStore.getState().providers
      const next = remaining.find((item) => item.is_default) ?? remaining[0] ?? null
      if (next) {
        selectProvider(next)
      } else {
        startNew()
      }
    } catch (error) {
      setFormError(error instanceof Error ? error.message : '删除失败。')
    }
  }

  async function handleRefresh() {
    clearProviderError()
    await Promise.all([loadProviders(), loadConversations(), loadPapers()])
  }

  async function handleClearConversations() {
    if (!window.confirm('清空全部会话与消息？此操作不可撤销。')) return
    await clearAllConversations()
    navigate('/')
  }

  return (
    <Dialog open={open} onOpenChange={(next) => (!next ? closeSettings() : undefined)}>
      <DialogContent className="flex max-h-[90dvh] max-w-2xl flex-col overflow-hidden p-0">
        <DialogHeader className="shrink-0 border-b border-border/60 p-6 pb-5">
          <div className="flex items-center gap-2">
            <DialogTitle>设置</DialogTitle>
            <Badge variant="outline" className="border-border/60 text-[9px] text-muted-foreground">
              阶段二
            </Badge>
          </div>
          <DialogDescription>
            Provider 由后端加密保存，会话与消息写入 PostgreSQL。API Key 不会回显明文。
          </DialogDescription>
        </DialogHeader>

        <div className="min-h-0 flex-1 space-y-6 overflow-y-auto p-6">
          <section className="space-y-3">
            <div className="flex items-start justify-between gap-4">
              <div>
                <h3 className="flex items-center gap-2 text-[13px] font-semibold">
                  <Server className="size-3.5 text-foreground/70" />
                  模型 Provider
                </h3>
                <p className="mt-1 text-[11px] leading-relaxed text-muted-foreground/65">
                  支持 Anthropic Messages API 与 OpenAI Chat Completions 兼容协议。
                </p>
              </div>
              <Button
                variant="ghost"
                size="sm"
                className="h-7 gap-1.5 text-[10.5px] text-muted-foreground"
                onClick={handleRefresh}
                disabled={providersLoading}
              >
                <RefreshCw className={cn('size-3.5', providersLoading && 'animate-spin')} />
                刷新
              </Button>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              {providers.map((provider) => (
                <button
                  key={provider.id}
                  type="button"
                  onClick={() => selectProvider(provider)}
                  className={cn(
                    'flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] transition-colors',
                    editingId === provider.id && !isNew
                      ? 'border-foreground/25 bg-accent text-accent-foreground'
                      : 'border-border/60 bg-background/30 text-muted-foreground hover:border-border hover:text-foreground',
                  )}
                >
                  <span className="font-medium">{provider.name}</span>
                  <span className="text-[9px] opacity-60">{protocolLabel(provider.protocol)}</span>
                  {provider.is_default ? (
                    <span className="rounded bg-foreground/10 px-1 text-[8px]">默认</span>
                  ) : null}
                </button>
              ))}
              <button
                type="button"
                onClick={startNew}
                className={cn(
                  'flex items-center gap-1 rounded-lg border border-dashed px-2.5 py-1.5 text-[11px] transition-colors',
                  isNew
                    ? 'border-foreground/25 bg-accent text-accent-foreground'
                    : 'border-border/60 text-muted-foreground hover:border-border hover:text-foreground',
                )}
              >
                <Plus className="size-3" />
                新建
              </button>
            </div>

            {providerError ? (
              <p className="flex items-start gap-1.5 rounded-lg border border-destructive/20 bg-destructive/5 px-3 py-2 text-[10.5px] text-destructive">
                <AlertCircle className="mt-0.5 size-3 shrink-0" />
                {providerError}
              </p>
            ) : null}

            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="名称">
                <Input
                  value={form.name}
                  onChange={(event) => setForm((prev) => ({ ...prev, name: event.target.value }))}
                  placeholder="例如：我的 Anthropic"
                />
              </Field>
              <Field label="协议">
                <select
                  value={form.protocol}
                  onChange={(event) =>
                    setForm((prev) => ({
                      ...prev,
                      protocol: event.target.value as ProviderProtocol,
                    }))
                  }
                  className="h-9 w-full rounded-lg border border-input bg-transparent px-3 text-sm text-foreground outline-none transition-colors focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/20"
                >
                  {PROTOCOL_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </Field>
            </div>

            <p className="-mt-1 text-[10px] text-muted-foreground/55">{protocolMeta.hint}</p>

            <Field label="Base URL">
              <Input
                value={form.baseUrl}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, baseUrl: event.target.value }))
                }
                placeholder={protocolMeta.baseUrl}
                spellCheck={false}
                autoComplete="off"
              />
            </Field>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="block space-y-1.5">
                <span className="text-[10.5px] font-medium text-muted-foreground/75">API Key</span>
                <div className="relative">
                  <KeyRound className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground/50" />
                  <Input
                    type={showKey ? 'text' : 'password'}
                    value={form.apiKey}
                    onChange={(event) =>
                      setForm((prev) => ({ ...prev, apiKey: event.target.value }))
                    }
                    placeholder={
                      editingProvider
                        ? `已配置：${editingProvider.api_key_masked}（留空不修改）`
                        : 'sk-…'
                    }
                    spellCheck={false}
                    autoComplete="off"
                    aria-label="API Key"
                    className="pl-8 pr-9"
                  />
                  <button
                    type="button"
                    onClick={() => setShowKey((value) => !value)}
                    className="absolute right-1.5 top-1/2 flex size-6 -translate-y-1/2 items-center justify-center rounded text-muted-foreground/55 hover:text-foreground"
                    aria-label={showKey ? '隐藏 API Key' : '显示 API Key'}
                  >
                    {showKey ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />}
                  </button>
                </div>
              </div>
              <Field label="模型名称">
                <Input
                  value={form.model}
                  onChange={(event) =>
                    setForm((prev) => ({ ...prev, model: event.target.value }))
                  }
                  placeholder={protocolMeta.model}
                  spellCheck={false}
                  autoComplete="off"
                />
              </Field>
            </div>

            <div className="flex items-start gap-2 rounded-lg border border-border/60 bg-muted/30 px-3 py-2">
              <ShieldAlert className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" />
              <p className="text-[10px] leading-relaxed text-muted-foreground/65">
                API Key 只保存在后端加密存储中，接口只返回掩码。编辑时留空会保留原 Key。
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                className="gap-1.5"
                onClick={handleTest}
                disabled={testing || saving || isNew}
              >
                {testing ? (
                  <Loader2 className="size-3.5 animate-spin" />
                ) : (
                  <Sparkles className="size-3.5 text-foreground/60" />
                )}
                {testing ? '测试中…' : '测试连接'}
              </Button>
              {!isNew && editingId ? (
                <Button
                  variant="ghost"
                  size="sm"
                  className="gap-1.5 text-[11px] text-destructive hover:bg-destructive/10"
                  onClick={handleDelete}
                  disabled={saving || testing}
                >
                  <Trash2 className="size-3.5" />
                  删除 Provider
                </Button>
              ) : null}
              <span className="text-[10px] text-muted-foreground/45">
                {editingProvider ? `已保存：${editingProvider.api_key_masked}` : '新建后需保存才能测试'}
              </span>
            </div>

            {testResult ? (
              <div
                className={cn(
                  'flex items-start gap-2 rounded-lg border px-3 py-2 text-[10.5px] leading-relaxed',
                  testResult.ok
                    ? 'border-border/60 bg-muted/30 text-foreground'
                    : 'border-destructive/20 bg-destructive/5 text-destructive',
                )}
              >
                {testResult.ok ? (
                  <CheckCircle2 className="mt-0.5 size-3.5 shrink-0" />
                ) : (
                  <AlertCircle className="mt-0.5 size-3.5 shrink-0" />
                )}
                <span>
                  {testResult.message}
                  {testResult.ok ? `（${testResult.latency_ms}ms）` : ''}
                </span>
              </div>
            ) : null}

            {formError ? (
              <p className="flex items-center gap-1.5 text-[10.5px] text-destructive">
                <AlertCircle className="size-3" />
                {formError}
              </p>
            ) : null}
          </section>

          <EmbeddingSettings />

          <section className="space-y-3 border-t border-border/60 pt-5">
            <div>
              <h3 className="text-[13px] font-semibold">外观</h3>
              <p className="mt-1 text-[11px] text-muted-foreground/65">
                主题会保存在本机，下次打开自动恢复。
              </p>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <ThemeButton
                active={theme === 'dark'}
                icon={Moon}
                label="深色"
                onClick={() => setTheme('dark')}
              />
              <ThemeButton
                active={theme === 'light'}
                icon={Sun}
                label="浅色"
                onClick={() => setTheme('light')}
              />
            </div>
          </section>

          <section className="space-y-3 border-t border-border/60 pt-5">
            <div>
              <h3 className="flex items-center gap-2 text-[13px] font-semibold">
                <Database className="size-3.5 text-foreground/70" />
                服务端数据
              </h3>
              <p className="mt-1 text-[11px] leading-relaxed text-muted-foreground/65">
                会话、消息与论文元数据保存在 PostgreSQL；Provider 密钥由后端加密。PDF
                文件位于{' '}
                <code className="rounded bg-muted px-1 py-0.5 font-mono text-[10px]">
                  ./data/files
                </code>
                。
              </p>
            </div>
            <div className="grid grid-cols-3 gap-2">
              <div className="rounded-lg border border-border/60 bg-background/30 px-3 py-2">
                <div className="text-[9px] uppercase tracking-wider text-muted-foreground/50">
                  会话
                </div>
                <div className="mt-0.5 text-[15px] font-semibold tabular-nums">
                  {conversations.length}
                </div>
              </div>
              <div className="rounded-lg border border-border/60 bg-background/30 px-3 py-2">
                <div className="text-[9px] uppercase tracking-wider text-muted-foreground/50">
                  消息
                </div>
                <div className="mt-0.5 text-[15px] font-semibold tabular-nums">{messageCount}</div>
              </div>
              <div className="rounded-lg border border-border/60 bg-background/30 px-3 py-2">
                <div className="text-[9px] uppercase tracking-wider text-muted-foreground/50">
                  论文
                </div>
                <div className="mt-0.5 text-[15px] font-semibold tabular-nums">{paperCount}</div>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="outline"
                size="sm"
                className="gap-1.5 text-[11px]"
                onClick={handleClearConversations}
                disabled={conversationLoading || conversations.length === 0}
              >
                <Trash2 className="size-3.5" />
                清空全部会话
              </Button>
              <Button
                variant="ghost"
                size="sm"
                className="gap-1.5 text-[11px] text-muted-foreground"
                onClick={handleRefresh}
              >
                <RefreshCw className="size-3.5" />
                刷新数据
              </Button>
            </div>
          </section>
        </div>

        <DialogFooter className="shrink-0 border-t border-border/60 p-4 px-6">
          <div className="mr-auto hidden items-center gap-2 sm:flex">
            <Badge variant="outline" className="border-border/60 text-[9px] text-muted-foreground/60">
              阶段二
            </Badge>
            <span className="text-[10px] text-muted-foreground/50">保存后立即生效</span>
          </div>
          <Button variant="ghost" size="sm" onClick={closeSettings}>
            关闭
          </Button>
          <Button
            size="sm"
            className="min-w-[96px] gap-1.5"
            onClick={handleSave}
            disabled={saving || testing}
          >
            {saving ? (
              <Loader2 className="size-3.5 animate-spin" />
            ) : saved ? (
              <Check className="size-3.5" />
            ) : null}
            {saving ? '保存中…' : saved ? '已保存' : isNew ? '创建 Provider' : '保存配置'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block space-y-1.5">
      <span className="text-[10.5px] font-medium text-muted-foreground/75">{label}</span>
      {children}
    </label>
  )
}

function ThemeButton({
  active,
  icon: Icon,
  label,
  onClick,
}: {
  active: boolean
  icon: typeof Moon
  label: string
  onClick: () => void
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        'flex items-center gap-2 rounded-xl border px-3 py-2.5 text-left transition-colors',
        active
          ? 'border-foreground/20 bg-accent text-foreground'
          : 'border-border/60 bg-background/20 text-muted-foreground hover:border-border hover:bg-accent/30',
      )}
    >
      <Icon className={cn('size-4', active ? 'text-foreground' : 'text-muted-foreground/60')} />
      <span className="text-[11.5px] font-medium">{label}</span>
      {active ? <Check className="ml-auto size-3.5 text-foreground" /> : null}
    </button>
  )
}
