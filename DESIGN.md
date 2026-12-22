# capability-distillation — 能力沉淀 skill 与规范（设计草案 v0.1）

- 日期：2026-12-22
- 状态：MVP 已实现（v0.1.0）；设计决策保留，实现差异见 §13
- 目标：把 P002–P005 逐步形成的“来源 → 证据 → 能力 → 卡片 → 检索 → 复核 → 生命周期”流程，做成一个**独立仓库、独立 skill、可适配 exp 方法库与普通 skill** 的规范与工具。
- 非目标：不集中存放所有方法卡；不绑定 DSH、CTF 或某个检索器；不把一次案例/WP 叙事包装成通用方法；不要求普通 skill 仓库引入 CTF 插件。

## 1. 结论与架构选择

**推荐架构**：一个独立仓库 `capability-distillation`，包含：

1. 一个 DSH/通用 agent 可加载的入口 **`SKILL.md`**（流程、门禁、何时加载哪些 reference）；
2. **规范与模板**（卡片合同、证据、泛化测试、隐私、复核、生命周期）；
3. 一个 **无第三方依赖的轻量 CLI**（`cdistill`，Python stdlib 优先）做 schema/lint/link/privacy/dedupe/eval/build/apply；
4. **adapter 机制**：`plain-skill`、`ctf-exp`，以后可扩 `incident`、`runbook`、`rag/wiki`；
5. **examples/fixtures**（至少一个非 CTF 示例 + 一个最小脱敏示例）与 CI 测试。

被维护的对象（exp 的 CTF 方法库、普通 skill 仓库）仍是各自 **system of record**；本仓库只定义流程/格式/工具/适配器，必要时保存脱敏示例与规范，不复制业务卡片。

**为什么不是“把所有卡收进新仓库”**：会与 exp 的 `skills/`、method-index、普通 skill 的 `SKILL.md`/references 形成双源；也不利于不同领域/团队各自维护。adapter 可以导出聚合视图，但唯一源保持在目标仓库。

## 2. 核心原则

1. **案例 ≠ 能力**：一次题解/事故先记为 case；只有能说明“在什么可观察信号下、为什么、怎么做、如何验证、何时失败”的内容才晋升为 method/capability 卡。
2. **机制优先，实例隔离**：公开卡写机制、信号、前置、验证、失败边界、反例；题目名、WP/URL、flag、凭据、目标地址/token、实例具体偏移地址进入私有 source ledger/case，不进入可注入内容。
3. **证据与范围显式化**：区分 observed / inferred / verified；记录 `host-only`、`target-verified`、`version-bound`、`build-bound`、`unsupported` 等范围；本地成功不写成远端接受。
4. **检索是一等公民**：每张可注入卡有可观察 `signals`、`anti_signals`、`aliases`、正向/负向查询；卡片的“可被发现”与“内容正确”同等重要。
5. **类型分层，避免官样文章**：method 严格；reference/checklist 轻量；case 不注入；不要求所有内容套同一组字段。
6. **核心可移植**：核心不调用 DSH/CTF API；普通环境可用 Markdown+YAML + CLI；exp 特有能力全部放到 adapter/可选插件。
7. **发布前双复核**：作者自检 + 独立 reviewer（技术/证据 + 泄漏/过拟合）；自动化只做机械门禁，不替代复核。
8. **生命周期优于一次性发布**：`active / needs_recheck / superseded / retired`，记录 `last_reviewed`、`recheck_when` 和反馈；过期卡先降级，不装作永久通用。

## 3. 领域模型

