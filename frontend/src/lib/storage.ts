import type { PersistStorage, StorageValue } from 'zustand/middleware'

/**
 * localStorage 的防抖包装。设置变更不需要每次同步落盘，
 * 这里合并写入并在页面隐藏前 flush。
 */
export function createDebouncedStorage<T>(): PersistStorage<T> {
  let timer: number | undefined
  let pendingKey: string | null = null
  let pendingValue: StorageValue<T> | null = null

  const flush = () => {
    if (timer) {
      window.clearTimeout(timer)
      timer = undefined
    }
    if (!pendingKey || !pendingValue) return
    try {
      window.localStorage.setItem(pendingKey, JSON.stringify(pendingValue))
    } catch (error) {
      console.warn('Failed to persist state', error)
    }
    pendingKey = null
    pendingValue = null
  }

  if (typeof window !== 'undefined') {
    window.addEventListener('pagehide', flush)
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'hidden') flush()
    })
  }

  return {
    getItem: (name) => {
      try {
        const raw = window.localStorage.getItem(name)
        return raw ? (JSON.parse(raw) as StorageValue<T>) : null
      } catch {
        return null
      }
    },
    setItem: (name, value) => {
      pendingKey = name
      pendingValue = value
      if (timer) window.clearTimeout(timer)
      timer = window.setTimeout(flush, 320)
    },
    removeItem: (name) => {
      pendingKey = null
      pendingValue = null
      if (timer) window.clearTimeout(timer)
      window.localStorage.removeItem(name)
    },
  }
}
