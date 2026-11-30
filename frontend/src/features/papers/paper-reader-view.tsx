import { useEffect, useMemo, useState, type ReactNode } from 'react'
import {
  AlertCircle,
  ArrowLeft,
  Download,
  ExternalLink,
  FileText,
  Loader2,
  RefreshCw,
  ScanText,
} from 'lucide-react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Markdown } from '@/components/chat/markdown'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ScrollArea } from '@/components/ui/scroll-area'
import { papersApi } from '@/lib/api'
import { cn, formatFileSize } from '@/lib/utils'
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

function messageOf(error: unknown) {
  return error instanceof Error && error.message ? error.message : '论文加载失败'
}

function splitPages(content: string) {
  const marker = /<!--\s*page:\s*(\d+)\s*-->/g
  const pages: Array<{ page: number; text: string }> = []
  let currentPage: number | null = null
  let cursor = 0
  let match: RegExpExecArray | null

  while ((match = marker.exec(content)) !== null) {
    if (currentPage !== null) {
      const text = content.slice(cursor, match.index)
      if (text.trim()) pages.push({ page: currentPage, text })
    }
    currentPage = Number(match[1])
    cursor = marker.lastIndex
  }

  if (currentPage === null) {
    if (content.trim()) pages.push({ page: 1, text: content })
  } else {
    const text = content.slice(cursor)
    if (text.trim()) pages.push({ page: currentPage, text })
  }
  return pages
}

function ParsedMarkdown({ content }: { content: string }) {
  const pages = useMemo(() => splitPages(content), [content])
  return (
    <div className="mx-auto max-w-3xl space-y-7 px-4 py-6 sm:px-8">
      {pages.map((page) => (
        <section key={page.page}>
          <div className="mb-2 flex items-center gap-2 text-[9.5px] font-medium uppercase tracking-[0.14em] text-muted-foreground/45">
            <span>第 {page.page} 页</span>
            <div className="h-px flex-1 bg-border/60" />
          </div>
          <Markdown content={page.text} />
        </section>
      ))}
    </div>
  )
}

function ViewTab({
  active,
  disabled,
  title,
  onClick,
  children,
}: {
  active: boolean
  disabled?: boolean
  title?: string
  onClick: () => void
  children: ReactNode
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      title={title}
      onClick={onClick}
      className={cn(
        'rounded-md px-2.5 py-1 text-[10.5px] font-medium transition-colors',
        active
          ? 'bg-accent text-accent-foreground'
          : 'text-muted-foreground/65 hover:bg-accent/40 hover:text-foreground',
        disabled && 'cursor-not-allowed opacity-40 hover:bg-transparent hover:text-muted-foreground/65',
      )}
    >
      {children}
    </button>
  )
}

