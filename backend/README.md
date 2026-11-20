# ResearchAssistant Backend — 阶段一 + 阶段二 PDF

FastAPI + PostgreSQL 后端：Provider 配置、会话/消息持久化、SSE 流式对话、停止生成，以及 PDF 论文库。

## 已实现

- FastAPI 应用，路由前缀 `/api`
- PostgreSQL + SQLAlchemy 2 async + Alembic
- 默认项目自动创建（阶段一没有多项目 UI）
- Provider 配置 CRUD
  - Anthropic Messages API
  - OpenAI Chat Completions 兼容（DeepSeek、Qwen、OpenRouter、Ollama、vLLM 等）
  - API Key 使用 Fernet 加密入库，接口只返回掩码
  - `POST /api/providers/{id}/test` 做一次真实流式连通性检查
- 会话 CRUD 与消息历史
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

# 删除论文、PDF 与解析产物
curl -X DELETE "$BASE/papers/<paper_id>"
```

## 数据与安全

- 数据目录：`RA_DATA_DIR`，默认 `./data`
- PDF 存储：`data/files/projects/{project_id}/papers/{paper_id}/original.pdf`
- 解析产物：同目录下的 `document.json`、`parsed.md`
- 上传大小上限：`RA_MAX_PDF_SIZE_MB`，默认 100 MB
- 解析上限：`RA_PARSE_MAX_PAGES` 默认 100 页，`RA_PARSE_TIMEOUT_SECONDS` 默认 60 秒，`RA_PARSE_CONCURRENCY` 默认 5
- 加密密钥：`RA_SECRET_KEY`；未设置时自动生成 `data/secret.key`（权限 `0600`）
- API Key 不会通过 API 回显，只返回 `sk-…abcd` 形式的掩码
- 无用户认证，服务只能绑定 `127.0.0.1`
- 当前已完成 PDF 上传与元数据管理；解析为 Markdown、分块、Embedding 尚未接入
- `zhparser` / `pg_bigm` 延后到检索功能接入时再加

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

## 已知限制

- 单实例、单进程运行管理器（`asyncio.Task`）；不要开多个 Uvicorn worker
- 只有默认项目，没有项目切换
- 流式事件使用数据库轮询（150ms）；后续可换 `LISTEN/NOTIFY`
- 前端已接入这些 API；前端开发服务器需要与后端同时运行
- 解析器是 PyMuPDF4LLM（AGPL-3.0）；项目整体按 AGPL-3.0 发布
- 当前不启用 OCR、公式识别和图片提取；扫描件与公式密集页面质量有限
- 解析并发为 5 个独立子进程，内存占用会随并发上升
- Docker 镜像尚未包含 `zhparser` / `pg_bigm`
