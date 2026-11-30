import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import {
  AlertCircle,
  BookOpen,
  ChevronRight,
  Database,
  Download,
  FileText,
  Loader2,
  MoreHorizontal,
  Pencil,
  ScanText,
  Search,
  Trash2,
  Upload,
  X,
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
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { papersApi } from '@/lib/api'
import { cn, formatFileSize, formatRelativeTime } from '@/lib/utils'
import { usePaperStore } from '@/stores/paper-store'
import type { PaperInfo } from '@/types'

const STATUS_LABELS: Record<string, string> = {
  uploaded: '已上传',
  parsing: '解析中',
  parsed: '已解析',
  chunking: '分块中',
  chunked: '已分块',
  embedding: '索引中',
  ready: '可检索',
  failed: '处理失败',
}

function authorsLabel(paper: PaperInfo) {
  if (paper.authors.length === 0) return '作者待补充'
  if (paper.authors.length <= 2) return paper.authors.join(', ')
  return `${paper.authors.slice(0, 2).join(', ')} 等`
}

function metaLabel(paper: PaperInfo) {
  const parts = [authorsLabel(paper)]
  if (paper.year) parts.push(String(paper.year))
  if (paper.venue) parts.push(paper.venue)
  if (paper.page_count) parts.push(`${paper.page_count} 页`)
  if (paper.chunk_count) parts.push(`${paper.chunk_count} 个片段`)
  parts.push(formatFileSize(paper.file_size))
  parts.push(`${formatRelativeTime(Date.parse(paper.created_at))}上传`)
  return parts.join(' · ')
}

function downloadPaper(paper: PaperInfo) {
  const anchor = document.createElement('a')
  anchor.href = papersApi.fileUrl(paper.id, true)
  anchor.download = paper.original_name || `${paper.title}.pdf`
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
}

export function PaperLibraryView() {
  const navigate = useNavigate()
  const inputRef = useRef<HTMLInputElement>(null)
  const [query, setQuery] = useState('')
  const [dragging, setDragging] = useState(false)
  const [renaming, setRenaming] = useState<PaperInfo | null>(null)
  const [renameDraft, setRenameDraft] = useState('')

  const papers = usePaperStore((state) => state.papers)
  const loading = usePaperStore((state) => state.loading)
  const error = usePaperStore((state) => state.error)
  const uploading = usePaperStore((state) => state.uploading)
  const loadPapers = usePaperStore((state) => state.loadPapers)
  const uploadFiles = usePaperStore((state) => state.uploadFiles)
  const parsePaper = usePaperStore((state) => state.parsePaper)
  const indexPaper = usePaperStore((state) => state.indexPaper)
  const indexAll = usePaperStore((state) => state.indexAll)
  const renamePaper = usePaperStore((state) => state.renamePaper)
  const deletePaper = usePaperStore((state) => state.deletePaper)
  const clearError = usePaperStore((state) => state.clearError)

  useEffect(() => {
    // Refresh on every visit; the store ignores a second call while one is in flight.
    void loadPapers()
  }, [loadPapers])

  useEffect(() => {
    const parsing = papers.some((paper) =>
      ['parsing', 'uploaded', 'chunking', 'embedding'].includes(paper.status),
    )
    if (!parsing) return
    const timer = window.setInterval(() => {
      void loadPapers()
    }, 2000)
    return () => window.clearInterval(timer)
  }, [papers, loadPapers])

  const filtered = useMemo(() => {
    const normalized = query.trim().toLowerCase()
    if (!normalized) return papers
    return papers.filter(
      (paper) =>
        paper.title.toLowerCase().includes(normalized) ||
        paper.original_name.toLowerCase().includes(normalized),
    )
  }, [papers, query])

  async function handleFiles(files: FileList | File[]) {
    await uploadFiles(Array.from(files))
  }

  function openRename(paper: PaperInfo) {
    setRenaming(paper)
    setRenameDraft(paper.title)
  }

  async function submitRename(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!renaming) return
    const title = renameDraft.trim()
    if (!title) return
    try {
      await renamePaper(renaming.id, title)
      setRenaming(null)
    } catch {
      // The store surfaces the error in the page banner.
    }
  }

  async function handleParse(paper: PaperInfo) {
    try {
      await parsePaper(paper.id)
    } catch {
      // The store surfaces the error in the page banner.
    }
  }

  async function handleIndex(paper: PaperInfo) {
    try {
      await indexPaper(paper.id)
    } catch {
      // The store surfaces the error in the page banner.
    }
  }

  async function handleIndexAll() {
    if (
      !window.confirm(
        `为 ${papers.filter((paper) => paper.parsed_at).length} 篇已解析论文重建索引？已完成索引的论文也会重新向量化。`,
      )
    ) {
      return
    }
    try {
      await indexAll()
    } catch {
      // The store surfaces the error in the page banner.
    }
  }

  async function handleDelete(paper: PaperInfo) {
    if (!window.confirm(`确认删除《${paper.title}》？PDF 文件会一并删除，此操作不可撤销。`)) {
      return
    }
    try {
      await deletePaper(paper.id)
    } catch {
      // The store surfaces the error in the page banner.
    }
  }

  const progress = uploading
    ? Math.round((uploading.done / Math.max(uploading.total, 1)) * 100)
    : 0

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="shrink-0 border-b border-border/60 px-4 py-4 sm:px-8">
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <h1 className="text-[18px] font-semibold tracking-tight">论文库</h1>
              <Badge variant="outline" className="border-border/60 text-[9.5px]">
                阶段二 · PDF
              </Badge>
            </div>
            <p className="mt-1 text-[11.5px] leading-relaxed text-muted-foreground/70">
              管理 PDF 原文与论文元数据。上传后自动解析、分块并建立检索索引；
              未配置 Embedding 时使用全文检索。
            </p>
          </div>

          <div className="flex w-full items-center gap-2 sm:w-auto">
            <div className="relative min-w-0 flex-1 sm:w-[220px]">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground/60" />
              <Input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="搜索标题或文件名…"
                className="h-8 border-border/60 bg-background/40 pl-8 text-[12px]"
                aria-label="搜索论文"
              />
            </div>
            <Button
              variant="outline"
              size="sm"
              className="hidden h-8 shrink-0 gap-1.5 lg:flex"
              onClick={() => void handleIndexAll()}
              disabled={uploading !== null || !papers.some((paper) => paper.parsed_at)}
            >
              <Database className="size-3.5" />
              重建索引
            </Button>
            <Button
              size="sm"
              className="h-8 shrink-0 gap-1.5"
              onClick={() => inputRef.current?.click()}
              disabled={uploading !== null}
            >
              {uploading ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <Upload className="size-3.5" />
              )}
              上传 PDF
            </Button>
            <input
              ref={inputRef}
              type="file"
              accept="application/pdf,.pdf"
              multiple
              className="hidden"
              onChange={(event) => {
                const files = event.target.files
                if (files && files.length > 0) void handleFiles(files)
                event.target.value = ''
              }}
            />
          </div>
        </div>
      </div>

      <ScrollArea className="min-h-0 flex-1">
        <div className="mx-auto w-full max-w-5xl space-y-4 p-4 sm:p-8">
          {error ? (
            <div className="flex items-start gap-2 rounded-xl border border-destructive/25 bg-destructive/5 px-3 py-2 text-[11.5px] text-destructive">
              <AlertCircle className="mt-0.5 size-3.5 shrink-0" />
              <span className="min-w-0 flex-1 leading-relaxed">{error}</span>
              <Button
                variant="ghost"
                size="sm"
                className="h-6 shrink-0 px-2 text-[10px] text-destructive hover:bg-destructive/10"
                onClick={() => void loadPapers()}
              >
                重试
              </Button>
              <Button
                variant="ghost"
                size="icon-sm"
                className="size-6 shrink-0 text-destructive hover:bg-destructive/10"
                onClick={clearError}
                aria-label="关闭错误提示"
              >
                <X className="size-3.5" />
              </Button>
            </div>
          ) : null}

          <div
            role="button"
            tabIndex={0}
            onClick={() => inputRef.current?.click()}
            onKeyDown={(event) => {
              if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault()
                inputRef.current?.click()
              }
            }}
            onDragOver={(event) => {
              event.preventDefault()
              setDragging(true)
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(event) => {
              event.preventDefault()
              setDragging(false)
              if (event.dataTransfer.files.length > 0) {
                void handleFiles(event.dataTransfer.files)
              }
            }}
            className={cn(
              'group flex cursor-pointer flex-col items-center justify-center rounded-2xl border border-dashed px-5 py-7 text-center outline-none transition-colors focus-visible:ring-2 focus-visible:ring-ring/60',
              dragging
                ? 'border-foreground/50 bg-accent/60'
                : 'border-border/70 bg-card/30 hover:border-border hover:bg-card/50',
            )}
          >
            <div className="flex size-10 items-center justify-center rounded-xl border border-border/60 bg-background/60 text-muted-foreground/70 transition-colors group-hover:text-foreground">
              {uploading ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <Upload className="size-4" />
              )}
            </div>
            {uploading ? (
              <>
                <p className="mt-2.5 text-[12px] font-medium">
                  正在上传 {uploading.done + 1}/{uploading.total}
                </p>
                <p className="mt-1 max-w-[320px] truncate text-[10.5px] text-muted-foreground/65">
                  {uploading.current}
                </p>
                <div className="mt-2.5 h-1 w-40 overflow-hidden rounded-full bg-muted">
                  <div
                    className="h-full rounded-full bg-foreground/70 transition-all"
                    style={{ width: `${progress}%` }}
                  />
                </div>
              </>
            ) : (
              <>
                <p className="mt-2.5 text-[12px] font-medium">拖拽 PDF 到此处，或点击选择文件</p>
                <p className="mt-1 text-[10.5px] text-muted-foreground/60">
                  支持批量上传 · 单文件最大 100 MB · 按 SHA-256 自动去重
                </p>
              </>
            )}
          </div>

          <div className="flex items-center justify-between px-1">
            <h2 className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground/55">
              全部论文
            </h2>
            <span className="text-[10px] tabular-nums text-muted-foreground/45">
              {filtered.length} / {papers.length}
            </span>
          </div>

          {loading && papers.length === 0 ? (
            <div className="flex items-center justify-center gap-2 rounded-xl border border-dashed border-border/60 px-4 py-12 text-[11.5px] text-muted-foreground">
              <Loader2 className="size-3.5 animate-spin" />
              正在加载论文库…
            </div>
          ) : filtered.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-border/60 px-6 py-12 text-center">
              <BookOpen className="mx-auto size-6 text-muted-foreground/40" />
              <p className="mt-2.5 text-[12.5px] font-medium text-muted-foreground">
                {query ? '没有匹配的论文' : '论文库还是空的'}
              </p>
              <p className="mt-1 text-[11px] leading-relaxed text-muted-foreground/60">
                {query ? '换个关键词试试。' : '上传第一篇 PDF，开始建立你的研究资料库。'}
              </p>
            </div>
          ) : (
            <div className="space-y-1.5">
              {filtered.map((paper) => (
                <PaperRow
                  key={paper.id}
                  paper={paper}
                  onOpen={() => navigate(`/papers/${paper.id}`)}
                  onParse={() => void handleParse(paper)}
                  onIndex={() => void handleIndex(paper)}
                  onRename={() => openRename(paper)}
                  onDownload={() => downloadPaper(paper)}
                  onDelete={() => void handleDelete(paper)}
                />
              ))}
            </div>
          )}
        </div>
      </ScrollArea>

      <Dialog
        open={renaming !== null}
        onOpenChange={(open) => {
          if (!open) setRenaming(null)
        }}
      >
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle className="text-[16px]">重命名论文</DialogTitle>
            <DialogDescription className="text-[11.5px]">
              只修改论文库中的显示标题，不会修改 PDF 文件本身。
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={submitRename}>
            <Input
              autoFocus
              value={renameDraft}
              onChange={(event) => setRenameDraft(event.target.value)}
              maxLength={500}
              className="mt-4"
              aria-label="论文标题"
            />
            <DialogFooter>
              <Button type="button" variant="outline" size="sm" onClick={() => setRenaming(null)}>
                取消
              </Button>
              <Button type="submit" size="sm" disabled={!renameDraft.trim()}>
                保存
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  )
}

