# AGENTS.md（中文）

## 1. 项目目标

本项目是一个投资决策助手（基金 + 股票），核心目标是：

1. 先建立稳定的数据能力（可持续抓取、失败可补抓、可评估质量）。
2. 在数据能力稳定后，持续迭代筛选与打分逻辑。
3. 全流程支持无人值守（定时运行、日志可追踪、结果可复现）。

当前数据源固定为 `AKShare`。

---

## 2. 目录说明

- `apps/data-pipeline`：数据采集与质量治理
  - `tasks/fund_tasks.py`：基金采集
  - `tasks/stock_tasks.py`：股票采集
  - `flows/daily_flow.py`：采集主流程
  - `flows/retry_flow.py`：失败补抓流程
  - `flows/quality_flow.py`：质量检查流程
  - `flows/prefect_flow.py`：Prefect 编排入口
  - `storage/warehouse.py`：DuckDB 读写与失败队列
- `apps/analysis-engine`：评分、筛选、日报输出
- `shared/schemas`：数据契约
- `conf/pipeline.yaml`：默认配置（推荐主入口）
- `scripts/schedule_daily.ps1`：Windows 定时任务脚本
- `reports/daily/<date>`：每日产物
- `logs/<date>/run.jsonl`：运行日志

---

## 3. 运行方式（推荐）

优先使用配置文件：

```bash
python main.py fetch --config conf/pipeline.yaml --date 2026-02-11
python main.py retry --config conf/pipeline.yaml --date 2026-02-11
python main.py quality --config conf/pipeline.yaml --date 2026-02-11
python main.py analyze --date 2026-02-11 --top 20
```

一键全流程：

```bash
python main.py run-daily --config conf/pipeline.yaml --date 2026-02-11 --top 20
```

说明：

- `run-daily` 顺序是：`fetch -> retry -> quality -> analyze`
- CLI 参数优先级高于配置文件参数

---

## 4. 抓取策略约定

默认策略遵循“先全量覆盖，再逐步补细节”：

1. 默认 `min_scale = 0`，不先过滤规模。
2. 默认 `enrich_details = false`，先抓快照核心字段保证覆盖率。
3. 通过 `request_interval` + `request_jitter` 限速，降低封禁风险。
4. 需要细节字段（回撤/夏普/同类排名）时，再开启 `enrich_details`。

---

## 5. 质量门禁约定

质量状态分为：

1. `ok`
2. `degraded`
3. `failed`

判断维度：

1. 覆盖率（coverage）
2. 缺失率（missing_rate）
3. 异常率（anomaly_rate）

产物文件：

- `reports/daily/<date>/quality_report.json`

---

## 6. 开发与改动规则

1. 采集模块与分析模块必须解耦，分析模块不得直接请求外部接口。
2. 新增字段必须同步更新：
   - `shared/schemas/data_contract.md`
   - 对应表结构与导出逻辑
3. 失败处理逻辑必须可观测（可查询、可重试、可统计）。
4. 优先做“稳定性改进”而非“复杂功能堆叠”。

---

## 7. 测试规则

每次改动后至少执行：

```bash
python -m unittest discover -s tests -p "test_*.py"
python -m compileall main.py apps/data-pipeline/src apps/analysis-engine/src
```

若改动涉及流程编排，额外验证：

1. `fetch/retry/quality/analyze` 单独可运行
2. `run-daily` 串联可运行
3. 输出文件路径完整

---

## 8. 常见问题

1. `fund_picker.duckdb` 被占用
   - 关闭 VSCode/DBeaver 中的数据库连接后重试。
2. 抓取非常慢
   - 属于限速与接口波动共同影响，可先降低细节抓取强度。
3. 当日记录看起来被覆盖
   - 当前写入为同日按主键去重后增量写入；请确认查询条件和主键字段。

---

## 9. 建议迭代顺序

1. 稳定抓取覆盖率（基金优先）
2. 完善失败补抓与质量门禁
3. 再优化打分模型与可解释输出
4. 最后再接更复杂的策略与前端展示
