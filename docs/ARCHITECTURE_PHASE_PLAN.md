# Fund AI Picker 功能划分与分步实施文档

## 1. 目标

基于 AKShare 构建一个可无人值守的投资助手底座，覆盖：

1. 数据采集（基金 + 股票）
2. 数据治理（重试、补抓、质量门禁）
3. 分析输出（评分、筛选、日报）
4. 调度运维（定时、日志、状态追踪）

本文件用于统一团队执行标准，后续开发按阶段推进。

---

## 2. 参考项目能力拆解

### 2.1 `akfamily/akshare`

可借鉴能力：

1. 广覆盖金融数据接口（基金/股票多接口）
2. 快速获取原始数据能力

需要我们补齐：

1. 统一字段规范
2. 重试/补抓/质量门禁
3. 调度和可观测性

### 2.2 `akfamily/aktools`

可借鉴能力：

1. 将 AKShare 服务化，隔离数据实现细节
2. 对外暴露标准 API

需要我们补齐：

1. 当前阶段先在 monorepo 内做模块解耦
2. 后续再决定是否单独服务化

### 2.3 `microsoft/qlib`

可借鉴能力：

1. 全量 + 增量更新策略
2. 数据健康检查
3. 研究与分析流程分层

需要我们补齐：

1. 增量更新任务
2. 健康检查规则（缺失率/覆盖率/异常值）

### 2.4 `zsrl/qka`

可借鉴能力：

1. 数据缓存
2. 并发采集
3. 统一数据结构

需要我们补齐：

1. 并发控制和限速参数化
2. 缓存命中策略

---

## 3. 我们的目标架构（统一划分）

### 3.1 项目分层

1. `apps/data-pipeline`
   1. `tasks/fund_tasks.py`: 基金采集
   2. `tasks/stock_tasks.py`: 股票采集
   3. `flows/daily_flow.py`: 日跑主流程
   4. `flows/retry_flow.py`: 失败补抓流程
   5. `storage/parquet_store.py`: Parquet 写入
   6. `storage/warehouse.py`: DuckDB 与失败队列管理
2. `apps/analysis-engine`
   1. 数据读取
   2. 基金评分
   3. 股票评分
   4. 候选输出与日报
3. `shared/schemas`
   1. 数据契约
   2. 统一字段定义

### 3.2 核心流程

1. `fetch`：抓基金 + 股票，落 raw/curated + warehouse
2. `retry`：读取未解决失败项并补抓
3. `analyze`：读取 warehouse 生成候选与日报
4. `run-daily`：串行执行 fetch -> analyze（后续升级为 fetch -> retry -> quality -> analyze）

---

## 4. 分步实施计划（必须按顺序）

## Phase A：基础闭环（已完成）

目标：

1. monorepo 骨架建立
2. fetch/analyze/run-daily 命令可运行
3. 失败记录落库

验收：

1. 能生成 `data/raw`、`data/curated`、`data/warehouse`
2. 能生成 `reports/daily/<date>/summary.md`

## Phase B：失败治理（进行中）

目标：

1. 失败队列表结构完善（`failure_id/resolved/retry_count/last_retry_at`）
2. `retry` 命令闭环执行
3. 重试结果可追踪

验收：

1. `retry` 执行后，失败项 `retry_count` 增长
2. 成功补抓项可标记 `resolved=true`

## Phase C：质量门禁（下一步）

目标：

1. 增加 `check_data_health` 模块
2. 质量报告包含：
   1. 覆盖率
   2. 核心字段缺失率
   3. 异常值统计
3. 质量状态分级：`ok/degraded/failed`

验收：

1. 输出结构化质量报告 JSON
2. 报告可用于自动报警和重跑策略

## Phase D：调度与无人值守

目标：

1. 引入 Prefect Flow（状态、重试、任务编排）
2. 增加 Windows 定时脚本
3. 每日自动执行 `fetch -> retry -> quality -> analyze`

验收：

1. 无人工干预连续运行
2. 失败能自动补抓，结果持续产出

## Phase E：分析增强

目标：

1. 基金/股票评分模型可配置（多 profile）
2. 增加稳定性测试（同输入同输出）
3. 增加可解释输出（指标贡献）

验收：

1. 候选结果可复现
2. 日报包含可解释原因

---

## 5. 当前待办清单（执行优先级）

1. `quality/check_data_health.py`
2. Prefect 编排接入（替换手动串行）
3. Windows 计划任务脚本
4. schema 校验 + score 稳定性测试

---

## 6. 开发约束

1. 数据源当前固定 AKShare，不引入新源
2. 采集与分析必须解耦，不允许分析模块直接访问外部接口
3. 任何新增字段必须同步更新 `shared/schemas`
4. 任何失败处理逻辑必须可观测（可查询、可追踪、可重试）

---

## 7. 执行命令（当前版本）

```bash
python main.py fetch --date 2026-02-11 --limit 100
python main.py retry --date 2026-02-11 --max-items 200
python main.py analyze --date 2026-02-11 --top 20
python main.py run-daily --date 2026-02-11 --limit 100 --top 20
```