interface PaperRowProps {
  paper: PaperInfo
  onOpen: () => void
  onParse: () => void
  onIndex: () => void
  onRename: () => void
  onDownload: () => void
  onDelete: () => void
}

function PaperRow({
  paper,
  onOpen,
  onParse,
  onIndex,
  onRename,
  onDownload,
  onDelete,
}: PaperRowProps) {
  const statusLabel = STATUS_LABELS[paper.status] ?? paper.status
  const busy = ['parsing', 'chunking', 'embedding'].includes(paper.status)
  const errorText = paper.parse_error ?? paper.index_error

  return (
    <div className="group relative flex items-center gap-2 rounded-xl border border-border/50 bg-card/30 pr-1.5 transition-colors hover:border-border/80 hover:bg-card/60">
      <button
        type="button"
        onClick={onOpen}
        className="flex min-w-0 flex-1 items-center gap-3 rounded-xl px-3 py-2.5 text-left"
      >
        <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-border/60 bg-background/50 text-muted-foreground/70">
          <FileText className="size-4" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex min-w-0 items-center gap-2">
            <span className="truncate text-[12.5px] font-medium text-foreground/90">
              {paper.title}
            </span>
            <Badge
              variant={paper.status === 'failed' ? 'destructive' : 'muted'}
              className="shrink-0 text-[9px]"
              title={errorText ?? undefined}
            >
              {statusLabel}
            </Badge>
            {paper.parse_warnings.length > 0 ? (
              <Badge
                variant="outline"
                className="shrink-0 border-border/60 text-[9px] text-muted-foreground/60"
                title={paper.parse_warnings.join('\n')}
              >
                {paper.parse_warnings.length} 条警告
              </Badge>
            ) : null}
          </div>
          <p className="mt-0.5 truncate text-[10.5px] text-muted-foreground/65">
            {metaLabel(paper)}
          </p>
          {errorText ? (
            <p className="mt-0.5 truncate text-[9.5px] text-destructive/80">{errorText}</p>
          ) : (
            <p className="mt-0.5 truncate font-mono text-[9.5px] text-muted-foreground/40">
              {paper.original_name}
            </p>
          )}
        </div>
        <ChevronRight className="size-3.5 shrink-0 text-muted-foreground/35 transition-transform group-hover:translate-x-0.5 group-hover:text-muted-foreground/70" />
      </button>

      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="icon-sm"
            className="size-7 shrink-0 text-muted-foreground"
            aria-label="论文操作"
          >
            <MoreHorizontal className="size-3.5" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-40">
          <DropdownMenuItem onSelect={onParse} disabled={busy} className="gap-2">
            <ScanText className="size-3.5" />
            {busy ? '处理中…' : paper.status === 'parsed' ? '重新解析' : '开始解析'}
          </DropdownMenuItem>
          <DropdownMenuItem
            onSelect={onIndex}
            disabled={busy || !paper.parsed_at}
            className="gap-2"
          >
            <Database className="size-3.5" />
            {paper.status === 'chunking' || paper.status === 'embedding'
              ? '索引中…'
              : paper.chunk_count
                ? '重建索引'
                : '建立索引'}
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={onRename} className="gap-2">
            <Pencil className="size-3.5" />
            重命名
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={onDownload} className="gap-2">
            <Download className="size-3.5" />
            下载 PDF
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem variant="destructive" onSelect={onDelete} className="gap-2">
            <Trash2 className="size-3.5" />
            删除论文
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  )
}
