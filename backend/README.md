# ResearchAssistant Backend

FastAPI + PostgreSQL 后端：Provider 配置、会话/消息持久化、SSE 流式对话、PDF 论文库、带页码引用的 RAG、代码工作区与 Agent 读写工具。

## 已实现

- FastAPI 应用，路由前缀 `/api`
- PostgreSQL + SQLAlchemy 2 async + Alembic
- 默认项目自动创建（当前没有多项目 UI）
- Provider 配置 CRUD
  - Anthropic Messages API
  - OpenAI Chat Completions 兼容（DeepSeek、Qwen、OpenRouter、Ollama、vLLM 等）
  - API Key 使用 Fernet 加密入库，接口只返回掩码
  - `POST /api/providers/{id}/test` 做一次真实流式连通性检查
- 会话 CRUD 与消息历史
- 删除单条问答：`DELETE /api/conversations/{id}/messages/{message_id}`，同时删除对应 Run、RunEvent、RunLog 和引用
- 发送消息后创建 Run，后台流式调用模型
- SSE 事件流：`run.started` / `message.delta` / `message.completed` / `run.completed` / `message.failed` / `run.failed` / `run.cancelled`
- 停止生成：`POST /api/runs/{id}/cancel`
- 断线重连：SSE 支持 `Last-Event-ID` 与 `?after_seq=`
- 启动时把上次未完成的 Run 标记为失败，避免卡在 running
- 同一会话同一时间只允许一个活跃 Run（数据库部分唯一索引 + 应用检查）
- 论文库（阶段二）
  - `POST /api/papers` 上传 PDF，流式写入 `data/tmp` 后移动到 `data/files`
  - 按 `sha256` 去重（同一项目内唯一），校验 `%PDF-` 文件头与大小上限
  - `paper` 与 `file_object` 元数据写入 PostgreSQL，PDF 原文保留在文件系统
  - 列表、搜索、详情、元数据更新、删除
  - `GET /api/papers/{id}/file` 返回 PDF，支持 HTTP Range（供内置阅读器翻页）
  - 文件响应支持 `?download=1` 强制下载
- 异步解析（阶段二）
  - 上传完成后立即返回，`task` 表记录解析作业，5 个后台 worker 并发消费
  - 每个任务在独立子进程中运行 PyMuPDF4LLM，单篇超时 60 秒
  - 最多 100 页；上传时用 PyMuPDF 预检页数、加密与可读性
  - 输出 `document.json`（页面、块、章节、页码、bbox、warnings）和 `parsed.md`
  - 支持 `POST /api/papers/{id}/parse` 重新解析
  - `GET /api/papers/{id}/document`、`GET /api/papers/{id}/markdown` 读取解析结果
  - 当前不做 OCR、公式识别和图片提取；图形内部文字会被丢弃，只保留题注与正文
  - 首页作者/单位行会从正文中剔除，并尽量补全论文作者元数据
  - 公式或公式密集段落会被识别并过滤，同时在 warnings 中提示数量
  - 残留的 `<sup>`/`<sub>`/`<br>` 等 HTML 标签会清理为纯文本
  - 扫描件会明确失败或产生 warning
- RAG（阶段二）
  - 解析完成后自动进入 `index_paper` 任务：结构感知父/子分块并写入 `chunk`
  - 父块约 1200 tokens，子块约 400 tokens，重叠 60 tokens；按章节分组并保留页码
  - 参考文献、公式、图内文字、作者/单位行不进入索引
  - Embedding 配置 CRUD：OpenAI 兼容 `/embeddings`，API Key 加密存储
  - 配置时自动调用测试请求并发现向量维度
  - 混合检索：pgvector 余弦相似度 + PostgreSQL 全文/trigram，使用 RRF 融合
  - 未配置 Embedding 时自动退化为全文检索
  - 回答注入证据片段，消息保存结构化 `citations`（论文、页码、章节、原文片段）
  - SSE 增加 `message.citations` 事件；`conversation.use_rag` 控制是否启用检索
  - 支持单篇 `POST /api/papers/{id}/index` 与全部 `POST /api/papers/index-all`