| 对象 | 说明 | 存放 |
|---|---|---|
| Source | 会话/WP/实验/文档/issue/PR/事故；路径、hash、日期、可见性、许可 | 私有 ledger 或外部引用 |
| Evidence | 输入、命令、输出、产物、GDB/日志；区分 observed/inferred/verified | 私有证据或目标仓测试 |
| Claim | 事实/假设/边界；不直接等于卡片 | case/source record |
| Case | 一次具体事件/题目的案例，含实例细节 | 私有 case 或 `case-libraries/`（不注入） |
| Capability / Card | 可迁移能力单元：信号、反信号、前置、步骤、验证、边界、反例 | 目标仓库卡片文件 |
| Skill | 普通 skill 入口（SKILL.md+references）或 exp 的一个方法域 | 目标仓库 |
| Adapter | 把 canonical card 映射到目标仓库的存储/索引/测试/注入 | 本仓库 `scripts/adapters/` + 目标仓 `.capdist/adapter.yaml` |
| Source Ledger | `src-*` 记录与卡片 `source_refs` 的映射；含私密来源 | 目标仓外私有目录（推荐）或忽略目录 |
| Eval | 正向/负向/留出查询、期望 top-k、上下文预算 | 目标仓 `.capdist/eval.*` 或 adapter 配置 |
| Registry | 派生索引（JSON），不作为唯一源 | 由 adapter 生成 |

**能力阶梯**：

- **L0 会话事实**：原始事件/输出；不发布为卡。
- **L1 案例**：具体题/事故的复盘；放 case，私有；可链接 L2 方法。
- **L2 方法/技术**：明确触发信号、前置条件、步骤、验证、失败边界；可发布为 method/reference。
- **L3 能力/模式**：可组合、跨工具/跨题迁移，有清晰适用范围/反例；优先发布、优先被检索。
- **L4 通用原则**：少量、抽象、跨领域；放 principle/reference，不强行写成操作步骤。

晋升：**L2/L3 原则上至少两个独立场景**（或一个已验证场景 + 明确的迁移假设与反例）；只有一个实例的只能先记为 L1 case。普通 skill 可放宽为“有可迁移步骤”，但仍须经过泛化 rubric。

## 4. 卡片合同（草案）

源格式：**Markdown + YAML 元数据**。元数据可放 Markdown front matter，也可放 adapter 的 sidecar YAML/JSON（`file:` 指向目标仓内的 Markdown 正文）。普通 skill/独立新卡用 front matter；`ctf-exp` 推荐 sidecar，因为现有方法库构建器从 Markdown 的 `# ` 标题/首段取标题与摘要，front matter 会污染其提取，sidecar 也能给 legacy 卡补充元数据而不改正文。`cdistill` 合并两者并校验；`SKILL.md` 的 frontmatter 保持 DSH 兼容：`name`（kebab-case）、`description`（目录可见，建议 ≤500 字符）；扩展卡元数据不塞进 SKILL.md。

```yaml
---
schema: capdist.card/v1
id: object-array-negative-index
type: method                 # method | reference | checklist | anti-pattern | case
title: 对象数组越界、有符号计数与负索引栈写
domain: [pwn, parser]
delivery: [injectable]       # injectable | reference | skill-entry；由 adapter 映射
maturity: L3                 # L2 | L3 | L4（case 用 L1）
evidence_level: E2           # E0 未验证 | E1 观察到 | E2 原件复现 | E3 跨环境/目标验证
scope: [verified-local, host-only]  # target-verified/version-bound/build-bound...
signals: [...]               # 可观察症状
anti_signals: [...]          # 看到这些就不该用；抑制误配
aliases: [...]               # 中英/同义词；检索用
preconditions: [...]
verification: [...]          # 如何在当前环境证明；不是完整流水
failure_boundaries: [...]
counterexamples: [...]
related: [...]               # 稳定 card id
source_refs: [src-xxxx]      # 私有 ledger 引用；可带 hash
status: active               # draft | active | needs_recheck | superseded | retired
last_reviewed: 2026-12-22
recheck_when: [...]
---
## When to use
## Model & preconditions
## Procedure
## Verification
## Failure boundaries & counterexamples
## Related capabilities
```

分层要求：

- **method**：必填 signals/anti_signals、preconditions、verification、failure_boundaries、counterexamples；正文按机制组织，步骤可执行。
- **reference**：必填适用/不适用、关键概念/边界；不强制完整步骤。
- **checklist/anti-pattern**：可短；但要有触发场景和误用边界。
- **case**：保留实例细节/私密信息；不注入；仅作溯源/案例，默认私有。
- **通用硬规则**：公开卡不得含 flag、WP 链接/题名、凭据、目标 token/地址、实例绝对偏移/地址；不得把 WP 原文改写成卡片；具体验证命令可保留通用形式/占位符。

