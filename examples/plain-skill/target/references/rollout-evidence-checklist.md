---
schema: capdist.card/v1
id: rollout-evidence-checklist
type: checklist
title: 配置灰度与回滚证据清单
domain: [reliability, operations]
delivery: [reference]
maturity: L2
evidence_level: E2
scope: [verified-local]
signals:
  - "准备声明灰度安全、可以扩大流量或回滚可用之前"
  - "配置/功能开关变更缺少可观察指标、回滚阈值或基线对比"
anti_signals:
  - "没有任何可观测指标、也无法灰度的小型离线变更"
aliases:
  - "canary rollout rollback evidence checklist metrics baseline"
  - "灰度 回滚 证据 清单 指标 基线 开关"
preconditions:
  - "已明确变更对象、影响面和持有者"
  - "至少有可观察的成功率、错误率或业务指标"
verification:
  - "用同一份清单逐项给出证据路径与观测窗口，而不是口头结论"
failure_boundaries:
  - "清单只能证明证据是否齐备，不能证明指标阈值本身合理"
  - "没有独立回滚开关时，回滚时间可能超出承诺，应在清单中标记缺口"
counterexamples:
  - "离线批处理或不可回滚的数据迁移，应使用不同的迁移预案，而不是灰度清单"
related:
  - idempotent-retry-boundary
source_refs:
  - src-example-rollout
status: active
last_reviewed: 2026-12-22
recheck_when:
  - "发布系统、指标平台或回滚机制变更时"
---
# 配置灰度与回滚证据清单

## Items

- [ ] 变更对象、默认值、影响面和负责人明确。
- [ ] 有灰度批次与观测窗口；样本量足以覆盖关键路径。
- [ ] 成功/错误/延迟或业务指标有基线与阈值，且不是仅看总请求量。
- [ ] 回滚开关可在独立于新代码/配置路径下生效；记录预计回滚时间。
- [ ] 回滚后验证步骤与数据修复/补偿责任明确。
- [ ] 日志/审计能区分新旧配置版本，便于定位。

## Limits

清单齐备只是必要条件，不证明阈值和回滚时间在真实流量下成立；需结合演练或历史事故证据。
