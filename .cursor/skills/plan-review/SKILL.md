---
name: plan-review
description: 目标制定 + 计划跟踪 + 复盘 + 周报生成的 SOP。当用户要求「定目标 / 做计划（日/周/月）/ 拆任务 / 复盘 / 写周报 / 总结 / 跟踪进度」时使用。核心方法论：差距公式（问题=目标-现状）+ SMART 定目标、5W2H 拆任务、GRAI 六步复盘、金字塔原理写周报。与 plan-tool 网页/CLI 共用 data.json。
---

# 计划 + 复盘 SOP

> **Canonical 位置**：本文件在 `plan-tool` 仓库内（`.cursor/skills/plan-review/SKILL.md`）。  
> 本机 `~/.cursor/skills/plan-review` 通过目录联接指向此处，改一处即可全局生效。  
> **新电脑安装 / 全局 skill / 开机自启** → 见仓库根 [`INSTALL.md`](../../../INSTALL.md)，不在本 skill 展开。

## 适用范围

个人事务（学习、个人项目、开源项目）和公司内部工作（技术债、排期内任务跟踪等）都可以用这套 SOP 记录。数据只落在本机 `data.json` / `~/plans/`，不上传公网、不建公网访问链接（沿用工作区级防泄露策略）。

涉及客户信息、未公开的商业机密（对外合同条款、未公开财报数据等）时单独判断，优先走公司内部工具（飞书/Jira 等）；技术类问题（bug、根因、修复方案）这类工程记录直接记这里没问题。

## 定位

把「目标 → 任务 → 跟踪 → 复盘 → 周报」串成一条可重复的闭环。

三套 SOP 的关系：

```
code-reading（读懂项目）→ engineering-wiki（沉淀判断）→ plan-review（管理行动与迭代）
                                              ↑ 复盘的「规律」能反过来喂给它
```

## 目录结构

```
~/plans/                       # 手写 Markdown 场景（清单/复盘）
├── plans/                     # 计划清单（Markdown 手写场景用）
│   └── 2026-08.md             # 按月一个文件
└── reviews/                   # 复盘文档（GRAI 六步）
    └── 2026-08-W3.md

<plan-tool 仓库根>             # 任务数据 + 报告都在这里
├── data.json                  # 任务唯一数据源（只走 CLI 读写）
└── reports/                   # 日/周/月报落盘目录（plan report check 扫这里）
    └── report-2026-09-06-week.md
```

### 报告文件命名规则

- 日报：`report-YYYY-MM-DD-day.md`，日期使用报告当天。
- 周报：`report-YYYY-MM-DD-week.md`，日期使用该周周日（周一至周日的结束日期）。
- 月报：`report-YYYY-MM-DD-month.md`，日期使用该月最后一天。
- 文件名必须使用英文半角连字符和小写类型名；不要使用 `2026-08-W1.md` 这类自定义格式，否则 `plan report check` 无法识别。
- 报告统一落盘到 plan-tool 仓库根 `reports/`（与 `cli.py` 同级，即 `plan report check` 扫描的目录）。**不要**写到 `~/plans/reports/`，CLI 检查不到。

## 核心数据结构：计划清单（唯一数据源）

数据只有一个 Markdown 文件，**按「目标 → 任务」嵌套，DDL 字段承载时间**。日/周/月视图都是按 DDL 过滤出来的，不单独存三份：

```markdown
# 2026-08 计划清单

## 🎯 目标 O1：一句话说清要达成什么
- 现状：xxx（差距 = 目标 − 现状，写清楚差在哪）
- SMART：S / M / A / R / T 逐条过一遍
- 优先级：P0 / P1 / P2
- DDL：2026-08-31
- 状态：🟡 进行中 / 🟢 已完成 / 🔴 受阻 / ⚪ 未开始

### 任务 T1.1：任务名
- 内容：做什么
- 5W2H：Who / What / When / Where / Why / How（拆不细才填，别硬填）
- 优先级：P0 / P1 / P2
- DDL：2026-08-15
- 状态：[ ] todo / [~] doing / [x] done
```

**视图派生规则**：
- 日计划 = 今天 DDL 的任务
- 周计划 = 本周 DDL 的任务
- 月计划 = 本月 DDL 的目标

## 个人计划管理工具（JSON 数据源）

> 本 skill 支持两种数据存储，方法论（差距公式 / SMART / GRAI / 金字塔）共用，只是「落盘格式」不同：
> - **Markdown 清单**（上一节）：`~/plans/`，适合纯手写、纯 AI 读写的计划。
> - **JSON 数据**（本节）：`data.json`，是「个人计划管理工具」的唯一数据源，网页和 CLI 共用。**AI 只通过 CLI 操作，禁止通读 data.json。**

### AI 必读速查（定计划时只看本节即可，勿通读全文方法论）

