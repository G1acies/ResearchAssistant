import type { ModelOption, ProviderInfo } from '@/types'

export const DEFAULT_MODEL_ID = 'claude-sonnet-5-5'

export const MODELS: ModelOption[] = [
  {
    id: 'claude-opus-5-5',
    label: 'Claude Opus 5.5',
    shortLabel: 'Opus 5.5',
    provider: 'Anthropic',
    protocol: 'anthropic',
    contextWindow: 1_000_000,
    description: '最强推理与长程任务，适合复杂研究规划',
    tag: '最强',
  },
  {
    id: 'claude-sonnet-5-5',
    label: 'Claude Sonnet 5.5',
    shortLabel: 'Sonnet 5.5',
    provider: 'Anthropic',
    protocol: 'anthropic',
    contextWindow: 1_000_000,
    description: '能力与速度平衡，适合日常研究对话',
    tag: '默认',
  },
  {
    id: 'claude-haiku-5-5',
    label: 'Claude Haiku 5.5',
    shortLabel: 'Haiku 5.5',
    provider: 'Anthropic',
    protocol: 'anthropic',
    contextWindow: 1_000_000,
    description: '轻量快速，适合摘要、分类与批量任务',
  },
  {
    id: 'deepseek-chat',
    label: 'DeepSeek V3.2',
    shortLabel: 'DeepSeek',
    provider: 'OpenAI 兼容',
    protocol: 'openai_compatible',
    contextWindow: 128_000,
    description: '高性价比，中文与代码能力均衡',
    tag: '高性价比',
  },
  {
    id: 'qwen-max',
    label: 'Qwen3 Max',
    shortLabel: 'Qwen3',
    provider: 'OpenAI 兼容',
    protocol: 'openai_compatible',
    contextWindow: 256_000,
    description: '中文理解与工具调用',
  },
  {
    id: 'local-llama',
    label: 'Llama 3.3 70B (Ollama)',
    shortLabel: 'Llama 3.3',
    provider: '本地端点',
    protocol: 'local',
    contextWindow: 128_000,
    description: '通过 Ollama / vLLM 暴露的本地模型',
  },
]

export function getModelOption(id: string, provider?: ProviderInfo | null): ModelOption {
  const builtin = MODELS.find((model) => model.id === id)
  if (builtin) return builtin

  if (provider && provider.model === id) {
    return {
      id,
      label: id,
      shortLabel: id.length > 18 ? `${id.slice(0, 18)}…` : id,
      provider: provider.name || '自定义 Provider',
      protocol: provider.protocol,
      contextWindow: 128_000,
      description: '来自你配置的 Provider',
      tag: '已配置',
    }
  }

  return {
    id,
    label: id,
    shortLabel: id,
    provider: '自定义模型',
    protocol: 'openai_compatible',
    contextWindow: 128_000,
    description: '用户指定的模型',
  }
}

export function getAvailableModels(provider?: ProviderInfo | null) {
  if (!provider?.model) return MODELS

  const matching = MODELS.filter(
    (model) => model.protocol === provider.protocol || model.id === provider.model,
  )
  if (matching.some((model) => model.id === provider.model)) return matching
  return [getModelOption(provider.model, provider), ...matching]
}

/** Models explicitly configured on the user's providers. */
export function getProviderModelOptions(providers: ProviderInfo[]): ModelOption[] {
  return providers.map((provider) => ({
    id: provider.model,
    label: provider.model,
    shortLabel:
      provider.model.length > 18 ? `${provider.model.slice(0, 18)}…` : provider.model,
    provider: provider.name,
    protocol: provider.protocol,
    contextWindow: 128_000,
    description: provider.is_default
      ? '当前 Provider 的默认模型'
      : '来自你配置的 Provider',
    tag: provider.is_default ? '默认' : undefined,
    providerConfigId: provider.id,
  }))
}
