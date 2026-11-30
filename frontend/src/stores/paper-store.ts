import { create } from 'zustand'
import { papersApi } from '@/lib/api'
import type { PaperInfo } from '@/types'

export interface UploadStatus {
  total: number
  done: number
  current: string
}

interface UploadResult {
  uploaded: number
  errors: string[]
}

interface PaperState {
  papers: PaperInfo[]
  loading: boolean
  loaded: boolean
  error: string | null
  uploading: UploadStatus | null
  loadPapers: () => Promise<void>
  uploadFiles: (files: File[]) => Promise<UploadResult>
  parsePaper: (id: string) => Promise<void>
  indexPaper: (id: string) => Promise<void>
  indexAll: () => Promise<number>
  renamePaper: (id: string, title: string) => Promise<void>
  deletePaper: (id: string) => Promise<void>
  clearError: () => void
}

function messageOf(error: unknown, fallback: string) {
  return error instanceof Error && error.message ? error.message : fallback
}

function isPdf(file: File) {
  return file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf')
}

export const usePaperStore = create<PaperState>((set, get) => ({
  papers: [],
  loading: false,
  loaded: false,
  error: null,
  uploading: null,

  loadPapers: async () => {
    if (get().loading) return
    set({ loading: true, error: null })
    try {
      const papers = await papersApi.list()
      set({ papers, loading: false, loaded: true })
    } catch (error) {
      set({
        loading: false,
        loaded: true,
        error: messageOf(error, '论文列表加载失败'),
      })
    }
  },

  uploadFiles: async (files) => {
    const errors: string[] = []
    let uploaded = 0
    if (files.length === 0) return { uploaded, errors }

    set({
      uploading: { total: files.length, done: 0, current: files[0]?.name ?? '' },
      error: null,
    })

    for (const [index, file] of files.entries()) {
      set((state) => ({
        uploading: state.uploading
          ? { ...state.uploading, done: index, current: file.name }
          : { total: files.length, done: index, current: file.name },
      }))

      if (!isPdf(file)) {
        errors.push(`${file.name}：不是 PDF 文件`)
        continue
      }

      try {
        const paper = await papersApi.upload(file)
        uploaded += 1
        set((state) => ({
          papers: [paper, ...state.papers.filter((item) => item.id !== paper.id)],
          loaded: true,
        }))
      } catch (error) {
        errors.push(`${file.name}：${messageOf(error, '上传失败')}`)
      }
    }

    set({
      uploading: null,
      error: errors[0] ?? null,
    })
    return { uploaded, errors }
  },

  parsePaper: async (id) => {
    try {
      const paper = await papersApi.parse(id)
      set((state) => ({
        papers: state.papers.map((item) => (item.id === id ? paper : item)),
      }))
    } catch (error) {
      set({ error: messageOf(error, '解析启动失败') })
      throw error
    }
  },

  indexPaper: async (id) => {
    try {
      const paper = await papersApi.index(id)
      set((state) => ({
        papers: state.papers.map((item) => (item.id === id ? paper : item)),
      }))
    } catch (error) {
      set({ error: messageOf(error, '索引启动失败') })
      throw error
    }
  },

  indexAll: async () => {
    try {
      const result = await papersApi.indexAll()
      await get().loadPapers()
      return result.queued
    } catch (error) {
      set({ error: messageOf(error, '批量索引失败') })
      throw error
    }
  },

  renamePaper: async (id, title) => {
    try {
      const paper = await papersApi.update(id, { title })
      set((state) => ({
        papers: state.papers.map((item) => (item.id === id ? paper : item)),
      }))
    } catch (error) {
      set({ error: messageOf(error, '重命名失败') })
      throw error
    }
  },

  deletePaper: async (id) => {
    try {
      await papersApi.remove(id)
      set((state) => ({ papers: state.papers.filter((item) => item.id !== id) }))
    } catch (error) {
      set({ error: messageOf(error, '删除失败') })
      throw error
    }
  },

  clearError: () => set({ error: null }),
}))