**红线**：
- ❌ 禁止 `Get-Content` / `cat` / Read / 编辑器打开整份 `data.json` 再塞进对话
- ❌ 禁止为「了解现状」而 dump 全库
- ✅ 一律：`plan <子命令> ...`（本机包装命令，见下方「数据文件位置」；无该命令的环境回退 `python <plan-tool>/cli.py`）

**日计划三步**（制定今天计划的标准流程）：
```text
1. plan today              # 本周目标 + 今日 DDL + 进行中非今日
2. plan add ...            # 按需新增；或 update <id> ...
3. plan list --today       # 确认今日清单；不要再 list --all
```

**常用命令**：
| 场景 | 命令 |
|------|------|
| 今日视图 | `plan today` |
| 今日待办摘要 | `plan list --today` |
| 本周 DDL | `plan list --week` |
| 未完成（默认） | `plan list`（已排除 done） |
| 含已完成 | `plan list --all` |
| 按状态 | `plan list --status todo,doing` |
| 搜索 | `plan find <关键词>` |
| 详情（note 默认截断 400 字） | `plan get <id>` |
| 完整备注 | `plan get <id> --full` |
| 新增 | `plan add "标题" -p P0 -d 2026-09-08T23:59:00+08:00 -t "子任务" -n "短备注"` |
| 改状态 | `plan update <id> -s done` |
| 本周目标 | `plan goal` / `plan goal --set "..."` |

**note 要短**：写入备注只留差距/SMART/关联要点；长过程放到 reviews/reports，避免 `get` 与报告原料膨胀。

### 数据文件位置

本 skill 与 **plan-tool 仓库同仓**。`data.json` 在仓库根目录（相对本文件：`../../../data.json`）。

以克隆后的仓库根目录为准，使用相对路径 `data.json`。

**`plan` 包装命令**（本机已装，优先使用）：`~/.local/bin/plan`（Git Bash）+ `~/.local/bin/plan.cmd`（PowerShell / cmd），等价于 `python <plan-tool>/cli.py`。该目录已在 PATH 中，无需改 rc 文件；换机器或仓库路径变更时重建这两个脚本即可。

定位顺序：
1. 本机有 `plan` 命令 → 直接用
2. 否则试本机已知克隆路径下的 `cli.py`
3. 仍没有 → 问用户工具目录在哪

**不要**在 skill 目录、`~/plans/` 下另建 data.json。**不要**让 AI 直接改 JSON；一律走 CLI（CLI 内部已原子写、与网页同锁）。

### Schema（与网页前端对齐，不可另起一套）

```json
{
  "tasks": [
    {
      "id": "t-8f3a",                  // 短随机串 t-xxxx（由 cli.py add 生成）
      "title": "写接口文档",            // 必填，非空
      "priority": "P0",                 // P0 / P1 / P2（重要度）
      "ddl": "2026-08-30T18:00:00",     // 紧急度：截止时间，ISO8601；无截止为 null
      "status": "doing",                // todo / doing / done / blocked
      "note": "## 要点\n- ...",         // Markdown 备注，可空字符串
      "subtasks": [                     // 子任务，可空数组
        { "id": "s-1", "title": "整理参数", "done": true }
      ],
      "createdAt": "2026-08-30T09:00:00",  // ISO8601，创建时生成
      "completedAt": null                   // 完成时间为 ISO8601，未完成为 null
    }
  ]
}
```

**字段约束**：
- `priority` 只能是 `P0/P1/P2`，`status` 只能是 `todo/doing/done/blocked`，写错网页会读不了。
- `ddl` 是**可选**的：没有截止时间的任务 `ddl` 为 `null`（日历视图只显示有 `ddl` 的任务）。
- `completedAt`：状态切到 `done` 时填当前时间；切回非 done 时清回 `null`。
- 进度不存字段，由 `subtasks[].done` 动态算（`done 数 / 总数`）。
- 四象限由 `priority`（重要）× `ddl`（紧急）交叉得出，**不额外存「象限」字段**。

### 操作规范（自然语言 → CLI，禁止 dump data.json）

1. **加任务**：`plan add "标题" -p P0 -d <ISO8601> -t "子任务" -n "短备注"`。用户说「明天前…」时把 ddl 解析成明天的 ISO8601。
2. **改状态 / 标完成**：`plan update <id> -s done`（CLI 会写 `completedAt`）。先 `find`/`list --today` 拿 id，再 update。
3. **改优先级 / 改 DDL**：`plan update <id> -p P1 -d ...` 或 `--clear-ddl`。
4. **子任务**：`plan update <id> --add-subtask "..."` / `--rm-subtask "..."`（CLI 只能增删子任务，勾选完成态需网页端）。
5. **生成报告**：`plan report day|week|month` 取原料 → AI 按金字塔写正文 → 落盘 plan-tool 仓库根 `reports/`（与 `cli.py` 同级、`plan report check` 扫描的目录；UTF-8 **无 BOM**）。