## 5. 流程与门禁

| Phase | 输入 | 产物 | 通过条件/门禁 |
|---|---|---|---|
| G0 Intake | 用户请求、session/WP/issue/文档 | source record、范围、可见性、目标 adapter | 明确来源/私密边界/目标仓；判断 new/merge/update/retire/no-go |
| G1 Evidence | source 原件/会话/实验 | evidence 清单、hash、环境、observed/inferred | 关键 claim 可追溯；区分本地/远端/未验证；不复制 WP 叙事 |
| G2 Extract | evidence + 现有卡库 | 原子能力清单、case/method 划分、去重/合并建议 | 每条能力有信号/前置/步骤/验证/边界；遵循能力阶梯与泛化测试 |
| G3 Author | 能力清单 + 模板 | 卡片/更新草稿、cross-links | schema/link/policy 通过；无实例/私密泄漏；经济可读 |
| G4 Retrieval | 卡片 + 目标 adapter | 正向/负向/留出查询与结果、上下文预算 | 目标卡能 top-k 命中；负查询误配可接受；体积可注入 |
| G5 Review & Release | 草稿、测试、复核记录 | review report、patch/commit、changelog | 独立复核通过；lint/build/eval/CI 通过；范围/未决问题写清 |
| G6 Sustain | 使用反馈、环境变化 | recheck/merge/supersede/retire 记录 | 过期卡有状态；合并避免重复；反馈回写 |

角色：Distiller（作者）、Reviewer/Critic（独立证据/泛化/泄漏复核）、Integrator（adapter/CI/发布）、Steward（生命周期/去重/索引）。同一 agent 可以扮演多角色，但**新卡发布至少有一次独立复核**；exp 可沿用 lead review + supervisor audit，普通 skill 可用 reviewer/human。

## 6. 两种适配模式

### 6.1 plain-skill 模式

- 目标：普通 DSH/通用 skill 仓库（`<skill>/SKILL.md` + `references/`，或其他 agent 的兼容布局）。
- 映射：卡片 → `references/*.md`（或 SKILL.md 的简洁 sections；长内容放 references）；SKILL.md 保持入口/路由/渐进披露。
- 附加检查：SKILL.md frontmatter `name`/`description`（目录可见、≤500 字符）、user/model invocation、触发描述与 anti-trigger、链接、目录大小、安装位置（DSH 本地发现只接受 `<name>/SKILL.md` 或 `<name>.md`，不递归 `**/SKILL.md`）。
- 无 CTF 依赖；不要求 method-index/catalog；可选生成小型 registry/eval。

### 6.2 ctf-exp 模式

- 目标：`DSH-CTF-Mode-Exp` 及同类实验方法库。
- 映射：
  - 卡片 → `skills/<skill>/references/*.md`；
  - adapter 生成/更新：dry-run 生成 `plugins/analysis-memory/knowledge-catalog.json`（按 target id、skill+reference 或短 id 匹配，兼容现有短 id 目录）与 `tools/install-manifest.json` 的增量；`--apply` 才写回。`method-index.json`、Python alias 表、计数/检索测试和 host 刷新作为 `post_apply_actions` 交给目标仓自身构建/测试流程（不硬编码修改目标 Python/JS 测试）；
  - 监督流程：`skills/ctf-supervisor/SKILL.md` 的流程规则、private `WP_COMPARISON.md`/`SUPERVISION_AUDIT.md` 放仓库外 ledger，不复制进公开卡；
  - 发布前跑 `method_library` build + 检索/负向测试；如需 live `method_lookup`/`skill_delivery`，在重启/新实例后验证；检查 `catalog_hash`。
- 私密边界：session ID、WP、flag、具体偏移/地址、远端 token、监督审计原文 → 私有 source ledger；卡片 `source_refs` 仅引用 id/hash；自动泄漏扫描 + 复核。

### 6.3 Adapter 合同

