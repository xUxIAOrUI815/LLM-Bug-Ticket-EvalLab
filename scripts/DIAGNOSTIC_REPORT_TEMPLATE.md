# LLM Bug-Ticket EvalLab - 运行诊断报告

## 报告生成时间
- 日期: {自动填充}
- 操作系统: Windows 11
- Python 版本: {自动填充}

---

## 第一阶段：基础设施检查

### 1.1 环境变量配置

| 变量名 | 状态 | 说明 |
|--------|------|------|
| DATABASE_URL | ⬜/✅ | PostgreSQL 连接字符串 |
| REDIS_HOST | ⬜/✅ | Redis 主机地址 |
| OPENAI_API_KEY | ⬜/✅ | OpenAI API 密钥 |
| GEMINI_API_KEY | ⬜/✅ | Gemini API 密钥 (可选) |
| INTERNAL_JUDGE_API_KEY | ⬜/✅ | 裁判模型 API 密钥 |
| INTERNAL_JUDGE_MODEL | ⬜/✅ | 裁判模型名称 |

### 1.2 服务连接状态

| 服务 | 状态 | 地址 |
|------|------|------|
| PostgreSQL | ⬜/✅ | localhost:5432 |
| Redis | ⬜/✅ | localhost:6379 |

### 1.3 数据库表结构

| 表名 | 状态 | 说明 |
|------|------|------|
| datasets | ⬜/✅ | 数据集表 |
| samples | ⬜/✅ | 样本表 (含多模态字段) |
| prompts | ⬜/✅ | 提示词表 |
| runs | ⬜/✅ | 运行表 (含 system_prompt, user_prompt_template) |
| evaluation_results | ⬜/✅ | 评测结果表 (含 score_breakdown, is_judged) |
| llm_cache | ⬜/✅ | LLM 缓存表 (含 cache_key, expires_at) |

---

## 第二阶段：服务启动状态

### 2.1 后端服务

| 服务 | 端口 | 状态 |
|------|------|------|
| FastAPI | 8000 | ⬜ 运行中 / ⬜ 未启动 |
| Celery Worker | - | ⬜ 运行中 / ⬜ 未启动 |

### 2.2 前端服务

| 服务 | 端口 | 状态 |
|------|------|------|
| Vite Dev Server | 5173 | ⬜ 运行中 / ⬜ 未启动 |

---

## 第三阶段：功能验收测试

### 3.1 多模态验证

- [ ] 纯文本样本处理
- [ ] 纯图片样本处理
- [ ] 视频样本处理 (抽帧/原生)
- [ ] 混合模态样本处理

**测试步骤:**
1. 在前端创建 Run，选择不同模态样本
2. 观察 Worker 日志中的模态处理逻辑
3. 验证 EvaluationResult 中的正确评分

### 3.2 自定义 Prompt 验证

- [ ] System Prompt 生效
- [ ] User Prompt Template 变量替换
- [ ] Prompt 存储到 Run 表

**测试步骤:**
1. 修改 System Prompt 为 "请用法文输出"
2. 验证输出是否为法文
3. 检查数据库 runs 表的 system_prompt 字段

### 3.3 隐藏裁判验证

- [ ] 裁判模型调用
- [ ] subjective_score 有值
- [ ] reasoning 字段有内容

**测试步骤:**
1. 完成 Run 后检查 EvaluationResult 表
2. 验证 is_judged = true
3. 验证 score_breakdown.subjective 存在

### 3.4 缓存验证

- [ ] 首次请求写入缓存
- [ ] 第二次请求命中缓存
- [ ] 缓存命中时 latency 显著降低

**测试步骤:**
1. 提交相同参数的 Run
2. 检查 Worker 日志是否显示 "Cache hit"
3. 验证 llm_cache 表有记录且 hit_count > 0

### 3.5 断点续传验证

- [ ] Worker 中断后恢复
- [ ] 跳过已完成样本
- [ ] 仅处理未完成样本

**测试步骤:**
1. 启动 Run，等待处理到一半
2. 强制停止 Worker (Ctrl+C)
3. 重启 Worker，验证是否跳过已完成样本

---

## 第四阶段：异常处理验证

### 4.1 API 限流处理

- [ ] 429 状态码触发重试
- [ ] tenacity 重试机制生效
- [ ] 最终失败时保留错误信息

### 4.2 裁判失败处理

- [ ] 裁判失败不影响客观分
- [ ] is_judged = false
- [ ] judge_error 记录错误信息

---

## 诊断结果汇总

### 通过的检查项
- {自动填充}

### 需要修复的项
- {自动填充}

### 需要配置的项
- {自动填充}

---

## 下一步行动

1. {根据诊断结果填充}
2. {...}
3. {...}

---

*报告由 LLM Bug-Ticket EvalLab 诊断工具自动生成*