- 对话日志
  - `run_log` 表记录每轮 Run 的 `run / rag / llm` 阶段事件
  - RAG：查询、命中论文/页码/章节/分数、引用数量、Embedding 状态与耗时
  - LLM：Provider、模型、历史消息数、系统提示长度、首 token 延迟、token 用量、输出长度
  - 失败、额度不足、取消都会写入 error/warning 日志
  - `GET /api/conversations/{id}/logs?limit=200` 返回最近日志
  - 日志写入使用独立事务，不影响正常对话；删除会话时数据库日志级联删除
  - 同时追加写入本地文件：`data/logs/conversations/{conversation_id}.log`
  - 文件为纯文本，一行一个事件，包含时间、阶段、事件、Run、耗时、消息和 JSON payload
  - 文件日志不自动轮转，也不随会话删除；需要时手动清理 `data/logs/`
- 代码工作区（阶段三预览）
  - 一个研究项目支持多个 workspace，会话通过 `workspace_id` 绑定其中一个
  - 所有工作区位于 `data/workspace/{workspace_id}/`，只有一层哈希目录
  - 旧版工作区目录在首次访问时自动迁移
  - `GET/POST/PATCH/DELETE /api/workspaces` 列出、创建、重命名、删除工作区
  - 删除工作区时关联会话自动迁移到默认工作区，目录文件一并删除
  - `GET /api/workspace/files?workspace_id=` 列出文件；`GET/PUT/DELETE /api/workspace/file?path=&workspace_id=` 读写删除
  - `POST /api/workspace/run` 在指定工作区执行命令，返回退出码、stdout、stderr、耗时与超时标记
  - 切换会话的 `workspace_id` 后，代码面板与 Agent 工具都会使用新工作区
  - 不提供“直接运行聊天代码”的接口；聊天代码块只能保存为工作区文件，再由用户在代码面板运行
  - 路径校验拒绝绝对路径、`..`、`.git` 与符号链接逃逸；单文件默认上限 1 MB
  - 命令默认超时 60 秒，输出默认截断到 100k 字符；环境变量只保留必要项并注入 `PYTHONPATH`
  - 所有实验共享 `data/dataset/`，执行时注入 `RA_DATASET_DIR`；`GET /api/datasets` 返回数据集根目录与顶层条目
  - **当前执行的是本地子进程，不是沙箱**，以 API 进程用户身份运行；仅用于本机可信代码
  - Docker 沙箱、Git checkpoint 与实验记录尚未接入
- Agent 读写工具（阶段三预览）
  - 只读：`list_files`、`read_file`、`search_code`
  - 写入：`write_file`、`edit_file`（旧串→新串，优先于整文件覆盖）
  - 聊天服务支持 Anthropic tool use 与 OpenAI function calling，自动执行多轮工具调用
  - 写入工具先产生 Diff 并通过 SSE `tool.approval_required` 等待用户确认
  - 用户通过 `POST /api/runs/{run_id}/tool-calls/{call_id}/approval` 允许或拒绝
  - 工具事件：`tool.call`、`tool.approval_required`、`tool.approval_resolved`、`tool.result`
  - 默认最多 8 步；所有工具调用写入 `run_event` 与 `run_log`
  - 工具活动目前只在当前页面会话中展示，尚未写入消息内容块

## 本地运行

### 1. 准备 PostgreSQL

正式方式（在仓库根目录执行）：

```bash
docker-compose -f deploy/docker-compose.yml up --build
```

如果提示 `unknown command: docker compose`，使用上面的独立 `docker-compose` 命令；
如果已安装 Compose v2 插件，也可以使用 `docker compose -f ...`。

这会启动：