```yaml
# .capdist/adapter.yaml 或私有工作目录中的 adapter.yaml
schema: capdist.adapter/v1
profile: ctf-exp       # or plain-skill
root: /path/to/DSH-CTF-Mode-Exp
sidecar_dir: /path/to/private/ctf-exp-metadata
eval: /path/to/private/ctf-exp-evals.yaml
private_ledger: /path/to/private/source-ledger.yaml
method_index: method-library/method-index.json
catalog: plugins/analysis-memory/knowledge-catalog.json
manifest: tools/install-manifest.json
expected_catalog_hash: <sha256 of method-index.json>   # 可选 stale-host 检查
outputs: {registry: /path/to/private/ctf-exp-registry.json}
commands: {build: [python3, tools/build_method_library.py], tests: [...]}
policy: {max_injectable_bytes: 20480, allow_case_private: true}
```

参考实现中 adapter 提供 `load_cards`、`lint`、`build(apply)`（默认 dry-run）、`eval`、`new_card_target`；CLI 另有 `migrate`（legacy → draft sidecar）与 `status`（metadata 状态迁移）；exp 额外提供 `catalog_hash`、target plan 与 `commands` 运行。Supervisor 审计仍是私有流程产物，不自动写入公开目标仓。

## 7. 泛用性增强机制

1. **核心/领域 profile/adapter 三层分离**：core 无 CTF/DSH 术语；profile 管领域检查（pwn/web/incident/runbook）；adapter 管布局/索引/测试。新增领域不需要改核心流程。
2. **能力阶梯 + 两场景/迁移测试**：L2/L3 才能发布；一张卡需通过：
   - 剥离测试（去题名/WP/flag/具体偏移仍成立）；
   - 迁移测试（换上下文/工具仍能指出适用与不适用）；
   - 证伪测试（反例、失败边界、反信号）；
   - 检索测试（陌生描述可命中；负查询不误配）；
   - 经济测试（足以行动，不是流水账）；
   - 时效测试（版本/构建/环境依赖、recheck 条件）。
3. **信号/反信号 + 共享词汇**：症状触发而非题名/工具名关键词；建立跨领域模式词汇（解析差异、信任边界、状态寿命、数值/序列化边界、资源计数、oracle、验证面等）；counterexamples/anti_signals 进入检索与 lint，抑制我们在 P005 看到的无关高分噪声。
4. **证据/范围/生命周期元数据**：E0–E3、scope、maturity、recheck_when、status；卡不是“发布即永久”，有复核/降级/替换路径。
5. **检索评测一等公民**：每卡正向 + 负向查询；维护留出集；记录 top-k/负命中/上下文体积；adapter 可接词法/向量/DSH method_lookup；阈值随领域 profile 设定。
6. **类型分层与渐进披露**：method 严格、reference 轻、case 私有；SKILL.md 短入口 + references 按需加载；控制上下文预算；避免“一张巨型卡”。
7. **可移植格式与工具**：Markdown+YAML、stdlib CLI、无服务/无强制 DSH；普通框架可直接读；可选 DSH bundle 只是安装糖。
8. **跨领域 fixture 与回归**：至少一个非 CTF 示例（如日志/配置解析、重试/幂等、数据校验、工程排障）+ 一个最小脱敏 CTF 示例；adapter parity 测试防止核心被 exp 特化。

## 8. 仓库布局建议

```text
capability-distillation/
├── SKILL.md                     # 入口：何时用、模式检测、阶段/门禁、最小流程
├── README.md / LICENSE
├── references/
│   ├── workflow.md
│   ├── card-standard.md
│   ├── evidence-and-generalization.md
│   ├── retrieval-and-eval.md
│   ├── privacy-and-review.md
│   ├── lifecycle.md
│   ├── adapters.md
│   └── anti-patterns.md
├── templates/                   # card/source/case/review/adapter
├── schemas/                     # card/source/adapter/eval JSON Schema
├── scripts/                     # cdistill（stdlib）：lint/build/eval/review/apply
│   └── adapters/                # plain_skill.py, ctf_exp.py
├── examples/
│   ├── generic/                 # 非 CTF 能力示例
│   └── ctf-mini/                # 最小脱敏示例（不含真 WP/flag/地址）
├── tests/
├── docs/{DESIGN,MIGRATION}.md
└── CHANGELOG.md
```

