# Community Health Analysis Reporter

社区健康分析报告器是一个前后端分离的分析系统，用于对社区帖子数据进行清洗、聚合、情感分析汇总，并生成结构化的可视化报告。

后端基于 FastAPI + Pandas，负责文件上传、数据库查询、特征工程、报告生成与结果存储；前端基于 React + Vite，负责展示最终报告内容、历史版本以及生成进度。

## 主要功能

- 支持上传 CSV 或 Excel 文件生成报告。
- 支持按时间范围从 MySQL 读取帖子数据并生成报告。
- 自动执行数据清洗、浏览量归一化、情感映射、主题分类和统计聚合。
- 调用兼容 OpenAI 协议的大模型接口生成分析结论。
- 将原始数据和分析报告按版本保存，便于历史回溯。
- 前端通过 WebSocket 接收报告生成进度与失败状态。

## 项目结构

- `backend/app/main.py`：FastAPI 应用入口。
- `backend/app/api/routes.py`：上传、查询、历史报告和 WebSocket 接口。
- `backend/app/core/config.py`：项目配置加载，读取 `backend/.env`。
- `backend/app/services/database.py`：MySQL 查询逻辑。
- `backend/app/services/processor.py`：数据解析、清洗、特征工程与聚合。
- `backend/app/services/insights.py`：LLM 分析与报告文案生成。
- `backend/app/services/storage.py`：原始文件与报告 JSON 的持久化。
- `frontend/src/App.tsx`：前端主页面。
- `frontend/src/api.ts`：前端 API 与 WebSocket 调用封装。

## 环境要求

- Python 3.10 及以上
- Node.js 18 及以上
- MySQL 8.0 或兼容版本
- 可访问的兼容 OpenAI 协议的大模型服务

## 项目配置说明

### 后端配置文件

后端通过 `backend/.env` 读取配置。仓库中提供了模板文件 `backend/.env.example`，请复制后填写真实配置。

Windows PowerShell：

```powershell
Copy-Item backend/.env.example backend/.env
```

macOS / Linux：

```bash
cp backend/.env.example backend/.env
```

`backend/.env` 已加入 Git 忽略，不应提交到仓库。

建议配置如下：

| 配置项 | 是否必填 | 说明 |
| --- | --- | --- |
| `OPENAI_API_KEY` | 是 | 大模型服务的 API Key。 |
| `OPENAI_BASE_URL` | 否 | 兼容 OpenAI 协议的接口地址，默认可使用 `https://api.deepseek.com`。 |
| `OPENAI_MODEL` | 否 | 模型名称，默认 `deepseek-v4-pro`。 |
| `DEEPSEEK_API_KEY` | 否 | `OPENAI_API_KEY` 的兼容别名，二选一即可。 |
| `MYSQL_HOST` | 是 | MySQL 主机地址。 |
| `MYSQL_PORT` | 否 | MySQL 端口，默认 `3306`。 |
| `MYSQL_DATABASE` | 是 | 数据库名称。 |
| `MYSQL_USER` | 是 | 数据库用户名。 |
| `MYSQL_PASSWORD` | 是 | 数据库密码。 |
| `MYSQL_TABLE_ANALYSIS_POST_DATA` | 是 | 帖子数据表名 |

### 前端配置

前端默认请求 `http://localhost:8000/api`。如果后端地址不同，可以在前端运行环境中设置：

```env
VITE_API_BASE=http://your-host:8000/api
```

## 数据库建表说明

如果你准备使用“按时间范围查询数据库生成报告”功能，需要先创建帖子数据表。推荐表名与配置项 `MYSQL_TABLE_ANALYSIS_POST_DATA` 保持一致。

建表 SQL 如下：

```sql
CREATE TABLE IF NOT EXISTS analysis_post_data (
		id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '系统自增主键',
		post_id VARCHAR(100) NOT NULL COMMENT '帖子ID',
		post_title VARCHAR(255) COMMENT '帖子标题',
		post_url VARCHAR(1000) COMMENT '帖子链接',
		author_name VARCHAR(100) COMMENT '作者',
		author_url VARCHAR(1000) COMMENT '作者个人页链接',
		post_content TEXT COMMENT '帖子内容（文本）',
		publish_time DATETIME COMMENT '发布时间',
		view_count INT DEFAULT 0 COMMENT '浏览量',
		sentiment VARCHAR(50) COMMENT '情感（如：积极/消极/中性）',
		created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '数据入库时间'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='帖子数据抓取与情感分析表';
```

如果你在 `.env` 中配置了其他表名，请同步修改 SQL 中的表名，或将 `MYSQL_TABLE_ANALYSIS_POST_DATA` 设置为 `analysis_post_data`。

## 快速启动

### 启动后端

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

后端默认地址：`http://localhost:8000`

健康检查接口：`GET /health`

### 启动前端

```powershell
Set-Location frontend
npm install
npm run dev
```

前端开发地址通常为：`http://localhost:5173`

## 使用方式

### 方式一：上传文件生成报告

后端接口：`POST /api/reports/upload`

支持格式：

- `.csv`
- `.xlsx`
- `.xls`

上传文件时，系统按列位置解析前 9 列数据，顺序应为：

1. 帖子标题
2. 帖子链接
3. 帖子 ID
4. 作者
5. 作者个人页链接
6. 帖子内容
7. 发布时间
8. 浏览量
9. 情感

文件首行应为表头，系统会自动跳过表头行。

### 方式二：按时间范围从数据库生成报告

后端接口：`POST /api/reports/query`

请求体示例：

```json
{
	"start_time": "2026-05-01T00:00:00",
	"end_time": "2026-05-22T23:59:59",
	"request_id": "manual-query-001"
}
```

系统会从 MySQL 表中读取指定时间范围内的数据，并生成新的报告版本。

## 主要接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/health` | 服务健康检查。 |
| `POST` | `/api/reports/upload` | 上传文件并生成报告。 |
| `POST` | `/api/reports/query` | 按时间范围查询数据库并生成报告。 |
| `GET` | `/api/reports/latest` | 获取最新报告。 |
| `GET` | `/api/reports` | 获取历史报告列表。 |
| `GET` | `/api/reports/{version}` | 获取指定版本报告。 |
| `WS` | `/api/ws/reports` | 接收报告生成进度与失败事件。 |

## 输出说明

- 原始上传文件保存到 `backend/data/raw/`
- 报告 JSON 保存到 `backend/data/reports/`
- 前端只消费最终报告 JSON，不直接参与数据分析计算

## 部署提示

- 不要将 `backend/.env`、数据库密码或 API Key 提交到 GitHub。
- 首次部署时，优先确认 MySQL 连通性和大模型接口可用性。
- 若前后端不在同一域名下部署，请同步检查前端 `VITE_API_BASE` 配置。
