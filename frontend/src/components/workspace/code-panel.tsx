import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AlertTriangle,
  Check,
  Copy,
  Database,
  FileCode2,
  FolderOpen,
  Loader2,
  Pencil,
  Play,
  Plus,
  RefreshCw,
  Save,
  Trash2,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { datasetsApi, workspaceApi } from '@/lib/api'
import { cn } from '@/lib/utils'
import { useWorkspaceStore } from '@/stores/workspace-store'
import type { DatasetInfo, WorkspaceFile, WorkspaceRunResult } from '@/types'

function formatBytes(size: number) {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}

function defaultCommand(path: string) {
  if (!path) return ''
  if (path.endsWith('.py')) return `python ${path}`
  if (path.endsWith('.sh')) return `bash ${path}`
  return ''
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : String(error)
}

interface CodePanelProps {
  initialPath?: string | null
  workspaceId?: string | null
  onWorkspaceChange?: (workspaceId: string) => void
}

export function CodePanel({
  initialPath,
  workspaceId,
  onWorkspaceChange,
}: CodePanelProps) {
  const outputRef = useRef<HTMLDivElement>(null)
  const clearOpenFile = useWorkspaceStore((state) => state.clearOpenFile)
  const workspaces = useWorkspaceStore((state) => state.workspaces)
  const createWorkspace = useWorkspaceStore((state) => state.createWorkspace)
  const renameWorkspace = useWorkspaceStore((state) => state.renameWorkspace)
  const deleteWorkspace = useWorkspaceStore((state) => state.deleteWorkspace)
  const activeWorkspace = workspaces.find((workspace) => workspace.id === workspaceId)
  const activeWorkspacePath = activeWorkspace
    ? (activeWorkspace.display_path ??
      `./data/workspace/${activeWorkspace.id}`)
    : null
  const [files, setFiles] = useState<WorkspaceFile[]>([])
  const [selectedPath, setSelectedPath] = useState('')
  const [content, setContent] = useState('')
  const [savedContent, setSavedContent] = useState('')
  const [command, setCommand] = useState('')
  const [timeoutSeconds, setTimeoutSeconds] = useState(120)
  const [disableCuda, setDisableCuda] = useState(false)
  const [creating, setCreating] = useState(false)
  const [newPath, setNewPath] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [running, setRunning] = useState(false)
  const [result, setResult] = useState<WorkspaceRunResult | null>(null)
  const [error, setError] = useState('')
  const [datasets, setDatasets] = useState<DatasetInfo | null>(null)
  const [datasetsLoading, setDatasetsLoading] = useState(true)
  const [copiedPath, setCopiedPath] = useState('')

  const dirty = selectedPath.length > 0 && content !== savedContent

  const refresh = useCallback(async () => {
    setLoading(true)
    try {
      const next = await workspaceApi.files(workspaceId)
      setFiles(next)
      setError('')
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [workspaceId])

  useEffect(() => {
    setSelectedPath('')
    setContent('')
    setSavedContent('')
    setCommand('')
    setResult(null)
    setError('')
    void refresh()
  }, [workspaceId, refresh])

  useEffect(() => {
    let cancelled = false
    datasetsApi
      .list()
      .then((info) => {
        if (!cancelled) {
          setDatasets(info)
          setDatasetsLoading(false)
        }
      })
      .catch(() => {
        if (!cancelled) {
          setDatasets(null)
          setDatasetsLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (!initialPath) return
    void openFile(initialPath).finally(clearOpenFile)
  }, [initialPath, clearOpenFile])

  async function copyDatasetPath(path: string) {
    try {
      await navigator.clipboard.writeText(path)
      setCopiedPath(path)
      window.setTimeout(() => setCopiedPath(''), 1500)
    } catch {
      // Clipboard permissions may be unavailable.
    }
  }

  function selectWorkspace(next: string) {
    if (!next || next === workspaceId) return
    if (dirty && !window.confirm('当前文件有未保存修改，切换工作区？')) return
    onWorkspaceChange?.(next)
  }

  async function createNewWorkspace() {
    const name = window.prompt('新建工作区名称', '新工作区')
    const cleaned = name?.trim()
    if (!cleaned) return
    try {
      const workspace = await createWorkspace(cleaned)
      onWorkspaceChange?.(workspace.id)
      setError('')
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  async function renameActiveWorkspace() {
    if (!activeWorkspace) return
    const name = window.prompt('重命名工作区', activeWorkspace.name)
    const cleaned = name?.trim()
    if (!cleaned || cleaned === activeWorkspace.name) return
    try {
      await renameWorkspace(activeWorkspace.id, cleaned)
      setError('')
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  async function deleteActiveWorkspace() {
    if (!activeWorkspace || activeWorkspace.is_default) return
    if (
      !window.confirm(
        `删除工作区「${activeWorkspace.name}」？\n\n` +
          '目录和文件会被删除，关联会话会迁移到默认工作区。',
      )
    ) {
      return
    }
    try {
      const fallback = await deleteWorkspace(activeWorkspace.id)
      if (fallback) onWorkspaceChange?.(fallback.id)
      setError('')
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  async function openFile(path: string) {
    if (!path) {
      setSelectedPath('')
      setContent('')
      setSavedContent('')
      setCommand('')
      setResult(null)
      return
    }
    if (dirty && !window.confirm('当前文件有未保存修改，继续打开其他文件？')) {
      return
    }
    try {
      const file = await workspaceApi.read(path, workspaceId)
      setSelectedPath(file.path)
      setContent(file.content)
      setSavedContent(file.content)
      setCommand(defaultCommand(file.path))
      setResult(null)
      setError('')
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  async function saveFile() {
    if (!selectedPath) return
    setSaving(true)
    try {
      const file = await workspaceApi.write(selectedPath, content, workspaceId)
      setSavedContent(file.content)
      setError('')
      await refresh()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  async function createFile() {
    const path = newPath.trim()
    if (!path) return
    try {
      const file = await workspaceApi.write(path, '', workspaceId)
      setCreating(false)
      setNewPath('')
      await refresh()
      setSelectedPath(file.path)
      setContent(file.content)
      setSavedContent(file.content)
      setCommand(defaultCommand(file.path))
      setResult(null)
      setError('')
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  async function deleteFile() {
    if (!selectedPath) return
    if (!window.confirm(`删除 ${selectedPath}？`)) return
    try {
      await workspaceApi.remove(selectedPath, workspaceId)
      setSelectedPath('')
      setContent('')
      setSavedContent('')
      setCommand('')
      setResult(null)
      setError('')
      await refresh()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  async function runCommand() {
    const trimmed = command.trim()
    if (!trimmed) return
    const effectiveCommand = disableCuda
      ? `CUDA_VISIBLE_DEVICES= ${trimmed}`
      : trimmed
    setRunning(true)
    setResult(null)
    setError('')
    try {
      const next = await workspaceApi.run(
        effectiveCommand,
        timeoutSeconds,
        workspaceId,
      )
      setResult(next)
      window.setTimeout(() => {
        outputRef.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
      }, 50)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setRunning(false)
    }
  }

  return (
    <div className="space-y-2.5 p-3">
      <section className="rounded-xl border border-border/60 bg-card/40 p-2.5">
        <div className="flex items-center gap-1.5">
          <FolderOpen className="size-3.5 shrink-0 text-muted-foreground/60" />
          <select
            value={workspaceId ?? ''}
            onChange={(event) => selectWorkspace(event.target.value)}
            className="h-7 min-w-0 flex-1 rounded-md border border-border/60 bg-background/60 px-2 text-[11px] outline-none focus-visible:ring-1 focus-visible:ring-ring"
            aria-label="切换工作区"
          >
            {workspaces.length === 0 ? (
              <option value="">默认工作区</option>
            ) : (
              workspaces.map((workspace) => (
                <option key={workspace.id} value={workspace.id}>
                  {workspace.name}
                  {workspace.is_default ? '（默认）' : ''}
                </option>
              ))
            )}
          </select>
          <Button
            variant="ghost"
            size="icon-sm"
            className="size-7 shrink-0 text-muted-foreground"
            onClick={() => void createNewWorkspace()}
            aria-label="新建工作区"
          >
            <Plus className="size-3.5" />
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            className="size-7 shrink-0 text-muted-foreground"
            onClick={() => void renameActiveWorkspace()}
            disabled={!activeWorkspace}
            aria-label="重命名工作区"
          >
            <Pencil className="size-3.5" />
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            className="size-7 shrink-0 text-muted-foreground hover:text-destructive"
            onClick={() => void deleteActiveWorkspace()}
            disabled={!activeWorkspace || activeWorkspace.is_default}
            aria-label="删除工作区"
          >
            <Trash2 className="size-3.5" />
          </Button>
        </div>
        {activeWorkspacePath ? (
          <div
            className="mt-1 truncate font-mono text-[8.5px] text-muted-foreground/45"
            title={activeWorkspace?.root ?? activeWorkspacePath}
          >
            {activeWorkspacePath}
          </div>
        ) : null}
      </section>

      <div className="flex items-start gap-2 rounded-lg border border-border/60 bg-muted/30 px-2.5 py-2 text-[10px] leading-relaxed text-muted-foreground">
        <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
        <span>
          第一版为本地执行，不是沙箱。命令以当前后端进程用户身份运行，请只执行你信任的代码。
        </span>
      </div>

      <section className="rounded-xl border border-border/60 bg-card/40 p-2.5">
        <div className="flex items-center gap-1.5">
          <Database className="size-3.5 text-muted-foreground/60" />
          <span className="text-[10.5px] font-medium">数据集</span>
          <span className="ml-auto text-[8.5px] text-muted-foreground/45">RA_DATASET_DIR</span>
        </div>

        {datasetsLoading ? (
          <div className="mt-1 text-[9.5px] text-muted-foreground/45">读取中…</div>
        ) : datasets === null ? (
          <div className="mt-1 text-[9.5px] leading-relaxed text-muted-foreground/50">
            无法读取数据集信息，请确认后端已重启并包含 `/api/datasets`。
          </div>
        ) : datasets.exists ? (
          <>
            <div className="mt-1 flex items-center gap-1">
              <code className="min-w-0 flex-1 truncate rounded bg-background/60 px-1.5 py-1 font-mono text-[9px] text-muted-foreground">
                {datasets.root}
              </code>
              <Button
                variant="ghost"
                size="icon-sm"
                className="size-6 shrink-0 text-muted-foreground"
                onClick={() => void copyDatasetPath(datasets.root)}
                aria-label="复制数据集根目录"
              >
                {copiedPath === datasets.root ? (
                  <Check className="size-3" />
                ) : (
                  <Copy className="size-3" />
                )}
              </Button>
            </div>
            <div className="mt-1 space-y-0.5">
              {datasets.entries.length === 0 ? (
                <div className="text-[9.5px] text-muted-foreground/45">目录为空</div>
              ) : (
                datasets.entries.map((entry) => (
                  <button
                    key={entry.path}
                    type="button"
                    onClick={() => void copyDatasetPath(entry.path)}
                    title={`点击复制路径：${entry.path}`}
                    className="flex w-full items-center gap-1 rounded px-1 py-0.5 text-left text-[9.5px] hover:bg-accent/40"
                  >
                    <span className="truncate text-foreground/80">{entry.name}</span>
                    <span className="ml-auto shrink-0 tabular-nums text-muted-foreground/45">
                      {entry.file_count} 文件 · {formatBytes(entry.size)}
                    </span>
                    {copiedPath === entry.path ? (
                      <Check className="size-2.5 shrink-0 text-foreground/60" />
                    ) : null}
                  </button>
                ))
              )}
            </div>
            <div className="mt-1 text-[8.5px] leading-relaxed text-muted-foreground/50">
              代码中读取 <code className="font-mono">os.environ["RA_DATASET_DIR"]</code>；
              数据集目录约定只读。
            </div>
          </>
        ) : (
          <div className="mt-1 text-[9.5px] leading-relaxed text-muted-foreground/50">
            未找到数据集目录：<code className="font-mono">{datasets.root}</code>
          </div>
        )}
      </section>

      <section className="rounded-xl border border-border/60 bg-card/40 p-2.5">
        <div className="flex items-center gap-1.5">
          <select
            value={selectedPath}
            onChange={(event) => void openFile(event.target.value)}
            className="h-7 min-w-0 flex-1 rounded-md border border-border/60 bg-background/60 px-2 text-[11px] outline-none focus-visible:ring-1 focus-visible:ring-ring"
          >
            <option value="">选择文件…</option>
            {files.map((file) => (
              <option key={file.path} value={file.path}>
                {file.path} ({formatBytes(file.size)})
              </option>
            ))}
          </select>
          <Button
            variant="ghost"
            size="icon-sm"
            className="size-7 shrink-0 text-muted-foreground"
            onClick={() => void refresh()}
            aria-label="刷新文件列表"
          >
            {loading ? <Loader2 className="size-3.5 animate-spin" /> : <RefreshCw className="size-3.5" />}
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            className="size-7 shrink-0 text-muted-foreground"
            onClick={() => setCreating((value) => !value)}
            aria-label="新建文件"
          >
            <Plus className="size-3.5" />
          </Button>
        </div>

        {creating ? (
          <div className="mt-2 flex items-center gap-1.5">
            <input
              value={newPath}
              onChange={(event) => setNewPath(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter') void createFile()
                if (event.key === 'Escape') setCreating(false)
              }}
              placeholder="例如 src/train.py"
              autoFocus
              className="h-7 min-w-0 flex-1 rounded-md border border-border/60 bg-background/60 px-2 font-mono text-[11px] outline-none focus-visible:ring-1 focus-visible:ring-ring"
            />
            <Button size="sm" className="h-7 px-2 text-[10px]" onClick={() => void createFile()}>
              创建
            </Button>
          </div>
        ) : null}

        {files.length === 0 && !loading ? (
          <div className="mt-3 flex flex-col items-center gap-1 py-4 text-center text-[10.5px] text-muted-foreground/60">
            <FileCode2 className="size-4" />
            工作区还是空的，点右上角 + 新建文件。
          </div>
        ) : null}
      </section>

      <section className="rounded-xl border border-border/60 bg-card/40 p-2.5">
        <div className="mb-1.5 flex items-center gap-2">
          <span className="truncate font-mono text-[10.5px] text-muted-foreground">
            {selectedPath || '未选择文件'}
          </span>
          {dirty ? (
            <Badge variant="warning" className="px-1.5 py-0 text-[8.5px]">
              未保存
            </Badge>
          ) : null}
          <div className="ml-auto flex items-center gap-0.5">
            <Button
              variant="ghost"
              size="icon-sm"
              className="size-7 text-muted-foreground"
              onClick={() => void saveFile()}
              disabled={!selectedPath || !dirty || saving}
              aria-label="保存文件"
            >
              {saving ? <Loader2 className="size-3.5 animate-spin" /> : <Save className="size-3.5" />}
            </Button>
            <Button
              variant="ghost"
              size="icon-sm"
              className="size-7 text-muted-foreground hover:text-destructive"
              onClick={() => void deleteFile()}
              disabled={!selectedPath}
              aria-label="删除文件"
            >
              <Trash2 className="size-3.5" />
            </Button>
          </div>
        </div>

        <textarea
          value={content}
          onChange={(event) => setContent(event.target.value)}
          disabled={!selectedPath}
          spellCheck={false}
          placeholder={selectedPath ? '' : '选择或新建一个文件后开始编辑'}
          className={cn(
            'h-[240px] w-full resize-y rounded-lg border border-border/60 bg-background/60 p-2',
            'font-mono text-[11px] leading-relaxed outline-none focus-visible:ring-1 focus-visible:ring-ring',
            'disabled:opacity-50',
          )}
        />

        <div className="mt-2 flex items-center gap-1.5">
          <span className="shrink-0 text-[10px] text-muted-foreground/60">$</span>
          <input
            value={command}
            onChange={(event) => setCommand(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && !running) void runCommand()
            }}
            placeholder="输入命令，例如 python main.py"
            className="h-7 min-w-0 flex-1 rounded-md border border-border/60 bg-background/60 px-2 font-mono text-[10.5px] outline-none focus-visible:ring-1 focus-visible:ring-ring"
          />
          <Button
            size="sm"
            className="h-7 shrink-0 px-2 text-[10px]"
            onClick={() => void runCommand()}
            disabled={running || !command.trim()}
          >
            {running ? <Loader2 className="size-3 animate-spin" /> : <Play className="size-3" />}
            运行
          </Button>
        </div>
        <div className="mt-1 flex items-center gap-1.5 text-[8.5px] leading-relaxed text-muted-foreground/50">
          <span className="shrink-0">超时</span>
          <select
            value={timeoutSeconds}
            onChange={(event) => setTimeoutSeconds(Number(event.target.value))}
            className="h-5 shrink-0 rounded border border-border/60 bg-background/60 px-1 text-[8.5px] outline-none focus-visible:ring-1 focus-visible:ring-ring"
          >
            <option value={60}>60 秒</option>
            <option value={120}>2 分钟</option>
            <option value={300}>5 分钟</option>
            <option value={600}>10 分钟</option>
          </select>
          <label
            className="ml-auto flex shrink-0 cursor-pointer items-center gap-1"
            title="运行时添加 CUDA_VISIBLE_DEVICES=，用于当前 torch CUDA 初始化异常的环境"
          >
            <input
              type="checkbox"
              checked={disableCuda}
              onChange={(event) => setDisableCuda(event.target.checked)}
              className="size-3 accent-foreground"
            />
            禁用 CUDA
          </label>
        </div>
        <div className="mt-0.5 text-[8px] leading-relaxed text-muted-foreground/40">
          工作目录已是 workspace，命令里的文件用相对路径。
        </div>
      </section>

      {error ? (
        <div className="rounded-lg border border-destructive/20 bg-destructive/5 px-2.5 py-2 text-[10.5px] leading-relaxed text-destructive">
          {error}
        </div>
      ) : null}

      {result ? (
        <section ref={outputRef} className="rounded-xl border border-border/60 bg-card/40 p-2.5">
          <div className="mb-1.5 flex flex-wrap items-center gap-1.5">
            <Badge
              variant={result.exit_code === 0 ? 'success' : 'destructive'}
              className="px-1.5 py-0 text-[8.5px]"
            >
              {result.exit_code === 0 ? '成功' : `退出码 ${result.exit_code}`}
            </Badge>
            <span className="text-[9.5px] text-muted-foreground/55">{result.duration_ms} ms</span>
            {result.timed_out ? (
              <Badge variant="warning" className="px-1.5 py-0 text-[8.5px]">
                超时
              </Badge>
            ) : null}
            {result.truncated ? (
              <Badge variant="warning" className="px-1.5 py-0 text-[8.5px]">
                输出截断
              </Badge>
            ) : null}
            <span className="ml-auto max-w-[60%] truncate font-mono text-[9px] text-muted-foreground/45">
              {result.command}
            </span>
          </div>
          {result.stdout ? (
            <pre className="max-h-52 overflow-auto whitespace-pre-wrap rounded-md bg-background/60 p-2 font-mono text-[10px] leading-relaxed">
              {result.stdout}
            </pre>
          ) : null}
          {result.stderr ? (
            <pre className="mt-1 max-h-52 overflow-auto whitespace-pre-wrap rounded-md bg-destructive/5 p-2 font-mono text-[10px] leading-relaxed text-destructive">
              {result.stderr}
            </pre>
          ) : null}
          {!result.stdout && !result.stderr ? (
            <div className="text-[10px] text-muted-foreground/55">命令执行完成，没有输出。</div>
          ) : null}
        </section>
      ) : null}
    </div>
  )
}