CLI 最小集：`cdistill lint`（schema/links/policy/size/dedupe/eval）、`cdistill build`（目标索引/派生 JSON，默认 dry-run，`--apply` 写回）、`cdistill eval`（正向/负向查询）、`cdistill review`（生成复核清单/报告），以及 `init`/`new`/`inspect`。`new`/`build` 默认 dry-run；`init` 除非 `--dry-run` 否则写 adapter 配置。目标仓/私密 ledger 路径由 adapter 配置，不写死 `/root/src/...`。

## 9. 分阶段实施与验收

- **P0 设计确认**：已完成。
- **P1 MVP**：已实现 —— SKILL.md/references/templates/schemas、`cdistill`（init/new/lint/build/eval/review/inspect）、plain-skill adapter、非 CTF fixture、unittest + CI。已证明脱离 DSH/CTF 可用。
- **P2 exp adapter（MVP 部分已实现）**：已实现 method-index 读取、外部 sidecar、legacy 计数、catalog/manifest/short-id 匹配与 dry-run/apply、eval；`method-index`/Python alias/测试计数/目标 build 作为 `post_apply_actions` 留给目标仓。真实 `DSH-CTF-Mode-Exp` 的只读集成（252 方法、1 个 canonical sidecar、251 legacy、catalog/manifest 无漂移、eval 通过）已验证；完整自动 alias/计数生成仍属后续。
- **P3 生命周期/安装（已实现部分）**：draft/active 交付过滤、`status`/`migrate` 生命周期命令、`review_after`/review interval 告警、`install` 安装脚本、`build --run-commands`、`expected_catalog_hash` stale-host 检查已实现（v0.2.0）。检索 telemetry、live `method_lookup`/`skill_delivery` 自动验证、可选 DSH bundle 待后续。

验收指标（先记基线，再设阈值）：

- 机械门禁：schema/lint/link/privacy 通过率；泄漏 0；重复/过期卡比例；CI 稳定。
- 检索：forward top-1/top-3、负查询误配、上下文字节；跨领域留出查询。
- 效率/质量：来源到发布周期、独立复核返工率、supervisor 指导有效案例比例（lookup→followup→Solver 实际采用）。
- 生命周期：recheck 到期处理率、superseded/retired 比例、失效环境标记覆盖率。

## 10. 风险与反模式

- 过度规范化：强制所有卡写满字段 → 变成官僚表格；用类型分层+模板化解。
- 把新仓库变成“第二方法库”：双源、漂移；目标仓保持唯一源，adapter 仅生成/校验。
- 关键词/触发词过拟合：用题名/工具名关键词骗过评测；坚持可观察信号、反信号、留出集、负查询、跨领域 fixture。
- 把 WP/题解/实例写进公开卡：靠自动扫描 + 独立隐私复核 + 私有 ledger 双保险。
- 把一次成功写成通用能力：能力阶梯/两场景/反例/范围字段；单例进 case。
- 绑死 DSH/CTF：核心无宿主 API；普通 adapter 优先落地。
- 只做工具不做流程：没有角色/门禁/复核，CLI 只会加速产出一堆未验证卡。
- 手工同步多处元数据：catalog/aliases/manifest/计数尽量由 adapter 生成或校验；避免再次出现“只改了目录忘了测试”。
- 忽视 host 缓存/时序：exp 侧保留 `catalog_hash`/重启刷新/迟到检索审计，作为 adapter 检查项而非核心逻辑。

## 11. 待确认决策（推荐默认）