- `postgres`：`pgvector/pgvector:pg16`，数据在 `./data/postgres`
- `api`：`http://127.0.0.1:8000`
- 端口只映射到 `127.0.0.1`，不允许局域网访问

如果本机已有 PostgreSQL，也可以手动指定连接串：

```bash
cd backend
cp .env.example .env
# 编辑 RA_DATABASE_URL
uv sync
uv run alembic upgrade head
PYTHONPATH=src uv run uvicorn ra_api.main:app --host 127.0.0.1 --port 8000
```

开发时如果希望启动自动建表，可设置 `RA_AUTO_CREATE_TABLES=true`，但正式方式仍建议 Alembic。

### 2. 健康检查

```bash
curl http://127.0.0.1:8000/api/health
```

### 3. API 文档

- Swagger UI：`http://127.0.0.1:8000/api/docs`
- OpenAPI：`http://127.0.0.1:8000/api/openapi.json`

## 数据库外部连接

连接说明仅本地保存在 `docs/database-access.md`（该目录不纳入 Git）。

## IDE 配置（PyCharm / VS Code）

后端采用 `src` 布局，`ra_api` 不是安装进 venv 的包，所以 IDE 必须知道源码根：

- **PyCharm**
  1. `Settings → Project → Python Interpreter` 选择现有解释器：
     `backend/.venv/bin/python`
  2. 如果项目没有使用仓库内的 `.idea` 配置，手动右键 `backend/src` →
     `Mark Directory as → Sources Root`，并标记 `backend/tests` 为 Test Sources Root。
  3. 仓库内的 `.idea/ResearchAssistant.iml` 已包含上述源码根与排除目录。
- **VS Code / Pylance**
  仓库根目录的 `pyrightconfig.json` 已配置 `extraPaths`、venv 与 Python 版本。

命令行的 `uv run` 使用 `PYTHONPATH=src`（或 `--app-dir src`），
pytest 通过 `pyproject.toml` 的 `pythonpath = ["src"]` 解析导入；
IDE 不会自动读取这些运行时参数，因此需要单独配置。

## 在 PyCharm 中运行

仓库已包含两个运行配置（`.idea/runConfigurations/`）：

- **Alembic Upgrade**：执行 `alembic upgrade head`
- **Backend API**：以 `127.0.0.1:8000` 启动 uvicorn，可直接打断点调试

推荐流程：

1. 只启动 PostgreSQL（不要启动 api 容器，避免和 PyCharm 的 8000 端口冲突）：
   ```bash
   docker-compose -f deploy/docker-compose.yml up -d postgres
   ```
2. 在 PyCharm 中运行 `Alembic Upgrade`
3. 运行 `Backend API`
4. 前端仍在终端运行：
   ```bash
   cd frontend
   pnpm dev
   ```

如果使用完整的 `docker-compose up --build` 启动后端，则不需要在 PyCharm 中运行
`Backend API`，两者会争用同一端口。

## 典型调用流程

```bash
BASE=http://127.0.0.1:8000/api

# 1. 配置 Provider
PROVIDER=$(curl -s -X POST "$BASE/providers" \
  -H 'Content-Type: application/json' \
  -d '{
    "name": "My Provider",
    "protocol": "openai_compatible",
    "base_url": "https://api.deepseek.com/v1",
    "api_key": "sk-...",
    "model": "deepseek-chat"
  }')

# 2. 创建会话
CONV=$(curl -s -X POST "$BASE/conversations" \
  -H 'Content-Type: application/json' \
  -d '{}')

# 3. 发送消息（返回 run_id）
RUN=$(curl -s -X POST "$BASE/conversations/<conversation_id>/messages" \
  -H 'Content-Type: application/json' \
  -d '{"content": "介绍一下你自己"}')

# 4. 订阅 SSE
curl -N "$BASE/runs/<run_id>/events"

# 5. 需要时停止
curl -X POST "$BASE/runs/<run_id>/cancel"
```

