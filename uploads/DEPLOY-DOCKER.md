# ERP 智能采购助手 — 本地 Docker 部署说明

本文档记录本次在 `E:\Agent项目\ERP智能采购助手项目源码` 完成的本地 Docker 化部署。
**上游仓库不含任何 Dockerfile / docker-compose，Docker 层为本地编写。**

---

## 一、服务与端口

| 服务 | 容器名 | 镜像 | 宿主机端口 | 说明 |
|---|---|---|---|---|
| MongoDB | `erp-mongodb` | `mongo:6.0` | 未暴露（仅内网） | 会话 / Store / Checkpointer 持久化 |
| 沙箱镜像构建 | `erp-sandbox-base` | `erp-agent-sandbox:latest` | — | 仅构建镜像后退出 |
| 常驻沙箱 | `erp-sandbox` | `erp-agent-sandbox:latest` | — | Agent 代码执行环境（matplotlib 已预装） |
| MCP Server | `erp-mcp-server` | `erp-agent-backend:latest` | **9000** | 23 个 ERP 工具网关（SSE） |
| Backend API | `erp-backend` | `erp-agent-backend:latest` | **8000** | FastAPI + DeepAgent |
| Frontend | `erp-frontend` | `erp-agent-frontend:latest` | **3000** | Next.js 16 |

访问入口：**http://localhost:3000**

---

## 二、启动 / 运维命令

```bash
# 构建并启动全部服务（首次约 15–25 分钟，取决于网络）
docker compose up -d --build

# 仅启动（镜像已构建）
docker compose up -d

# 查看状态 / 日志
docker compose ps
docker compose logs -f backend

# 停止（保留 MongoDB 数据）
docker compose down

# 停止并清空数据卷（慎用）
docker compose down -v
```

启动顺序由 `depends_on` 固化：
`mongodb → sandbox-base → sandbox → mcp-server → backend → frontend`

---

## 三、环境变量（`.env`）

`.env` 已被 `.gitignore` 忽略，不会提交。compose 读取它做变量替换并注入容器。

| 变量 | 必填 | 说明 |
|---|---|---|
| `DASHSCOPE_API_KEY` | **是** | 通义千问 API Key（阿里云百炼） |
| `LLM_MODEL` | 否 | 默认 `qwen-plus` |
| `ERP_BASE_URL` | 否 | 默认 `http://47.92.108.163:8081`（公网演示 ERP） |
| `MONGODB_DB_NAME` | 否 | 默认 `erp_agent` |
| `SANDBOX_IMAGE` | 否 | 默认 `erp-agent-sandbox:latest` |
| `PIP_INDEX_URL` | 否 | 默认阿里云 PyPI 镜像 |
| `NPM_REGISTRY` | 否 | 默认 npmmirror |

> 容器内地址一律使用 compose 服务名（`mongodb` / `mcp-server`），不要用 `localhost`。
> `.env` **不会**打进镜像：`src/agent/env_utils.py` 使用 `load_dotenv(override=True)`，
> 若镜像内存在 `.env` 会覆盖 compose 注入的环境变量，故用 `.dockerignore` 排除。

### 更换 API Key

```bash
# 1. 编辑 .env，修改 DASHSCOPE_API_KEY
# 2. 仅重启后端（无需重新构建镜像）
docker compose restart backend
```

---

## 四、本次部署对源码的改动（共 3 处）

### 1. 新增 Docker 层（仓库原本没有）
- `docker/backend.Dockerfile` — 同一镜像承载 MCP(:9000) 与 API(:8000)
- `docker/sandbox.Dockerfile` — 自定义沙箱镜像（预装 matplotlib/pandas/numpy + 中文字体）
- `frontend/Dockerfile` — Next.js 多阶段构建
- `docker-compose.yml`、`.dockerignore`、`frontend/.dockerignore`、`.env`

### 2. `requirements.txt` — 固定 deepagents 版本
```diff
- deepagents>=0.6.0
+ deepagents>=0.6.0,<0.7.0
```
原因：0.7 移除了 backend factory 支持，而 `src/agent/main_agent.py:253` 的
`backend_factory(rt)` 是 0.6.x API。未改业务代码，仅锁定依赖版本。

### 3. `src/agent/tools/chart_generator.py` — 修复中文字体检测
原实现用 `try/except` 包裹 `plt.rcParams['font.sans-serif'] = [font]`，
但赋值永不抛异常，导致始终选中 `SimHei`（Windows 专有字体，Linux 沙箱内不存在），
静默回退 DejaVu Sans，中文全部渲染成方框。
现改为真实检测已安装字体，**保持原有优先级顺序不变**
（SimHei → Microsoft YaHei → WenQuanYi Micro Hei → DejaVu Sans）。
已实测：中文标题 / 坐标轴 / 供应商名称渲染正常，missing-glyph 警告从 17 → 0。

---

## 五、关键设计决策

1. **常驻沙箱容器 `erp-sandbox`**
   `main_agent.py:220` 通过 `DockerSandboxBackend(container_name="erp-sandbox")`
   连接一个**已存在**的容器，自身不会创建。若缺失会回退 `LocalShellBackend`，
   而该后端没有 `write_file`，导致 14 个技能文件同步全部失败、图表不可用。
   因此 compose 中常驻提供，容器名固定为 `erp-sandbox`。

2. **自定义沙箱镜像而非 `python:3.11-slim`**
   `sandbox_setup.create_secure_sandbox()` 以 `read_only=True` + tmpfs 启动容器，
   运行期 `pip install` 无法写入 site-packages。因此 matplotlib/pandas/numpy
   与中文字体必须预装在镜像内，否则图表生成必然失败。

3. **Docker socket 挂载**
   `docker.from_env()` 要求后端能访问宿主机 Docker 守护进程，
   compose 已挂载 `/var/run/docker.sock`。沙箱为宿主机的兄弟容器。

---

## 六、已验证清单

- [x] MongoDB healthy，`ping` → `{ok:1}`
- [x] MCP Server 加载 **23 个工具**（supplier 5 / part 5 / order 7 / inventory 6）
- [x] Backend `/health` → 200，`/` → 200
- [x] Frontend 渲染正常，中文无乱码，浏览器控制台无错误
- [x] 浏览器 → `localhost:8000/api/history` → MongoDB 全链路 200
- [x] Agent 初始化：沙箱连接、78 个项目文件上传、14 个技能同步、
      32 工具（23 MCP + 9 自定义）、2 子 Agent、11 中间件
- [x] 沙箱内中文图表渲染（WenQuanYi Micro Hei，0 missing-glyph）
- [x] 远端 ERP `47.92.108.163:8081` 可达
- [x] **LLM 对话**（qwen-plus / DashScope）— 端到端 SSE 流式对话成功：
      `thinking → token → tool_start(supplier_page) → tool_result(真实 ERP 供应商数据)
      → RubricMiddleware 自评 satisfied → done`

---

## 七、已知环境问题（本机）

- 宿主机的 `git` / `curl.exe` 存在 Windows 线程化 DNS 解析缺陷
  （`getaddrinfo() thread failed to start`）。下载文件请改用 PowerShell
  `Invoke-WebRequest`。Docker 容器内网络正常。
- 清华 PyPI 镜像在本机不可用（返回空版本列表），已改用阿里云镜像。
