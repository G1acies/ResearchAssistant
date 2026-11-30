import { useEffect, useState, type FormEvent } from 'react'
import {
  AlertCircle,
  Check,
  Database,
  Loader2,
  Pencil,
  Plus,
  RefreshCw,
  Trash2,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import { useEmbeddingStore } from '@/stores/embedding-store'
import { usePaperStore } from '@/stores/paper-store'
import type {
  EmbeddingConfigDraft,
  EmbeddingConfigInfo,
  EmbeddingTestResult,
} from '@/types'

const BLANK_DRAFT: EmbeddingConfigDraft = {
  name: '',
  baseUrl: '',
  apiKey: '',
  model: '',
  batchSize: 10,
}

export function EmbeddingSettings() {
  const configs = useEmbeddingStore((state) => state.configs)
  const loading = useEmbeddingStore((state) => state.loading)
  const loaded = useEmbeddingStore((state) => state.loaded)
  const error = useEmbeddingStore((state) => state.error)
  const loadConfigs = useEmbeddingStore((state) => state.loadConfigs)
  const createConfig = useEmbeddingStore((state) => state.createConfig)
  const updateConfig = useEmbeddingStore((state) => state.updateConfig)
  const deleteConfig = useEmbeddingStore((state) => state.deleteConfig)
  const testConfig = useEmbeddingStore((state) => state.testConfig)
  const clearError = useEmbeddingStore((state) => state.clearError)

  const papers = usePaperStore((state) => state.papers)
  const indexAll = usePaperStore((state) => state.indexAll)

  const [adding, setAdding] = useState(false)
  const [editing, setEditing] = useState<EmbeddingConfigInfo | null>(null)
  const [draft, setDraft] = useState<EmbeddingConfigDraft>(BLANK_DRAFT)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [testResult, setTestResult] = useState<EmbeddingTestResult | null>(null)
  const [formError, setFormError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    if (!loaded) void loadConfigs()
  }, [loaded, loadConfigs])

  function startNew() {
    setAdding(true)
    setEditing(null)
    setDraft(BLANK_DRAFT)
    setFormError('')
    setTestResult(null)
    setNotice('')
  }

  function startEdit(config: EmbeddingConfigInfo) {
    setAdding(false)
    setEditing(config)
    setDraft({
      name: config.name,
      baseUrl: config.base_url,
      apiKey: '',
      model: config.model,
      batchSize: config.batch_size,
    })
    setFormError('')
    setTestResult(null)
    setNotice('')
  }

  function cancelForm() {
    setAdding(false)
    setEditing(null)
    setDraft(BLANK_DRAFT)
    setFormError('')
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError('')
    setNotice('')

    if (!draft.name.trim() || !draft.baseUrl.trim() || !draft.model.trim()) {
      setFormError('请填写名称、Base URL 和模型名称。')
      return
    }
    if (adding && !draft.apiKey.trim()) {
      setFormError('新建 Embedding 配置需要填写 API Key。')
      return
    }

    setSaving(true)
    try {
      if (adding) {
        await createConfig(draft)
        setNotice('Embedding 配置已保存。请在论文库中重建索引。')
      } else if (editing) {
        await updateConfig(editing.id, draft)
        setNotice('Embedding 配置已更新。模型或维度变化后需要重建索引。')
      }
      setAdding(false)
      setEditing(null)
      setDraft(BLANK_DRAFT)
    } catch (reason) {
      setFormError(reason instanceof Error ? reason.message : '保存失败。')
    } finally {
      setSaving(false)
    }
  }

  async function handleTest(config: EmbeddingConfigInfo) {
    setTesting(true)
    setTestResult(null)
    setFormError('')
    try {
      setTestResult(await testConfig(config.id))
    } catch (reason) {
      setFormError(reason instanceof Error ? reason.message : '测试失败。')
    } finally {
      setTesting(false)
    }
  }

  async function handleDelete(config: EmbeddingConfigInfo) {
    if (!window.confirm(`删除 Embedding 配置「${config.name}」？已生成的向量会被删除。`)) {
      return
    }
    try {
      await deleteConfig(config.id)
      setNotice('配置已删除。未配置 Embedding 时仍可使用全文检索。')
    } catch {
      // The store surfaces the error.
    }
  }

  async function handleMakeDefault(config: EmbeddingConfigInfo) {
    try {
      await updateConfig(config.id, { isDefault: true })
      setNotice('默认 Embedding 已切换。请重建索引以生成新模型的向量。')
    } catch {
      // The store surfaces the error.
    }
  }

  async function handleIndexAll() {
    const count = papers.filter((paper) => paper.parsed_at).length
    if (!count) {
      setNotice('论文库中没有已解析的论文。')
      return
    }
    if (!window.confirm(`为 ${count} 篇已解析论文重建索引？`)) return
    try {
      const queued = await indexAll()
      setNotice(`已提交 ${queued} 篇论文的索引任务。`)
    } catch {
      setFormError('批量索引失败，请查看论文库错误提示。')
    }
  }

  return (
    <section className="space-y-3 border-t border-border/60 pt-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="flex items-center gap-2 text-[13px] font-semibold">
            <Database className="size-3.5 text-foreground/70" />
            Embedding 与知识库索引
            <Badge variant="outline" className="border-border/60 text-[9px]">
              阶段二
            </Badge>
          </h3>
          <p className="mt-1 text-[11px] leading-relaxed text-muted-foreground/65">
            用于论文分块向量化，支持 OpenAI 兼容的 <code className="rounded bg-muted px-1 py-0.5 font-mono text-[10px]">/embeddings</code>。
            未配置时仍可使用全文检索。
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          <Button
            variant="ghost"
            size="sm"
            className="h-7 gap-1.5 text-[10.5px] text-muted-foreground"
            onClick={() => void loadConfigs()}
            disabled={loading}
          >
            <RefreshCw className={cn('size-3.5', loading && 'animate-spin')} />
            刷新
          </Button>
          <Button size="sm" className="h-7 gap-1.5 text-[10.5px]" onClick={startNew}>
            <Plus className="size-3.5" />
            新建
          </Button>
        </div>
      </div>

      {error ? (
        <div className="flex items-start gap-2 rounded-lg border border-destructive/20 bg-destructive/5 px-3 py-2 text-[10.5px] text-destructive">
          <AlertCircle className="mt-0.5 size-3.5 shrink-0" />
          <span className="min-w-0 flex-1">{error}</span>
          <Button
            variant="ghost"
            size="sm"
            className="h-6 px-2 text-[10px] text-destructive hover:bg-destructive/10"
            onClick={clearError}
          >
            关闭
          </Button>
        </div>
      ) : null}

      {notice ? (
        <div className="flex items-center gap-2 rounded-lg border border-border/60 bg-muted/40 px-3 py-2 text-[10.5px] text-muted-foreground">
          <Check className="size-3.5 shrink-0" />
          <span className="min-w-0 flex-1">{notice}</span>
        </div>
      ) : null}

      {configs.length === 0 && !adding ? (
        <div className="rounded-xl border border-dashed border-border/60 px-4 py-6 text-center">
          <Database className="mx-auto size-5 text-muted-foreground/40" />
          <p className="mt-2 text-[11.5px] font-medium text-muted-foreground">
            还没有 Embedding 配置
          </p>
          <p className="mt-1 text-[10.5px] leading-relaxed text-muted-foreground/60">
            配置后可以生成向量索引；不配置也可以使用全文检索。
          </p>
        </div>
      ) : null}

      <div className="space-y-1.5">
        {configs.map((config) => (
          <div
            key={config.id}
            className="rounded-xl border border-border/60 bg-background/30 px-3 py-2.5"
          >
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11.5px] font-medium">{config.name}</span>
              {config.is_default ? (
                <Badge variant="default" className="text-[9px]">
                  默认
                </Badge>
              ) : (
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-5 px-1.5 text-[9px] text-muted-foreground/60"
                  onClick={() => void handleMakeDefault(config)}
                >
                  设为默认
                </Button>
              )}
              <span className="ml-auto text-[9.5px] tabular-nums text-muted-foreground/50">
                {config.dimensions} dims · batch {config.batch_size}
              </span>
            </div>
            <div className="mt-0.5 truncate text-[10px] text-muted-foreground/60">
              {config.model} · {config.base_url}
            </div>
            <div className="mt-1 flex items-center gap-1.5">
              <span className="mr-auto font-mono text-[9.5px] text-muted-foreground/40">
                {config.api_key_masked}
              </span>
              <Button
                variant="ghost"
                size="sm"
                className="h-6 gap-1 px-2 text-[10px] text-muted-foreground"
                onClick={() => void handleTest(config)}
                disabled={testing}
              >
                {testing ? (
                  <Loader2 className="size-3 animate-spin" />
                ) : (
                  <RefreshCw className="size-3" />
                )}
                测试连接
              </Button>
              <Button
                variant="ghost"
                size="sm"
                className="h-6 gap-1 px-2 text-[10px] text-muted-foreground"
                onClick={() => startEdit(config)}
              >
                <Pencil className="size-3" />
                编辑
              </Button>
              <Button
                variant="ghost"
                size="sm"
                className="h-6 gap-1 px-2 text-[10px] text-destructive/80 hover:bg-destructive/10"
                onClick={() => void handleDelete(config)}
              >
                <Trash2 className="size-3" />
                删除
              </Button>
            </div>
          </div>
        ))}
      </div>

      {testResult ? (
        <div
          className={cn(
            'rounded-lg border px-3 py-2 text-[10.5px]',
            testResult.ok
              ? 'border-border/60 bg-muted/40 text-muted-foreground'
              : 'border-destructive/20 bg-destructive/5 text-destructive',
          )}
        >
          {testResult.ok
            ? `连接成功 · ${testResult.dimensions} 维 · ${testResult.latency_ms} ms`
            : testResult.message}
        </div>
      ) : null}

      {adding || editing ? (
        <form
          onSubmit={submit}
          className="space-y-2 rounded-xl border border-border/60 bg-background/30 p-3"
        >
          <div className="grid gap-2 sm:grid-cols-2">
            <Input
              value={draft.name}
              onChange={(event) => setDraft((value) => ({ ...value, name: event.target.value }))}
              placeholder="配置名称"
              className="h-8 text-[11px]"
              aria-label="Embedding 配置名称"
            />
            <Input
              value={draft.model}
              onChange={(event) => setDraft((value) => ({ ...value, model: event.target.value }))}
              placeholder="模型名称，例如 text-embedding-v3"
              className="h-8 text-[11px]"
              aria-label="Embedding 模型名称"
            />
          </div>
          <Input
            value={draft.baseUrl}
            onChange={(event) => setDraft((value) => ({ ...value, baseUrl: event.target.value }))}
            placeholder="Base URL，例如 https://api.openai.com/v1"
            className="h-8 text-[11px]"
            aria-label="Embedding Base URL"
          />
          <div className="grid gap-2 sm:grid-cols-[1fr_120px]">
            <Input
              value={draft.apiKey}
              onChange={(event) => setDraft((value) => ({ ...value, apiKey: event.target.value }))}
              placeholder={editing ? 'API Key（留空不修改）' : 'API Key'}
              type="password"
              className="h-8 text-[11px]"
              aria-label="Embedding API Key"
            />
            <Input
              value={String(draft.batchSize)}
              onChange={(event) => {
                const value = Number(event.target.value)
                setDraft((current) => ({
                  ...current,
                  batchSize: Number.isFinite(value) && value > 0 ? value : 1,
                }))
              }}
              type="number"
              min={1}
              max={2048}
              placeholder="Batch size"
              className="h-8 text-[11px]"
              aria-label="Embedding 批量大小"
            />
          </div>
          {formError ? (
            <div className="text-[10.5px] text-destructive">{formError}</div>
          ) : null}
          <div className="flex items-center justify-end gap-1.5 pt-1">
            <Button type="button" variant="ghost" size="sm" onClick={cancelForm}>
              取消
            </Button>
            <Button type="submit" size="sm" disabled={saving}>
              {saving ? <Loader2 className="size-3.5 animate-spin" /> : null}
              {saving ? '测试并保存中…' : '保存'}
            </Button>
          </div>
        </form>
      ) : null}

      <div className="flex flex-wrap items-center gap-2 border-t border-border/50 pt-3">
        <p className="min-w-0 flex-1 text-[10px] leading-relaxed text-muted-foreground/55">
          更换 Embedding 模型或切换默认配置后，需要重建索引才能用于向量检索。
        </p>
        <Button
          variant="outline"
          size="sm"
          className="h-7 gap-1.5 text-[10.5px]"
          onClick={() => void handleIndexAll()}
          disabled={papers.length === 0}
        >
          <Database className="size-3.5" />
          重建全部索引
        </Button>
      </div>
    </section>
  )
}