> 权威数据仍是单份 `data.json`（不拆多文件）。省 Token 靠 CLI 摘要视图，不靠拆库。

### Token 用量对照（改 CLI/Skill 后的验收）

同场景各跑 1 次，用现有账单/对照工具记 `total` / `in` / `cache_r`：

| 场景 | 正确做法 | 错误对照（勿再犯） |
|------|----------|-------------------|
| 制定今日计划 | `today` → `add`×N → `list --today` | 通读 Skill 全文 + dump 整份 data.json |
| 查看某任务 | `get <id>`（默认截断 note） | `get --full` 或打开 JSON 搜 |

验收直觉：定日计划应落到「工具回包仅数行～数十行」；transcript 中不应再出现整份 JSON。`cache_r` 可能仍有会话底座，但不应被 data dump 抬一截。

### 报告模板（金字塔原理，与工具前端 `POST /reports` 同构）

时间段归属口径：**已完成** = `completedAt` 落在区间内；**进行中/待办** = `ddl` 落在区间内。区间：日 = 当天，周 = 周一起 7 天，月 = 1 号到月末。

```markdown
# 周报告（8月24日 – 8月30日）

## 结论
本周共 N 项任务，完成 X 项，重点：<最重要的完成项>，仍有 Y 项进行中。

## 已完成（X）
- [P0] 任务名
- [P1] 任务名（子块进度 2/3）

## 进行中（Y）
- [P1] 任务名

## 下一步
- <任务名>：优先推进，截止 <ddl>
```

## 完整流程（六环节，每环节一个方法论）

| 环节 | 方法论 | 产物 |
|---|---|---|
| ① 定目标 | 差距公式 + SMART | 目标节 |
| ② 拆任务 | 5W2H（按需） | 任务节 |
| ③ 跟踪 | 改状态字段 | 更新清单 |
| ④ 复盘 | GRAI 六步 | reviews/*.md |
| ⑤ 周报 | 金字塔原理 | reports/*.md |
| ⑥ 迭代 | 复盘第 6 步提炼 | 喂给 engineering-wiki |

## 方法论速查（TODO：细节待补全）

### 差距公式
`问题 = 目标 − 现状`：先把现状写清楚，目标才不是空话。

### SMART
- S Specific（具体）、M Measurable（可衡量）、A Achievable（可达成）、R Relevant（相关）、T Time-bound（有时限）
- TODO：每条给正反例

### 5W2H
- Who / What / When / Where / Why / How
- TODO：什么时候该用（拆不动任务时兜底），什么时候是负担

### GRAI 六步复盘
1. 回顾目标：当初定的目标是什么（贴回目标节原话）
2. 叙事过程：实际做了什么（流水账，不评价）
3. 评估结果：目标 − 结果 = 差距，量化
4. 分析原因：差距的根因（内因 / 外因分开）
5. 推演规律：下次同类目标怎么做更好
6. 形成文档：把 5 落成可复用的一条判断 → 回头可提炼进 engineering-wiki
- TODO：每步的正反例

### 金字塔原理（写周报）
结论先行，再给支撑，不铺流水账。
- TODO：周报模板的具体字段

## 周报模板

### 内部落盘版（reports/report-*-week.md，给自己归档）

```
结论先行：本周目标达成度 XX%（O1 完成、O2 受阻…）
├─ 分论点1：完成了什么（[x] 任务列表）
├─ 分论点2：没完成什么 + 原因（受阻项 + 根因一句）
└─ 下一步：下周最重要的 3 件事（P0 优先）
```

### 对外发送版（发给领导，从内部版提炼；用户确认格式，以后默认采用）

**三条铁律：不写完成任务数量、不写任务级别（P0/P1）、不流水账**（零散同类项合并成一条）。

```markdown
**本周核心进展**：<一句话，最重要成果 + 次要成果带过>

**已完成**：
1. **<一个词定性>**：<做了什么，含可感知效果>
2. **<一个词定性>**：<做了什么>
3. ...（按重要度从高到低，一般 4~5 条）

**下周目标**：
1. **<一个词定性>**：<计划做什么>（最优先排第一，一般 3~4 条）
2. ...
```

要点：每条「一个词 + 冒号」定调，让领导 10 秒看完；学习类、工具类零散项合并为一条放最后；遗留项放进「下周目标」第一条并标注最优先。

## 复盘模板（TODO：待补全）

```
# 2026-08-W3 复盘

1. 回顾目标：
2. 叙事过程：
3. 评估结果：
4. 分析原因：
5. 推演规律：
6. 形成文档（可提炼进 engineering-wiki）：
```