| 决策 | 推荐默认 |
|---|---|
| 仓库范围 | skill+规范+CLI+adapters+fixtures；业务卡片留目标仓 |
| 卡格式 | Markdown+YAML 源，JSON 生成物 |
| 严格度 | 按 method/reference/checklist/case 分层 |
| exp 写回 | 默认 dry-run/patch，显式 apply |
| 私密来源 | 仓库外私有目录 + source ledger + 泄漏扫描 |
| DSH 打包 | 先纯 skill 仓库；bundle/安装脚本后期可选 |
| 命名/语言 | 仓库/技能 `capability-distillation`；内容中文优先、元数据英文键；CLI `cdistill` |
| 普通 skill 范围 | 支持任意 `SKILL.md`+references 布局，adapter 配置；不要求 DSH 插件 |
| 统一评测 | 每卡至少正向+负向查询；普通 skill 可选，exp 强制 |
| 独立复核 | 新 method 卡必须一次独立复核；case 可轻量 |

## 12. 参考

- 当前安装 DSH `0.3.0-rc.3` 的 skill 发现/注册说明：`docs/subsystems/skills.zh.md`（本地 `<name>/SKILL.md` 或 `<name>.md`、项目/用户/custom 根、不递归发现、description 目录上限）。
- 本项目经验来源：P002–P005 的 session/WP 对照、监督审计、方法库 build/test、检索噪声、私有/公开边界与 host 缓存问题。

## 13. 实现记录（v0.1.0）

- 目录：`SKILL.md`、`references/`（8 篇）、`templates/`、`schemas/`、`scripts/cdistill.py`+`scripts/capdist/`、`examples/plain-skill/`、`examples/ctf-exp/`、`tests/`、`.github/workflows/ci.yml`。
- 元数据：支持 front matter 或 sidecar；无外部依赖（自带 YAML subset 解析器）。`ctf-exp` 卡片正文保持目标仓原生 Markdown；sidecar 可放在目标仓外（如私有 metadata 目录），不污染现有构建器。
- 检索：确定性词法评分（字段加权、短语加分、CJK bigram、`min_score`、正/负查询）；eval schema 与阈值进入 lint。
- exp 目标兼容：catalog 现有条目可能用短 id，而 method-index 用 `skill/reference` 全 id；adapter 同时按 target id、`skill+reference` 与短 id 匹配，新增条目用 canonical 短 id。
- 安全/写回：默认 dry-run；`--apply` 只写 adapter 声明/目标 reconcile 的 registry/catalog/manifest；Python alias 表、method-index、硬编码测试计数和 host 重启不自动修改，作为 `post_apply_actions` 明示。
- 真实经验：对本地真实 `DSH-CTF-Mode-Exp` checkout 只读接入已验证（见测试/README）；未把任何 WP/flag/私有 session 数据放进本仓库。

## 14. 实现记录（v0.2.0）

- 生命周期：`status` 命令（draft/active/needs_recheck/superseded/retired；激活时校验；needs_recheck/superseded/retired 必须有理由；replacement 存在性检查）；`migrate` 为 legacy 卡生成 draft sidecar starter（不自动激活）；`review_after` 与 `policy.review_interval_days` 告警；draft 内容缺失降级为 warning，`--strict` 仍失败。
- 交付过滤：eval 默认只检索 `status: active`（可配 `statuses`）；exp 目标 reconcile 只看 active 卡，非 active 卡不再加入 catalog/manifest，仍留在目标中的非 active 卡会产生显式 warning。
- 主机新鲜度：`expected_catalog_hash` 与 `method-index.json` SHA-256 对比（与 DSH `method_lookup` 的 `catalog_hash` 计算一致），`inspect`/`lint`/`build` 暴露当前/期望/匹配状态；不一致时提示重建/刷新 host。
- 自动化：`build --apply --run-commands` 按配置执行目标 `build`/`tests` 命令并报告失败；`install` 通过 symlink/copy 安装到 DSH skills root（默认 dry-run，冲突需 `--force`）。
- 测试：38 项 unittest（含 lifecycle/migrate/install/run-commands/catalog-hash），真实 exp opt-in 集成测试同步校验 expected hash；CI Python 3.10/3.12。

## 15. 实现记录（v0.3.0）