论文库：

```bash
# 上传 PDF（返回 paper 元数据；重复文件返回 409）
curl -F "file=@paper.pdf;type=application/pdf" "$BASE/papers"

# 列表 / 详情 / 重命名
curl "$BASE/papers"
curl "$BASE/papers/<paper_id>"
curl -X PATCH "$BASE/papers/<paper_id>" \
  -H 'Content-Type: application/json' \
  -d '{"title":"Attention Is All You Need","year":2017}'

# 在线阅读（支持 Range）或下载
curl -I "$BASE/papers/<paper_id>/file"
curl -OJ "$BASE/papers/<paper_id>/file?download=1"

# 异步解析 / 重新解析
curl -X POST "$BASE/papers/<paper_id>/parse"

# 解析结果
curl "$BASE/papers/<paper_id>/document"
curl "$BASE/papers/<paper_id>/markdown"

# 建立 / 重建索引
curl -X POST "$BASE/papers/<paper_id>/index"
curl -X POST "$BASE/papers/index-all"

# 删除论文、PDF 与解析产物
curl -X DELETE "$BASE/papers/<paper_id>"

# 查看会话的 RAG / LLM 调用日志
curl "$BASE/conversations/<conversation_id>/logs?limit=200"
```

代码工作区：

```bash
# 工作区列表 / 创建 / 重命名
curl "$BASE/workspaces"
curl -X POST "$BASE/workspaces" \
  -H 'Content-Type: application/json' -d '{"name":"实验仓库 A"}'
curl -X PATCH "$BASE/workspaces/<workspace_id>" \
  -H 'Content-Type: application/json' -d '{"name":"新名称"}'
curl -X DELETE "$BASE/workspaces/<workspace_id>"

# 文件列表（不传 workspace_id 时使用默认工作区）
curl "$BASE/workspace/files?workspace_id=<workspace_id>"

# 写入 / 读取 / 删除（路径相对于工作区）
curl -X PUT "$BASE/workspace/file" \
  -H 'Content-Type: application/json' \
  -d '{"path":"src/train.py","content":"print(\"hello\")\n","workspace_id":"<workspace_id>"}'
curl "$BASE/workspace/file?path=src%2Ftrain.py&workspace_id=<workspace_id>"
curl -X DELETE "$BASE/workspace/file?path=src%2Ftrain.py&workspace_id=<workspace_id>"

# 执行命令
curl -X POST "$BASE/workspace/run" \
  -H 'Content-Type: application/json' \
  -d '{"command":"python src/train.py","timeout_seconds":60,"workspace_id":"<workspace_id>"}'

# 数据集目录与顶层条目
curl "$BASE/datasets"

# 允许 / 拒绝 Agent 的写入工具
curl -X POST "$BASE/runs/<run_id>/tool-calls/<call_id>/approval" \
  -H 'Content-Type: application/json' \
  -d '{"approved": true}'
```

在实验代码中读取共享数据集：

```python
import os

DATA = os.environ["RA_DATASET_DIR"]
# 例如 DATA/cifar-10-batches-py
```

Embedding 配置：

```bash
# 新建时会真实调用 /embeddings，并自动记录向量维度
curl -X POST "$BASE/embedding-configs" \
  -H 'Content-Type: application/json' \
  -d '{
    "name": "My Embedding",
    "base_url": "https://api.openai.com/v1",
    "api_key": "sk-...",
    "model": "text-embedding-3-small",
    "batch_size": 10
  }'

# 列表 / 测试 / 设默认 / 删除
curl "$BASE/embedding-configs"
curl -X POST "$BASE/embedding-configs/<config_id>/test"
curl -X PATCH "$BASE/embedding-configs/<config_id>" \
  -H 'Content-Type: application/json' -d '{"is_default": true}'
curl -X DELETE "$BASE/embedding-configs/<config_id>"
```