export function PaperReaderView() {
  const { paperId } = useParams()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const pageParam = Number(searchParams.get('page'))
  const targetPage = Number.isFinite(pageParam) && pageParam > 0 ? pageParam : null
  const [paper, setPaper] = useState<PaperInfo | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [view, setView] = useState<'pdf' | 'markdown'>('pdf')
  const [markdown, setMarkdown] = useState<string | null>(null)
  const [markdownLoading, setMarkdownLoading] = useState(false)
  const [markdownError, setMarkdownError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    if (!paperId) {
      setError('缺少论文 ID')
      setLoading(false)
      return
    }

    setLoading(true)
    setError(null)
    setActionError(null)
    setPaper(null)
    setMarkdown(null)
    setMarkdownError(null)
    setView('pdf')
    void papersApi
      .get(paperId)
      .then((item) => {
        if (!cancelled) {
          setPaper(item)
          setLoading(false)
        }
      })
      .catch((reason: unknown) => {
        if (!cancelled) {
          setError(messageOf(reason))
          setLoading(false)
        }
      })

    return () => {
      cancelled = true
    }
  }, [paperId])

  const parsing = paper?.status === 'parsing' || paper?.status === 'uploaded'
  const indexing =
    paper?.status === 'chunking' || paper?.status === 'embedding'
  const polling = parsing || indexing

  useEffect(() => {
    if (!paperId || !polling) return
    const timer = window.setInterval(() => {
      void papersApi
        .get(paperId)
        .then((item) => setPaper(item))
        .catch(() => undefined)
    }, 2000)
    return () => window.clearInterval(timer)
  }, [paperId, polling])

  const canViewMarkdown = Boolean(paper?.parsed_at)

  useEffect(() => {
    if (view !== 'markdown' || !paper || !canViewMarkdown) return
    let cancelled = false
    setMarkdownLoading(true)
    setMarkdownError(null)
    void papersApi
      .markdown(paper.id)
      .then((content) => {
        if (!cancelled) setMarkdown(content)
      })
      .catch((reason: unknown) => {
        if (!cancelled) setMarkdownError(messageOf(reason))
      })
      .finally(() => {
        if (!cancelled) setMarkdownLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [view, paper, canViewMarkdown])

  async function handleParse() {
    if (!paper) return
    setActionError(null)
    try {
      const next = await papersApi.parse(paper.id)
      setPaper(next)
      setMarkdown(null)
      setView('pdf')
    } catch (reason) {
      setActionError(messageOf(reason))
    }
  }

  function loadMarkdown() {
    if (!paper) return
    setMarkdownLoading(true)
    setMarkdownError(null)
    void papersApi
      .markdown(paper.id)
      .then(setMarkdown)
      .catch((reason: unknown) => setMarkdownError(messageOf(reason)))
      .finally(() => setMarkdownLoading(false))
  }

  const meta = paper
    ? [
        paper.authors.length > 0 ? paper.authors.join(', ') : '作者待补充',
        paper.year ? String(paper.year) : null,
        paper.venue,
        paper.page_count ? `${paper.page_count} 页` : null,
        paper.file_size ? formatFileSize(paper.file_size) : null,
      ]
        .filter(Boolean)
        .join(' · ')
    : ''

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex shrink-0 items-center gap-2 border-b border-border/60 px-2.5 py-2 sm:px-4">
        <Button
          variant="ghost"
          size="icon-sm"
          className="size-8 shrink-0 text-muted-foreground"
          onClick={() => navigate('/papers')}
          aria-label="返回论文库"
        >
          <ArrowLeft />
        </Button>

        <div className="min-w-0 flex-1">
          <div className="flex min-w-0 items-center gap-2">
            <h1 className="truncate text-[13px] font-semibold">
              {paper?.title ?? (loading ? '正在加载…' : '论文')}
            </h1>
            {paper ? (
              <Badge
                variant={paper.status === 'failed' ? 'destructive' : 'muted'}
                className="shrink-0 text-[9px]"
                title={paper.parse_error ?? undefined}
              >
                {STATUS_LABELS[paper.status] ?? paper.status}
              </Badge>
            ) : null}
          </div>
          {paper ? (
            <p className="mt-0.5 truncate text-[10px] text-muted-foreground/60">{meta}</p>
          ) : null}
        </div>

        {paper ? (
          <div className="flex shrink-0 items-center gap-1.5">
            <Button
              variant="outline"
              size="sm"
              className="hidden h-7 gap-1.5 text-[11px] sm:flex"
              onClick={handleParse}
              disabled={parsing || indexing}
            >
              {parsing || indexing ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <ScanText className="size-3.5" />
              )}
              {parsing
                ? '解析中'
                : indexing
                  ? '索引中'
                  : paper.parsed_at
                    ? '重新解析'
                    : '开始解析'}
            </Button>
            <Button
              variant="outline"
              size="sm"
              className="hidden h-7 gap-1.5 text-[11px] sm:flex"
              asChild
            >
              <a href={papersApi.fileUrl(paper.id)} target="_blank" rel="noreferrer">
                <ExternalLink className="size-3.5" />
                新窗口
              </a>
            </Button>
            <Button size="sm" className="h-7 gap-1.5 text-[11px]" asChild>
              <a href={papersApi.fileUrl(paper.id, true)}>
                <Download className="size-3.5" />
                下载
              </a>
            </Button>
          </div>
        ) : null}
      </div>

      {paper ? (
        <div className="flex shrink-0 items-center gap-1.5 border-b border-border/60 px-3 py-1.5">
          <ViewTab active={view === 'pdf'} onClick={() => setView('pdf')}>
            PDF
          </ViewTab>
          <ViewTab
            active={view === 'markdown'}
            disabled={!canViewMarkdown}
            title={canViewMarkdown ? undefined : '解析完成后可查看 Markdown'}
            onClick={() => setView('markdown')}
          >
            Markdown
          </ViewTab>
          {paper.parse_warnings.length > 0 ? (
            <span
              className="ml-2 truncate text-[9.5px] text-muted-foreground/50"
              title={paper.parse_warnings.join('\n')}
            >
              {paper.parse_warnings.length} 条解析警告
            </span>
          ) : null}
          <span className="ml-auto hidden text-[9.5px] text-muted-foreground/40 sm:inline">
            PyMuPDF4LLM · 文本解析（未启用 OCR / 公式 / 图片）
          </span>
        </div>
      ) : null}

      {actionError ? (
        <div className="flex shrink-0 items-center gap-2 border-b border-destructive/20 bg-destructive/5 px-4 py-1.5 text-[10.5px] text-destructive">
          <AlertCircle className="size-3.5 shrink-0" />
          <span className="min-w-0 flex-1 truncate">{actionError}</span>
        </div>
      ) : null}

      {paper?.status === 'failed' && paper.parse_error ? (
        <div className="flex shrink-0 items-start gap-2 border-b border-destructive/20 bg-destructive/5 px-4 py-2 text-[10.5px] text-destructive">
          <AlertCircle className="mt-0.5 size-3.5 shrink-0" />
          <span className="min-w-0 flex-1 leading-relaxed">{paper.parse_error}</span>
          <Button
            variant="ghost"
            size="sm"
            className="h-6 shrink-0 px-2 text-[10px] text-destructive hover:bg-destructive/10"
            onClick={handleParse}
            disabled={parsing || indexing}
          >
            重试
          </Button>
        </div>
      ) : null}

      <div className="relative min-h-0 flex-1 bg-muted/30 p-2 sm:p-3">
        {loading ? (
          <div className="flex h-full items-center justify-center gap-2 text-[11.5px] text-muted-foreground">
            <Loader2 className="size-4 animate-spin" />
            正在加载 PDF…
          </div>
        ) : error ? (
          <div className="flex h-full flex-col items-center justify-center px-6 text-center">
            <div className="flex size-11 items-center justify-center rounded-2xl border border-destructive/25 bg-destructive/5 text-destructive">
              <AlertCircle className="size-5" />
            </div>
            <p className="mt-3 max-w-md text-[12px] leading-relaxed text-muted-foreground">
              {error}
            </p>
            <Button variant="outline" size="sm" className="mt-3" onClick={() => navigate('/papers')}>
              返回论文库
            </Button>
          </div>
        ) : paper && view === 'pdf' ? (
          <iframe
            src={`${papersApi.fileUrl(paper.id)}${targetPage ? `#page=${targetPage}` : ''}`}
            title={paper.title}
            className="h-full w-full rounded-xl border border-border/60 bg-background"
          />
        ) : paper && view === 'markdown' ? (
          <div className="h-full overflow-hidden rounded-xl border border-border/60 bg-background">
            {markdownLoading ? (
              <div className="flex h-full items-center justify-center gap-2 text-[11.5px] text-muted-foreground">
                <Loader2 className="size-4 animate-spin" />
                正在加载解析结果…
              </div>
            ) : markdownError ? (
              <div className="flex h-full flex-col items-center justify-center px-6 text-center">
                <AlertCircle className="size-5 text-destructive" />
                <p className="mt-2 max-w-md text-[11.5px] text-muted-foreground">
                  {markdownError}
                </p>
                <Button variant="outline" size="sm" className="mt-3 gap-1.5" onClick={loadMarkdown}>
                  <RefreshCw className="size-3.5" />
                  重新加载
                </Button>
              </div>
            ) : markdown ? (
              <ScrollArea className="h-full">
                {paper.parse_warnings.length > 0 ? (
                  <div className="mx-auto mt-4 max-w-3xl rounded-lg border border-border/60 bg-muted/40 px-3 py-2 text-[10.5px] leading-relaxed text-muted-foreground/75">
                    {paper.parse_warnings.slice(0, 4).join('；')}
                  </div>
                ) : null}
                <ParsedMarkdown content={markdown} />
              </ScrollArea>
            ) : (
              <div className="flex h-full flex-col items-center justify-center text-[11.5px] text-muted-foreground">
                <FileText className="size-5 text-muted-foreground/40" />
                <p className="mt-2">暂无解析结果</p>
              </div>
            )}
          </div>
        ) : null}
      </div>
    </div>
  )
}
