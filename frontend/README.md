# ResearchAssistant Frontend

React + TypeScript + Vite + Tailwind CSS + Zustand + React Router 的前端。

已接入多会话聊天、Provider 管理、PDF 论文库、异步解析、带引用 RAG、本地代码工作区与 Agent 读写工具。

## 已实现

- 三栏研究工作室布局：会话 / 聊天 / 工作区
- 多会话：新建、切换、搜索、重命名、置顶、删除
- 基础聊天：Markdown、代码块、表格、KaTeX 公式
- 单条问答删除：删除用户问题与对应回答，并移除该轮运行记录
- 真实 SSE 流式输出：逐字生成、停止、重试、复制
- PostgreSQL 持久化：刷新后从后端恢复会话与消息
- 模型 Provider 管理：Anthropic / OpenAI 兼容协议、Base URL、API Key、模型名、真实连接测试
- Provider API Key 由后端加密存储，前端只看到掩码
- 论文库：PDF 拖拽/批量上传、搜索、重命名、下载、删除、SHA-256 去重提示
- 内置 PDF 阅读器（原生 PDF 查看器，支持 Range 请求）
- 上传后自动异步解析：状态轮询、失败原因与重试、重新解析
- PDF / Markdown 双视图：Markdown 按页展示，显示解析警告
- 图形内部的坐标轴、图例、节点文字会被过滤，题注与正文保留
- 首页作者/单位行与公式密集段落会被过滤；过滤数量显示为解析警告
- 论文索引：建立/重建索引、批量重建、解析与索引状态轮询
- Embedding 设置：OpenAI 兼容 `/embeddings`、连接测试、默认配置、维度与批量大小
- RAG：输入框「论文库」开关；回答带可点击引用，跳转到 PDF 对应页
- 工作区「日志」：按 Run 展示 RAG 检索、LLM 请求、首 token、用量、失败与取消，支持展开 payload
- 工作区「代码」：当前工作区文件列表、新建/编辑/保存/删除、命令输入与输出查看
- 工作区切换：左上角与代码面板顶部都可以选择已有 workspace 或新建；会话会记住自己的 workspace
- 左上角显示当前 workspace 的真实相对路径，例如 `./data/workspace/{workspace_id}`
- 代码面板支持新建、重命名、删除 workspace；删除默认工作区会被禁用
- 代码面板显示共享数据集目录 `data/dataset` 与顶层条目，可复制路径；实验代码通过 `RA_DATASET_DIR` 读取
- 聊天代码块只能「保存到工作区」，保存后自动打开代码面板；必须作为 `.py`/`.sh` 文件从工作区运行
- Agent 工具卡片：展示文件读取、代码搜索、写入 Diff；写入操作在聊天中等待「允许 / 拒绝」
- 代码执行目前是本地子进程，不是沙箱；界面会明确提示
- 主题：默认浅色，支持深色；整体为黑白灰配色
- 响应式侧边栏与工作区面板（上下文 / 日志 / 代码），未实现的功能入口暂不展示

## 运行

先启动后端（见 `../backend/README.md` 或仓库根 README），再启动前端：

```bash
pnpm install
pnpm dev
# http://127.0.0.1:5173
```

也可以在仓库根目录直接运行 `pnpm dev`（根 `package.json` 会转发到本目录）。

如果端口显示监听但浏览器无响应，检查进程是否被挂起：
```bash
ps -o pid,stat,cmd -C node | grep vite
# STAT 为 T 表示被 Ctrl+Z 暂停；在运行 pnpm dev 的终端执行 fg
```

默认后端地址是 `http://127.0.0.1:8000/api`。如需修改：

```bash
cp .env.example .env
# 编辑 VITE_API_BASE_URL
```

构建与类型检查：

```bash
pnpm typecheck
pnpm build
```

## 说明

- 聊天请求由 `src/lib/api.ts` 调用 FastAPI。
- 流式事件由 `src/lib/run-stream.ts` 通过 SSE 订阅。
- 会话/消息不再保存在 localStorage；由后端写入 PostgreSQL。
- 前端只持久化主题、工作区开关、选中的 Provider 与模型。
- 停止生成会调用后端 `/api/runs/{run_id}/cancel`；重试会调用后端 retry 接口，替换原助手消息。
- PDF 由 `src/stores/paper-store.ts` 管理；上传走 multipart，阅读器通过后端文件接口加载。
- 解析与索引在后台执行，前端每 2 秒轮询列表或详情，直到状态稳定。
- `parsed.md` 中的 `<!-- page: N -->` 标记由前端拆分为按页展示。
- Embedding 配置由 `src/stores/embedding-store.ts` 管理；API Key 只显示掩码。
- RAG 开关保存在会话级 `use_rag`；引用通过 `message.citations` SSE 事件和消息持久化返回。
- 点击引用打开 `/papers/{id}?page=N`，阅读器通过 PDF `#page=N` 定位。
- 「日志」面板每 3 秒轮询 `/api/conversations/{id}/logs`，按 Run 分组展示。
- 「代码」面板调用 `/api/workspace/*`；文件路径相对于当前工作区，后端负责路径校验。
- 代码块的「保存到工作区」会调用 `PUT /api/workspace/file` 写入 `.py`/`.sh` 文件，然后通过 `workspace-store` 让右侧面板打开该文件；运行统一走 `/api/workspace/run`。
- 工作区列表与当前 workspace 保存在 `workspace-store`；切换时更新会话 `workspace_id`，文件与运行请求都带 `workspace_id`。
- Agent 工具事件通过 SSE 的 `tool.call` / `tool.approval_required` / `tool.approval_resolved` / `tool.result` 更新消息里的工具卡片；写入审批调用 `/api/runs/{id}/tool-calls/{call_id}/approval`。
- 工具卡片在当前页面会话中保留；消息内容尚未持久化工具调用块，刷新页面后只保留最终文本和日志。
- Rerank、Collection 分组、RAG 评测、Docker 沙箱、实验记录与工具调用持久化尚未接入。

## 浏览器冒烟测试

需要本机 Chromium：

```bash
# 终端 1：启动后端与前端
pnpm dev

# 终端 2（Chromium 会自动探测常见路径）
node scripts/smoke.mjs
```

截图默认输出到 `/tmp/ra-home.png`、`/tmp/ra-settings.png`。

## 目录

```text
src/
├── app/                 # 路由
├── components/
│   ├── chat/            # 消息流、Markdown、输入框、模型选择
│   ├── layout/          # 外壳、顶栏、侧边栏
│   ├── settings/        # Provider / 外观 / 数据设置
│   ├── ui/              # shadcn 风格基础组件
│   └── workspace/       # 右侧工作区
├── features/
│   ├── conversations/   # 会话列表与操作
│   └── papers/          # 论文库与 PDF 阅读器
├── lib/                 # API 客户端、SSE、模型与工具函数
├── stores/              # Zustand 状态
├── styles/              # Tailwind v4 主题与 Markdown 样式
└── types/
```
