import { useState } from 'react'
import { Check, Copy, Loader2, Save } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { workspaceApi } from '@/lib/api'
import { useSettingsStore } from '@/stores/settings-store'
import { useWorkspaceStore } from '@/stores/workspace-store'

function suggestedFilename(language?: string) {
  const stamp = new Date().toISOString().slice(0, 16).replace(/[-:T]/g, '')
  const normalized = (language ?? '').toLowerCase()
  if (['python', 'py', 'python3'].includes(normalized)) return `experiment_${stamp}.py`
  if (['bash', 'sh', 'shell'].includes(normalized)) return `run_${stamp}.sh`
  return `snippet_${stamp}.txt`
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : String(error)
}

export function CodeBlock({ code, language }: { code: string; language?: string }) {
  const activeWorkspaceId = useWorkspaceStore((state) => state.activeWorkspaceId)
  const [copied, setCopied] = useState(false)
  const [saving, setSaving] = useState(false)
  const [savedPath, setSavedPath] = useState('')
  const [error, setError] = useState('')

  async function copyCode() {
    try {
      await navigator.clipboard.writeText(code)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1500)
    } catch {
      // Clipboard permissions may be unavailable.
    }
  }

  async function saveToWorkspace() {
    const path = window.prompt(
      '保存到工作区，文件名（可带目录）：',
      suggestedFilename(language),
    )
    const cleaned = path?.trim()
    if (!cleaned) return

    setSaving(true)
    setError('')
    try {
      const file = await workspaceApi.write(cleaned, code, activeWorkspaceId)
      setSavedPath(file.path)
      useWorkspaceStore.getState().requestOpenFile(file.path)
      useSettingsStore.getState().setWorkspaceOpen(true)
      window.setTimeout(() => setSavedPath(''), 4000)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="my-3 overflow-hidden rounded-xl border border-border/60 bg-muted/25">
      <div className="flex items-center gap-1.5 border-b border-border/50 bg-background/40 px-2.5 py-1.5">
        <span className="font-mono text-[9.5px] uppercase tracking-wide text-muted-foreground/55">
          {language || 'code'}
        </span>
        <div className="ml-auto flex items-center gap-0.5">
          <Button
            variant="ghost"
            size="icon-sm"
            className="size-6 text-muted-foreground"
            onClick={() => void copyCode()}
            aria-label="复制代码"
          >
            {copied ? <Check className="size-3" /> : <Copy className="size-3" />}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            className="h-6 gap-1 px-1.5 text-[9.5px] text-muted-foreground hover:text-foreground"
            onClick={() => void saveToWorkspace()}
            disabled={saving}
            title="写入当前工作区，随后在代码面板运行"
          >
            {saving ? <Loader2 className="size-3 animate-spin" /> : <Save className="size-3" />}
            保存到工作区
          </Button>
        </div>
      </div>

      <pre className="overflow-x-auto px-3 py-2.5 font-mono text-[11.5px] leading-relaxed text-foreground/85">
        <code>{code}</code>
      </pre>

      {savedPath ? (
        <div className="flex items-center gap-1.5 border-t border-border/50 bg-background/50 px-3 py-1.5 text-[10px] text-muted-foreground">
          <Check className="size-3" />
          已保存到 <code className="font-mono">{savedPath}</code>，正在打开代码面板。
        </div>
      ) : null}

      {error ? (
        <div className="border-t border-destructive/20 bg-destructive/5 px-3 py-2 text-[10.5px] text-destructive">
          {error}
        </div>
      ) : null}
    </div>
  )
}
