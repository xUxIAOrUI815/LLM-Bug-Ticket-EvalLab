# LLM Bug-Ticket EvalLab

<p align="center">
  <strong>多模态大模型 Bug 工单评估平台</strong>
</p>

<p align="center">
  <a href="./README.md">English</a> | <a href="./README.zh-CN.md">简体中文</a>
</p>

---

## 项目简介

**LLM Bug-Ticket EvalLab** 是一个用于评估大语言模型在「根据 UI 录屏视频生成 Bug 工单」任务上的评估平台。

该平台支持短时 UI 操作录屏视频（包含崩溃场景）作为输入，通过大模型生成结构化的 Bug 工单 JSON，并进行多维度质量评估。

---

## 核心功能

### 1. 多模态 Bug 工单生成

- **输入支持**：
  - 文本描述（bug 描述）
  - 视频文件（UI 操作录屏）
- **输出格式**：结构化 JSON 工单，包含以下字段：
  - `title`：Bug 标题
  - `steps`：复现步骤（数组）
  - `expected`：预期行为
  - `actual`：实际行为
  - `environment`：环境信息（OS、浏览器、应用版本）
  - `severity`：严重程度（low/medium/high/critical）
  - `tags`：标签数组
  - `confidence`：置信度（0-1）

### 2. 支持多种大模型

- **当前支持**：Google Gemini 系列（gemini-3-flash-preview）
- **模型配置**：通过环境变量 `GEMINI_MODEL` 配置

### 3. Schema 校验

所有模型输出都会经过 Schema 校验：

- 必填字段检查
- 类型校验（steps 必须是数组、confidence 必须是数字等）
- 环境信息子结构校验
- 严重级别取值约束

不符合规范的输出会被明确记录，并从质量指标中剔除。

### 4. 评估指标

#### Overall（整体指标）

| 指标 | 描述 |
|------|------|
| `json_parse_rate` | JSON 解析成功率 |
| `schema_complete_rate` | Schema 完整率 |
| `steps_compliance_rate` | 步骤合规率 |
| `avg_severity_rule_score` | 严重程度评分 |
| `avg_latency_ms` | 平均响应延迟（毫秒） |

#### Quality-only（质量指标）

剔除推理失败样本后的质量评估，与 Overall 指标结构相同。

### 5. 批量评估

- 支持批量处理多个样本
- 可配置最大样本数（`max_samples`，1-500）
- 可按输入类型筛选（文本/视频）

### 6. 断点续跑

- 基于文件级 checkpoint 的断点续跑
- 已完成的样本会自动跳过
- 支持增量评估

### 7. 配额感知能力

- 错误分类：区分配额错误、权限错误、超时错误等
- 可重试错误识别：配额耗尽、超时、网络错误等会自动重试
- 可配置重试次数和延迟

### 8. 异步处理（实验性）

- 支持异步批量评估
- 可配置并发数（`max_concurrent`，1-20）
- 异步文件操作和 API 调用

---

## 技术架构

### 后端

- **语言**：Python 3.10+
- **框架**：FastAPI
- **ORM**：SQLAlchemy 2.0+
- **数据库**：PostgreSQL（可选，当前使用文件存储）
- **模型接口**：Google Gemini API

### 前端

- **语言**：TypeScript
- **框架**：React 19
- **构建工具**：Vite

### 数据存储

- **评估结果**：JSON/JSONL 文件存储
- **配置**：环境变量（.env 文件）

---

## API 端点

### Registry 端点

| 方法 | 路径 | 描述 |
|------|------|------|
| GET | `/v1/registry/datasets` | 列出可用数据集 |
| GET | `/v1/registry/prompts` | 列出可用提示词 |
| GET | `/v1/registry/models` | 列出可用模型 |

### Runs 端点

| 方法 | 路径 | 描述 |
|------|------|------|
| POST | `/v1/runs` | 创建异步批量评估（实验性） |
| POST | `/v1/runs/sync` | 创建同步批量评估 |
| GET | `/v1/runs/{run_id}` | 获取评估结果 |
| GET | `/v1/runs/{run_id}/failures` | 获取失败样本 |

### 分析端点

| 方法 | 路径 | 描述 |
|------|------|------|
| POST | `/api/analyze` | 单个视频分析（保留接口） |

### 健康检查

| 方法 | 路径 | 描述 |
|------|------|------|
| GET | `/v1/health/db` | 数据库健康检查 |