- 新增 `cdistill bundle`：按 DSH 宿主 `materials.mjs` 的组成估算技能材料体积（`SKILL.md` + `skill-materials.json` 声明的 required references + 选定 references + 保守 wrapper/渲染开销），默认 64 KiB 上限、最多 8 个 reference、路径越界/缺失检查；输出逐文件 bytes/sha256、估算总量与 headroom。
- 背景：P006 首次 followup 同时选择 `kernel.md` + `kernel-bypass.md`（加上 `SKILL.md` 与 required `core-preconditions.md` 实际超过 64 KiB），宿主阻断并令 Solver work 进入 `failed/refusal`；supervisor 诊断后用单卡 `kernel-bypass.md` 重发恢复。`bundle` 把该 preflight 变成 supervisor 可执行命令。
- 测试：42 项 unittest（新增 bundle 估计/限额/非法路径/plain 适配与 catalog 紧凑格式保持）+ 真实 exp 集成测试（大包拒绝、窄包通过）。

## 17. 实现记录（v0.3.1 检索修复）

- P006 真实评测暴露 `search.card_tokens` 把 `anti_signals` 当正向权重（0.5），导致标注为反例的通用 Dirty Pipe/通用栈 ROP 查询反而命中新卡；改为 anti-signal 不参与正向权重，仅对“只出现在 anti-signal 中”的查询词做惩罚（0.75^n），并新增单元测试。
- 真实 P006 eval 从仅 3 个远域负例扩展到 9 个负例（含 Dirty Pipe、通用内核栈 ROP、setxattr 堆喷、modprobe_path、SMAP/AC、通用 canary ROP 等 confusable 查询），正例 6/6、负例 0 FP；目标测试同步加入 confusable negatives。
- 真实 P006 对账还发现 catalog 更新只追加 tags、不替换/删除旧 tag，导致收紧后的 `modprobe`/`rop`/`kpti`/`direction-flag` 仍留在 catalog；`_target_checks` 与 merge 现在比较并精确替换 `tags`，回归测试验证旧 tag 被移除。
- 测试：43 项 unittest（新增 anti-signal 检索测试与 catalog 格式/tag 替换测试）+ 真实 exp 集成测试；DSH-CTF-Mode-Exp `tests/run.py` 24 组通过。

## 18. 实现记录（v0.4.0 材料上限）

- 背景：P006 首次 followup 的 73,486 B 两卡包被宿主 64 KiB 上限阻断；用户要求提高。宿主上限实际位于 DSH-CTF-Mode-Exp 的 `analysis-orchestration/materials.mjs`、`ctf-mode/core.mjs`、`reference-policy.mjs`，非 DSH 核心硬编码。
- 宿主默认调整为：Solver required-skill bundle 128 KiB（`DSH_SKILL_BUNDLE_LIMIT_BYTES`）、CTF 主会话总包 256 KiB（`DSH_CTF_TOTAL_LIMIT_BYTES`，默认 2× specialist）、单文件材料 128 KiB（`DSH_SKILL_MATERIAL_FILE_LIMIT_BYTES`）；非法/非正整数环境变量回退默认。
- `cdistill bundle` 默认同步 128 KiB 并读取宿主 `DSH_SKILL_BUNDLE_LIMIT_BYTES`；`--limit 65536` 可复现旧拒绝；真实 exp 集成测试验证旧两卡包现在通过、单卡仍通过。
- 其他 64 KiB 限制（HTTP body、memory child result、observer brief、agent-instructions）是独立安全/上下文预算，未随技能材料上限一起改动。

## 16. 实现记录（v0.3.1）

- 真实 P006 对账发现 `ctf-exp` 的 catalog 写出会用 pretty JSON 重排整个 `knowledge-catalog.json`（约 1700 行格式 diff）；P005 时由手工/旧流程避免了该问题。改为按目标格式写“每卡一行”的紧凑 JSON，只有新增/更新卡行变化；未知 top-level 形状回退 pretty JSON。新增回归测试，真实目标 diff 从 1747 行降至 4 行（3 张新卡 + 逗号）。
- 测试：42 项 unittest + 真实 exp 集成测试；DSH-CTF-Mode-Exp 的 `tests/run.py`（含 method-library/knowledge-library）通过。