## 数据与安全

- 数据目录：`RA_DATA_DIR`，默认仓库根目录 `data/`；相对路径按仓库根目录解析
- PDF 存储：`data/files/projects/{project_id}/papers/{paper_id}/original.pdf`
- 解析产物：同目录下的 `document.json`、`parsed.md`
- 代码工作区：`data/workspace/{workspace_id}/`
- 共享数据集：`data/dataset/`（可用 `RA_DATASET_DIR` 覆盖；约定只读）
- 分块与向量：PostgreSQL `chunk`、`chunk_embedding`（pgvector）
- 上传大小上限：`RA_MAX_PDF_SIZE_MB`，默认 100 MB
- 解析上限：`RA_PARSE_MAX_PAGES` 默认 100 页，`RA_PARSE_TIMEOUT_SECONDS` 默认 60 秒，`RA_PARSE_CONCURRENCY` 默认 5
- RAG 参数：`RA_CHUNK_*`、`RA_RAG_*`、`RA_EMBEDDING_TIMEOUT_SECONDS`
- 工作区参数：`RA_WORKSPACE_MAX_FILE_BYTES`、`RA_WORKSPACE_MAX_FILES`、`RA_WORKSPACE_OUTPUT_MAX_CHARS`、`RA_WORKSPACE_RUN_TIMEOUT_SECONDS`、`RA_WORKSPACE_MAX_TIMEOUT_SECONDS`
- 数据集参数：`RA_DATASET_DIR`，默认 `data/dataset`
- Agent 参数：`RA_AGENT_TOOLS_ENABLED`、`RA_AGENT_MAX_STEPS`、`RA_AGENT_TOOL_APPROVAL_TIMEOUT_SECONDS`
- 加密密钥：`RA_SECRET_KEY`；未设置时自动生成 `data/secret.key`（权限 `0600`）
- API Key 不会通过 API 回显，只返回 `sk-…abcd` 形式的掩码
- 无用户认证，服务只能绑定 `127.0.0.1`
- 当前向量检索使用精确扫描；数据量较大时再加按模型的 HNSW 部分索引
- `run_log` 目前没有自动清理/保留策略，长期使用需要定期归档
- Rerank、Collection/知识库分组和 RAG 评测集尚未接入
- 中文全文检索暂无 `zhparser` / `pg_bigm`，主要依赖 pg_trgm 与向量检索

## 测试

```bash
cd backend
uv run ruff check src tests
uv run pytest
```

本地假 Provider（用于手工联调，不会访问真实模型）：

```bash
cd backend
PYTHONPATH=src uv run python tests/fake_provider.py
# http://127.0.0.1:9999
```

将它配置成 `openai_compatible`，Base URL 填 `http://127.0.0.1:9999/v1`；或配置成 `anthropic`，Base URL 填 `http://127.0.0.1:9999`。
同一个假服务也提供 `/v1/embeddings`，可用于 Embedding 配置和索引联调。

## 已知限制

- 单实例、单进程运行管理器（`asyncio.Task`）；不要开多个 Uvicorn worker
- 只有默认项目，没有项目切换
- 流式事件使用数据库轮询（150ms）；后续可换 `LISTEN/NOTIFY`
- 前端已接入这些 API；前端开发服务器需要与后端同时运行
- 解析器是 PyMuPDF4LLM（AGPL-3.0）；项目整体按 AGPL-3.0 发布
- 当前不启用 OCR、公式识别和图片提取；扫描件与公式密集页面质量有限
- 解析并发为 5 个独立子进程，内存占用会随并发上升
- 代码工作区当前是本地子进程执行，**不是安全沙箱**；不要运行不可信代码
- 工作区支持创建/切换/重命名/删除；删除默认工作区会被拒绝
- 工作区尚未接入 Git checkpoint、Docker 沙箱与实验记录
- Docker 镜像尚未包含 `zhparser` / `pg_bigm`