---

## 目录结构

```
LLM-Bug-Ticket-EvalLab/
├── backend/
│   ├── app/
│   │   ├── app.py              # FastAPI 主应用
│   │   ├── db/
│   │   │   ├── session.py      # 数据库会话
│   │   │   └── models.py       # 数据库模型
│   │   ├── datasets/           # 评估数据集
│   │   ├── prompts/            # Prompt 版本
│   │   ├── rules/              # 评估规则
│   │   └── storage/
│   │       └── runs/           # 评估运行结果
│   │           └── <run_id>/
│   │               ├── config.json
│   │               ├── raw_outputs.jsonl
│   │               ├── parsed_outputs.jsonl
│   │               ├── failures.json
│   │               ├── eval.json
│   │               └── eval_summary.json
│   ├── .env                    # 环境配置
│   ├── requirements.txt        # Python 依赖
│   └── docker-compose.yml      # Docker 配置
│
├── bug-farm/                   # 前端 Bug 复现环境
│   ├── src/
│   │   ├── bugfarm/
│   │   │   ├── BugFarmPage.tsx
│   │   │   ├── scenarios.ts
│   │   │   └── scenarioRunner.ts
│   │   └── App.tsx
│   └── package.json
│
└── README.md
```

---

## 快速开始

### 1. 环境配置

```bash
# 复制环境配置文件
cp backend/.env.example backend/.env

# 编辑 .env 文件，配置以下内容：
# - GEMINI_API_KEY: Gemini API 密钥
# - GEMINI_MODEL: 模型名称（默认 gemini-3-flash-preview）
# - DATABASE_URL: PostgreSQL 连接字符串（可选）
```

### 2. 安装依赖

```bash
# 后端
cd backend
python -m venv .venv
# Windows
.\.venv\Scripts\Activate.ps1
# Linux/Mac
source .venv/bin/activate

pip install -r requirements.txt

# 前端
cd ../bug-farm
npm install
```

### 3. 启动服务

```bash
# 后端
cd backend
uvicorn app.app:app --reload --host 127.0.0.1 --port 8000

# 前端
cd bug-farm
npm run dev
```

### 4. 使用 API

```bash
# 列出可用数据集
curl http://localhost:8000/v1/registry/datasets

# 创建批量评估
curl -X POST http://localhost:8000/v1/runs \
  -H "Content-Type: application/json" \
  -d '{
    "dataset_version": "v1",
    "prompt_name": "ticket_v1_schema",
    "model": "gemini-3-flash-preview",
    "max_samples": 10
  }'
```

---

## 数据集格式

评估数据集存储在 `backend/app/datasets/<version>/bugs.jsonl`，每行一个 JSON 对象：

```json
{
  "id": "bug_001",
  "input_type": "video",
  "input": "描述文本（可选）",
  "video_path": "相对路径或绝对路径",
  "gold": {
    "severity": "high"
  }
}
```

## 评估规则

评估规则定义在 `backend/app/rules/default_rules.json`：

```json
{
  "schema": {
    "required": ["title", "steps", "expected", "actual", "environment", "severity", "tags", "confidence"],
    "environment_required_keys": ["os", "browser", "app_version"],
    "severity_allowed": ["low", "medium", "high", "critical"]
  },
  "steps": {
    "min_steps": 3,
    "require_non_empty": true
  },
  "severity": {
    "mode": "exact",
    "order": ["low", "medium", "high", "critical"]
  }
}
```

---

## 当前局限性

1. **仅支持 Gemini 模型**：尚未支持 OpenAI、Claude 等其他模型
2. **文件存储为主**：虽然有数据库模型，但实际使用文件存储
3. **批量评估为同步**：异步版本为实验性功能
4. **缺乏前端界面**：没有专门的结果展示和可视化界面
5. **缺少测试**：项目缺少自动化测试
6. **重试机制不完善**：仅对 RuntimeError 和 TimeoutError 重试
7. **错误处理不够细致**：部分错误场景未覆盖

---

## 后续规划

- [ ] 支持更多大模型（OpenAI、Claude 等）
- [ ] 实现数据库存储
- [ ] 添加评估结果可视化界面
- [ ] 完善错误处理和重试机制
- [ ] 添加自动化测试
- [ ] 支持日志级别配置
- [ ] 添加性能监控

---

## 许可证

MIT License
