# ResearchAssistant

本地优先的研究工作台：论文库、带页码引用的 RAG、持久多轮对话，以及能读写项目代码的 Agent。

模型由你自带 API Key（BYOK）；论文、会话、代码、实验数据都保存在本机，不需要登录。

![License](https://img.shields.io/badge/license-AGPL--3.0-black)
![Python](https://img.shields.io/badge/python-3.12-blue)
![React](https://img.shields.io/badge/react-19-149eca)
![PostgreSQL](https://img.shields.io/badge/postgresql-16%20%2B%20pgvector-336791)

---
项目演示：https://www.bilibili.com/video/BV1MhCLzJEHv/

---
## 目录

- [为什么做这个项目](#为什么做这个项目)
- [当前能力](#当前能力)
- [架构](#架构)
- [快速开始](#快速开始)
- [配置](#配置)
- [数据目录](#数据目录)
- [使用流程](#使用流程)
- [Agent 工具](#agent-工具)
- [API 概览](#api-概览)
- [安全边界](#安全边界)
- [当前限制](#当前限制)
- [路线图](#路线图)
- [开发与测试](#开发与测试)
- [项目结构](#项目结构)
- [许可证](#许可证)

---

## 为什么做这个项目

常见 AI 聊天工具的问题是：论文、代码、实验割裂在不同窗口里，回答没有可追溯来源，也不能真正修改项目。

ResearchAssistant 把三件事放在同一个工作台：

1. **读论文**：PDF 入库、异步解析、结构感知分块，回答带页码和原文片段。
2. **改代码**：代码工作区，Agent 可以读文件、搜索、生成 Diff、经用户批准后修改。
3. **做实验**：在工作区运行脚本，使用共享数据集，保留日志和产物。

设计原则：

- **本地优先**：结构化数据进 PostgreSQL，文件留在 `./data`。
- **证据优先**：论文回答必须带来源；没有依据时明确说明。
- **可回退**：Agent 写入前展示 Diff，用户批准后才落盘。
- **模型无关**：支持 Anthropic Messages API 与 OpenAI Chat Completions 兼容协议。

---

## 当前能力

### 对话与模型

- 多会话：新建、切换、搜索、重命名、置顶、删除
- 单条问答删除：同时删除对应回答、Run、引用和运行日志
- 真实 SSE 流式输出，支持停止生成与重新生成
- 会话与消息持久化到 PostgreSQL，刷新后恢复
- Provider 管理：Anthropic / OpenAI 兼容协议、Base URL、模型名、连接测试
- API Key 使用 Fernet 加密入库，接口只返回掩码
- 模型热切换；旧会话切换模型前需要确认
- 支持自定义模型名

### 论文与 RAG

- PDF 拖拽/批量上传，SHA-256 去重
- 内置 PDF 阅读器，支持 Range 请求与按页跳转
- 上传后异步解析为结构化 `document.json` 与 `parsed.md`
- 解析限制：单篇 60 秒、最多 100 页、5 并发；可重试、可重新解析
- 结构感知父/子分块，约 400 / 1200 tokens，保留章节与页码
- 过滤图片内文字、作者/单位行、公式、页眉页脚、参考文献
- OpenAI 兼容 Embedding API，配置时自动探测向量维度
- pgvector 余弦检索 + PostgreSQL 全文/trigram 检索，RRF 融合
- 回答带论文、页码、章节和原文片段引用，点击跳转 PDF
- 未配置 Embedding 时自动退化为全文检索
- 支持单篇重建索引与全部重建索引

### 代码工作区

- 一个工作台可以创建多个代码工作区，每个会话绑定自己的 workspace
- 所有工作区直接位于 `data/workspace/{workspace_id}/`，只有一层哈希目录
- 旧版 `data/workspace/{project_id}` 与 `data/workspaces/{project_id}/{workspace_id}`
  会在首次访问时自动迁移到新位置
- 左上角显示当前工作区真实路径，包括 project/workspace 的哈希目录
- 代码面板可切换、新建、重命名、删除 workspace；删除后关联会话迁移到默认工作区
- 切换 workspace 会同步更新当前会话绑定
- 文件新建、编辑、保存、删除
- 命令执行、退出码、耗时、stdout/stderr 查看
- 聊天代码块可「保存到工作区」，再从代码面板运行
- 共享数据集目录 `data/dataset/`，运行时注入 `RA_DATASET_DIR`
- 工作区文件接口与 Agent 文件工具校验路径，拒绝绝对路径、`..`、`.git`、临时目录与符号链接逃逸

### Agent 读写工具

- 只读工具：`list_files`、`read_file`、`search_code`
- 写入工具：`write_file`、`edit_file`
- 支持 Anthropic `tool_use` 与 OpenAI `function calling`
- Agent 循环默认最多 8 步
- 写入前生成 Diff 并通过 SSE 请求用户确认
- 工具事件写入 `run_event` 与 `run_log`
- 前端工具卡片展示参数、Diff、状态与审批按钮

### 可观测性

- 工作区「日志」面板：按 Run 展示 RAG、工具调用、LLM 请求、首 token 延迟、用量与错误
- 同时追加写入本地文件：
  `data/logs/conversations/{conversation_id}.log`
- 日志不自动轮转，需要时手动清理

---

## 架构

```text
┌──────────────────────────────┐
│ React SPA                    │
│ 会话 / 聊天 / 论文库 / 工作区 │
└──────────────┬───────────────┘
               │ REST + SSE
┌──────────────▼───────────────┐
│ FastAPI                      │
│                              │
│  ├─ Chat / Run / Agent Loop  │──────► Anthropic / OpenAI 兼容 API
│  ├─ RAG 检索                 │
│  ├─ 论文解析任务队列          │──► PyMuPDF4LLM 子进程
│  ├─ 工作区与工具执行          │──► 本地文件 + 子进程
│  └─ 日志与事件               │
└───────┬──────────────────────┘
        │
┌───────▼──────────────────────┐
│ PostgreSQL 16 + pgvector     │
│ 会话 / 消息 / 论文 / Chunk /  │
│ Embedding / 任务 / 日志 / 事件│
└──────────────────────────────┘
        │
┌───────▼──────────────────────┐
│ ./data                       │
│ PDF / 解析结果 / 代码 / 数据集 │
└──────────────────────────────┘
```

### 技术栈

| 层 | 技术 |
|---|---|
| 前端 | React 19、TypeScript、Vite、Tailwind CSS v4、Zustand、React Router、react-markdown、KaTeX |
| 后端 | Python 3.12、FastAPI、SQLAlchemy 2 async、Alembic、Pydantic v2、httpx |
| 数据库 | PostgreSQL 16、pgvector、pg_trgm |
| 解析 | PyMuPDF、PyMuPDF4LLM、PyMuPDF Layout |
| 任务 | PostgreSQL 任务表 + `FOR UPDATE SKIP LOCKED` |
| 部署 | Docker Compose |

---

## 快速开始

### 前置要求

- Docker 与 Docker Compose
- Node.js 20+ 与 pnpm
- 可选：Python 3.12 与 [uv](https://docs.astral.sh/uv/)（本地开发后端时使用）

### 1. 启动后端

在仓库根目录：

```bash
docker-compose -f deploy/docker-compose.yml up --build
```

如果本机使用 Compose v2 插件：

```bash
docker compose -f deploy/docker-compose.yml up --build
```

如果提示 `unknown command: docker compose`，说明只有独立的 `docker-compose`，使用第一条命令。

启动后：

- API：<http://127.0.0.1:8000>
- Swagger：<http://127.0.0.1:8000/api/docs>
- PostgreSQL：`127.0.0.1:5432`

容器启动时会自动执行 Alembic 迁移。

### 2. 启动前端

```bash
cd frontend
pnpm install
pnpm dev
```

访问 <http://127.0.0.1:5173>。也可以在仓库根目录运行 `pnpm dev`，它会转发到 `frontend/`。

### 3. 配置模型

打开右上角「设置」：

1. 新增 Provider
2. 选择 Anthropic 或 OpenAI 兼容协议
3. 填写 Base URL、API Key、模型名
4. 点击「测试连接」
5. 在聊天输入框选择模型；首次使用需要确认

模型费用由你的 API 账户承担，应用只负责调用与记录用量。

### 本地运行后端（不使用 Docker API）

适合在 PyCharm 中调试：

```bash
# 只启动 PostgreSQL
docker-compose -f deploy/docker-compose.yml up -d postgres

cd backend
cp .env.example .env
uv sync
uv run alembic upgrade head
PYTHONPATH=src uv run uvicorn ra_api.main:app --host 127.0.0.1 --port 8000
```

PyCharm 配置：

- 解释器：`backend/.venv/bin/python`
- `backend/src` 标记为 Sources Root
- 仓库内 `.idea` 与根目录 `pyrightconfig.json` 已包含对应配置

如果已经用 Docker 启动了 API，不要再在本地启动同一个端口。

### 停止服务

```bash
# 停止容器，保留数据
docker-compose -f deploy/docker-compose.yml stop

# 停止并删除容器/网络（推荐）
docker-compose -f deploy/docker-compose.yml down

# 只停止 API，保留 PostgreSQL
docker-compose -f deploy/docker-compose.yml stop api
```

彻底清空数据会删除会话、Provider 密钥、论文和代码：

```bash
docker-compose -f deploy/docker-compose.yml down
rm -rf data
```

---

## 配置

### 模型 Provider

- 协议：`anthropic` 或 `openai_compatible`
- OpenAI 兼容端点示例：
  - DeepSeek
  - Qwen / DashScope 兼容模式
  - OpenRouter
  - Ollama / vLLM
- 支持自定义模型名
- 支持在会话中切换模型；旧会话需要重新确认

### Embedding

在「设置 → Embedding 与知识库索引」中配置：

- Base URL
- API Key
- 模型名
- 批量大小

保存时会真实调用 `/embeddings` 并记录向量维度。未配置时 RAG 自动使用全文检索。

### 环境变量

后端读取 `RA_` 前缀环境变量，完整示例见 `backend/.env.example`。

| 变量 | 默认值 | 说明 |
|---|---|---|
| `RA_DATABASE_URL` | `postgresql+asyncpg://ra:ra@127.0.0.1:5432/research_assistant` | 数据库连接 |
| `RA_DATA_DIR` | `./data` | 数据根目录；相对路径按仓库根解析 |
| `RA_DATASET_DIR` | `./data/dataset` | 共享数据集目录 |
| `RA_SECRET_KEY` | 自动生成 | API Key 加密密钥；未设置时生成 `data/secret.key` |
| `RA_MAX_PDF_SIZE_MB` | `100` | 单个 PDF 大小上限 |
| `RA_PARSE_MAX_PAGES` | `100` | 单篇最大页数 |
| `RA_PARSE_TIMEOUT_SECONDS` | `60` | 单篇解析超时 |
| `RA_PARSE_CONCURRENCY` | `5` | 解析并发 |
| `RA_CHUNK_CHILD_TOKENS` | `400` | 子块大小 |
| `RA_CHUNK_PARENT_TOKENS` | `1200` | 父块大小 |
| `RA_RAG_CONTEXT_CHUNKS` | `8` | 注入上下文的父块数 |
| `RA_RAG_CONTEXT_TOKENS` | `8000` | RAG 上下文预算 |
| `RA_AGENT_TOOLS_ENABLED` | `true` | 是否向模型暴露工作区工具 |
| `RA_AGENT_MAX_STEPS` | `8` | Agent 最大工具步数 |
| `RA_AGENT_TOOL_APPROVAL_TIMEOUT_SECONDS` | `600` | 写入审批等待时间 |
| `RA_WORKSPACE_RUN_TIMEOUT_SECONDS` | `60` | 命令默认超时 |
| `RA_WORKSPACE_MAX_TIMEOUT_SECONDS` | `600` | 命令最大超时 |
| `RA_WORKSPACE_OUTPUT_MAX_CHARS` | `100000` | 单次输出截断长度 |

前端环境变量见 `frontend/.env.example`。

---

## 数据目录

```text
data/
├── postgres/                         # PostgreSQL 数据
├── secret.key                        # 自动生成的加密密钥
├── files/
│   └── projects/{project_id}/papers/{paper_id}/
│       ├── original.pdf
│       ├── document.json
│       ├── parsed.md
│       └── parse.log
├── workspace/
│   └── {workspace_id}/               # 每个代码工作区一个目录
│       ├── src/
│       ├── outputs/
│       └── best_cifar10_cnn.pth
├── dataset/                          # 共享数据集（约定只读）
│   └── cifar-10-batches-py/
├── logs/
│   └── conversations/{conversation_id}.log
└── tmp/                              # 上传临时文件
```

- `data/` 不进入 Git。
- 数据集在实验执行时通过 `RA_DATASET_DIR` 注入。
- 一个工作台可包含多个代码工作区，每个会话绑定其中一个。
- 删除会话不会删除工作区文件或实验产物。

---

## 使用流程

### 论文问答

1. 打开「论文库」，上传 PDF。
2. 等待后台解析、分块、索引完成。
3. 回到聊天，保持输入框「论文库」开关开启。
4. 提问后，回答会带 `[1]`、`[2]` 引用。
5. 点击引用跳到 PDF 对应页。

如果未配置 Embedding，系统仍可使用全文检索。

### 代码实验

1. 打开右侧「工作区 → 代码」。
2. 在顶部选择已有 workspace，或点 `+` 新建一个；切换会更新当前会话绑定。
3. 新建或选择文件，编写脚本。
4. 在命令栏输入 `python train.py`。
5. 查看退出码、耗时和输出。
6. 数据集通过 `os.environ["RA_DATASET_DIR"]` 读取。

```python
import os
from torchvision.datasets import CIFAR10

# 需要先在运行环境中安装 torch / torchvision
dataset = CIFAR10(
    root=os.environ["RA_DATASET_DIR"],
    train=True,
    download=False,
)
```

### 让 Agent 修改代码

在聊天中直接说：

```text
把 experiment_202612011410.py 的 EPOCHS 改成 1，然后解释改了什么
```

Agent 会：

```text
read_file → 生成 Diff → 请求允许 → 写入文件 → 说明修改
```

写入操作必须手动批准。拒绝后不会修改文件。

---

## Agent 工具

| 工具 | 参数 | 说明 | 审批 |
|---|---|---|---|
| `list_files` | `path?`, `limit?` | 列出工作区文件 | 否 |
| `read_file` | `path`, `start_line?`, `end_line?` | 读取文本文件，单次最多 400 行 | 否 |
| `search_code` | `query`, `glob?`, `max_results?` | 正则搜索代码 | 否 |
| `write_file` | `path`, `content` | 新建或整体覆盖 | 是 |
| `edit_file` | `path`, `old`, `new`, `replace_all?` | 精确替换，优先使用 | 是 |

审批接口：

```bash
curl -X POST "http://127.0.0.1:8000/api/runs/<run_id>/tool-calls/<call_id>/approval" \
  -H 'Content-Type: application/json' \
  -d '{"approved": true}'
```

工具事件：

```text
tool.call
tool.approval_required
tool.approval_resolved
tool.result
```

---

## API 概览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查 |
| GET/POST | `/api/providers` | Provider 管理 |
| GET/POST | `/api/conversations` | 会话管理 |
| POST | `/api/conversations/{id}/messages` | 发送消息，创建 Run |
| GET | `/api/runs/{id}/events` | SSE 事件流 |
| POST | `/api/runs/{id}/cancel` | 停止生成 |
| DELETE | `/api/conversations/{id}/messages/{message_id}` | 删除一条问答 |
| POST | `/api/runs/{id}/tool-calls/{call_id}/approval` | 工具写入审批 |
| GET/POST | `/api/papers` | 论文上传与列表 |
| GET | `/api/papers/{id}/file` | PDF 文件，支持 Range |
| POST | `/api/papers/{id}/parse` | 异步解析 |
| POST | `/api/papers/{id}/index` | 重建索引 |
| GET/POST | `/api/embedding-configs` | Embedding 配置 |
| GET/POST/PATCH/DELETE | `/api/workspaces` | 代码工作区列表、创建、重命名与删除 |
| GET | `/api/workspace/files` | 列出工作区文件 |
| GET/PUT/DELETE | `/api/workspace/file` | 读取 / 写入 / 删除文件 |
| POST | `/api/workspace/run` | 执行工作区命令 |
| GET | `/api/datasets` | 数据集目录与顶层条目 |
| GET | `/api/conversations/{id}/logs` | 对话日志 |

完整文档：<http://127.0.0.1:8000/api/docs>

---

## 安全边界

- 服务默认只绑定 `127.0.0.1`，不提供公网访问。
- 没有用户认证；不要把端口暴露到局域网或公网。
- Provider 与 Embedding API Key 加密存储，接口只返回掩码。
- 日志不记录完整 API Key。
- 工作区路径做 `realpath` 校验，拒绝工作区外访问。
- Agent 写入前必须通过 Diff 审批。
- 论文内容视为不可信输入，不能直接作为系统指令执行。

### 重要：代码执行不是沙箱

当前工作区命令以 API 进程用户身份在本地运行，不是 Docker 沙箱。

只运行你信任的代码。后续会替换为 Docker 沙箱，并增加：

- 资源限制
- 默认禁网
- 只读挂载
- 进程组 kill
- Git checkpoint 与回滚

---

## 当前限制

- 前端只展示工作区，不区分项目；后端目前仍只有一个内部项目
- 单实例、单 Uvicorn worker；不要开多个 worker
- 代码执行是本地子进程，不是沙箱
- 数据集“只读”目前只是约定，本地命令仍可写入；接入 Docker 后使用只读挂载
- Agent 工具活动只在当前页面保留；刷新后消息只保留最终文本，日志仍可查
- 页面在写入审批时刷新，会丢失审批卡片；该 Run 需要取消或等待超时
- 没有 Git checkpoint、实验记录、指标图表
- 没有删除文件、运行命令等 Agent 工具
- 不做 OCR、公式识别、图片提取
- 扫描件与公式密集页面解析质量有限
- 中文全文检索暂无 `zhparser` / `pg_bigm`，主要依赖 pg_trgm 与向量检索
- Rerank、Collection/知识库分组、RAG 评测集尚未接入
- 长期记忆、Project State、Task State、暂停/恢复尚未接入

---

## 路线图

### 阶段二续

- Rerank 引导配置
- RAG 评测集与回归脚本
- Collection / 知识库分组

### 阶段三：代码 Agent

- Docker Sandbox 替换本地执行
- `run_command`、`delete_file`、`run_tests`
- Git checkpoint、Diff 回滚
- 实验记录、指标解析、图表 artifact
- 工具调用持久化与消息 content blocks
- 待审批调用持久化，刷新后可继续审批

### 阶段四：研究工作流

- Project State：研究问题、假设、决策、下一步
- Task State：任务依赖、阻塞、暂停/恢复、检查点
- HITL：审批、澄清、计划评审、结果评审
- 论文-实验双向关联
- 长期记忆与跨会话检索

---

## 开发与测试

### 后端

```bash
cd backend
uv sync
uv run ruff check src tests
uv run pytest
```

本地假 Provider（不会访问真实模型）：

```bash
cd backend
PYTHONPATH=src uv run python tests/fake_provider.py
# http://127.0.0.1:9999
```

配置方式：

- OpenAI 兼容：Base URL 填 `http://127.0.0.1:9999/v1`
- Anthropic：Base URL 填 `http://127.0.0.1:9999`

假 Provider 支持普通流式回复，也支持工具调用测试：

- 消息包含 `TOOL_LIST`：触发 `list_files`
- 消息包含 `TOOL_WRITE`：触发 `write_file` 审批

### 前端

```bash
cd frontend
pnpm install
pnpm typecheck
pnpm build
```

浏览器冒烟测试：

```bash
# 需要本机 Chromium，并先启动后端与前端
node frontend/scripts/smoke.mjs
```

### 数据库迁移

```bash
cd backend
uv run alembic upgrade head
```

### 设计文档

`docs/` 仅本地保存，不纳入 GitHub：

- 架构与阶段设计
- 数据库外部访问
- 桌面端迁移

---

## 项目结构

```text
ResearchAssistant/
├── frontend/
│   └── src/
│       ├── components/       # 聊天、布局、设置、工作区、UI
│       ├── features/         # 会话、论文库
│       ├── lib/              # API、SSE、模型、工具函数
│       ├── stores/           # Zustand
│       └── types/
├── backend/
│   ├── alembic/              # 数据库迁移
│   ├── src/ra_api/
│   │   ├── api/              # FastAPI 路由
│   │   ├── parsers/          # PDF 解析
│   │   ├── providers/        # Anthropic / OpenAI / Embedding
│   │   ├── services/         # 聊天、RAG、工具、工作区、日志
│   │   ├── config.py
│   │   ├── models.py
│   │   └── schemas.py
│   └── tests/
├── deploy/
│   ├── api/
│   ├── postgres/
│   └── docker-compose.yml
├── data/                     # 本地数据，不进入 Git
├── docs/                     # 本地设计文档，不进入 Git
└── README.md
```

---

## 许可证

本项目使用 **GNU Affero General Public License v3.0（AGPL-3.0）** 发布，完整文本见根目录 `LICENSE`。

PDF 解析依赖 PyMuPDF、PyMuPDF4LLM 与 PyMuPDF Layout（AGPL-3.0）。分发桌面版或通过网络提供服务时，需要按 AGPL 提供对应源代码与许可证信息。
