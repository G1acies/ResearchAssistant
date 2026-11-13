let activeController: AbortController | null = null

/**
 * 同一时间只保留一个生成流。开始新流时会中止旧流，
 * 旧流的 catch 会把对应消息标记为「已停止」。
 */
export function createStreamController() {
  activeController?.abort()
  activeController = new AbortController()
  return activeController
}

export function stopActiveStream() {
  activeController?.abort()
}

export function releaseStreamController(controller: AbortController) {
  if (activeController === controller) {
    activeController = null
  }
}
