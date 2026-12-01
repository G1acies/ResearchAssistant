# ResearchAssistant

研究工作台：论文库 + 带引用的 RAG + 代码实验 Agent + 持久多轮对话。

当前进度：**阶段二（论文与 RAG）核心链路已打通，阶段三代码工作区已开始**。PDF 上传、异步解析、结构感知分块、Embedding 配置、pgvector/全文混合检索与带页码引用均已接入；同时新增了本地代码工作区、文件编辑与命令执行预览。

## 目录

| 目录 | 内容 |
|---|---|
| `frontend/` | React + TypeScript + Vite + Tailwind + Zustand |
| `backend/` | FastAPI + PostgreSQL + SQLAlchemy + Alembic |
| `deploy/` | Docker Compose、API Dockerfile、PostgreSQL 初始化 |

> `docs/` 设计文档仅本地保存，不纳入 GitHub。

## 启动后端

在仓库根目录：

```bash
docker-compose -f deploy/docker-compose.yml up --build
```

如果本机已安装 Docker Compose v2 插件，也可以用：

```bash
docker compose -f deploy/docker-compose.yml up --build
```

如果提示 `unknown command: docker compose`，说明只有独立的 `docker-compose`，
使用上面的第一条命令即可。

- API：`http://127.0.0.1:8000`
- Swagger：`http://127.0.0.1:8000/api/docs`
- PostgreSQL：仅映射 `127.0.0.1:5432`
- 数据：`./data/postgres`、`./data/secret.key`、`./data/files`（PDF 原文）、`./data/workspace`（代码工作区）、`./data/dataset`（共享数据集）

本地不使用 Docker 的开发方式见 `backend/README.md`。

## IDE 说明

后端使用 `backend/src` 源码布局。PyCharm 请将解释器设为
`backend/.venv/bin/python`，并将 `backend/src` 标记为 Sources Root。
仓库内的 `.idea` 与根目录 `pyrightconfig.json` 已做对应配置。
详见 `backend/README.md`。

## 停止 Docker 服务

在仓库根目录执行：

```bash
# 停止容器，保留容器与数据
docker-compose -f deploy/docker-compose.yml stop

# 停止并删除容器/网络（推荐日常使用）
docker-compose -f deploy/docker-compose.yml down

# 只停止 API，保留 PostgreSQL
docker-compose -f deploy/docker-compose.yml stop api

# 查看状态
docker-compose -f deploy/docker-compose.yml ps

# 查看日志
docker-compose -f deploy/docker-compose.yml logs -f api
```

`down` 不会删除本项目的数据，因为 PostgreSQL 使用的是绑定目录
`./data/postgres`。如果要彻底清空数据（会丢失会话、Provider 密钥和论文文件）：

```bash
docker-compose -f deploy/docker-compose.yml down
rm -rf data
```

如果在终端前台运行了 `up`，按 `Ctrl+C` 停止，再执行 `down` 清理容器。

## 启动前端

```bash
# 仓库根目录即可
pnpm dev
# 等价于 cd frontend && pnpm dev
# http://127.0.0.1:5173
```

如果浏览器显示无响应，先检查运行 `pnpm dev` 的终端：
进程可能被 `Ctrl+Z` 挂起，执行 `fg` 恢复，或重新运行 `pnpm dev`。

前端说明见 `frontend/README.md`。

## 当前能力

- 前端：多会话、真实 SSE 流式、停止/重试、PostgreSQL 持久化、Provider 管理、浅色/深色主题
- 后端：Provider CRUD 与加密存储、会话 CRUD、消息历史、SSE 流式对话、停止生成、断线重连
- 论文库：PDF 批量上传（拖拽）、SHA-256 去重、文件存储、元数据列表、内置 PDF 阅读器、重命名与删除
- 异步解析：上传后后台任务队列解析为结构化 `document.json` 与 `parsed.md`，5 并发、60 秒超时、最多 100 页；支持失败重试与重新解析
- 阅读器支持 PDF / Markdown 双视图，Markdown 按页展示
- RAG：结构感知父/子分块、OpenAI 兼容 Embedding API、pgvector 向量检索 + PostgreSQL 全文/trigram 检索、RRF 融合
- 回答带页码、章节和原文片段引用，点击引用可跳转到 PDF 对应页
- 未配置 Embedding 时自动退化为全文检索；切换模型后可在论文库或设置中重建全部索引
- 对话日志：记录每轮 RAG 检索、LLM 请求、首 token 延迟、用量、失败与取消；可在工作区「日志」查看，同时按对话写入 `data/logs/conversations/*.log`
- 代码工作区（阶段三预览）：项目级 `data/workspace/{project_id}`，支持文件新建/编辑/保存/删除、命令运行与输出查看；聊天中的代码块只能保存为工作区文件，再从代码面板运行
- 共享数据集：`data/dataset/`，执行实验时通过环境变量 `RA_DATASET_DIR` 读取；代码面板可查看顶层数据集并复制路径
- 当前代码执行为本地子进程，不是沙箱；只执行可信代码。Docker 沙箱与 Agent 工具循环将在后续接入
- 支持 Anthropic Messages API 与 OpenAI Chat Completions 兼容协议
- 无用户认证，服务只绑定本机回环地址

## 下一步

1. 阶段二续：Rerank 引导配置、RAG 评测集、Collection/知识库分组
2. 阶段三：Docker 沙箱替换本地执行、Tool Registry、Agent 工具循环、Git checkpoint 与实验记录
3. 阶段四：Project State、Task State、暂停/恢复、HITL、论文-实验同步、长期记忆

## 许可证

本项目使用 **GNU Affero General Public License v3.0（AGPL-3.0）** 发布，完整文本见根目录 `LICENSE`。

PDF 解析依赖 PyMuPDF、PyMuPDF4LLM 与 PyMuPDF Layout（AGPL-3.0）。分发桌面版或通过网络提供服务时，需要按 AGPL 提供对应源代码与许可证信息。
