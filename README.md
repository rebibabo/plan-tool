# 个人计划管理工具 (plan-tool)

本地部署、单人使用的个人计划管理工具。**网页给人交互，CLI 给 AI 操作**，三者共享同一份本地 `data.json` 作为唯一数据源。

- 🌐 **前端**：Vue 3 + Vite，日历 / 列表 / 报告视图
- ⚙️ **后端**：Python (FastAPI)，读/写 `data.json`
- 🤖 **CLI**：`cli.py`，给 AI 用的命令入口（增删改查 + 报告原料）

## 结构

```
plan-tool/
├── cli.py                 # AI 用的 CLI（新增/更新/查询/删除 + 报告原料）
├── start-plan-tool.ps1    # 一键启动：检查更新 + 后端/前端 + 打开网页
├── INSTALL.md             # 新电脑安装：依赖、全局 skill、开机自启
├── backend/               # FastAPI 后端，读写 data.json
│   ├── main.py
│   └── storage.py         # data.json 原子读写
├── frontend/              # Vue 3 + Vite 前端
│   └── src/
└── data.json              # 唯一数据源（不提交，本地生成）
```

> `.gitignore` 已排除 `data/`、`data.json` 及其备份和锁文件、`reports/` 和 `logs/`。这些内容仅保存在本机。

## Cursor Skill（plan-review）

SOP 在 `.cursor/skills/plan-review/SKILL.md`。新电脑如何挂到全局 / 开机自启见 [`INSTALL.md`](./INSTALL.md)。

## 运行

```bash
# 后端（需先 pip install -r backend/requirements.txt）
cd backend && uvicorn main:app --reload

# 前端
cd frontend && npm install && npm run dev
```

打开前端地址 `http://localhost:5173` 即可使用。CLI 用法见下方。

### 一键启动 / 开机自启（Windows）

日常双击或执行 `start-plan-tool.ps1` 即可。新电脑安装、全局 skill 联接、开机自启 bat 的完整步骤见 [`INSTALL.md`](./INSTALL.md)。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\start-plan-tool.ps1
```

## CLI 用法（给 AI / 终端）

> AI **禁止**通读 `data.json`；用摘要命令即可。`list` 默认排除 `done`。

```bash
python3 cli.py today                          # 今日视图：周目标 + 今日DDL + 进行中非今日
python3 cli.py add "写接口文档" -p P1 -d "2026-08-31" -n "备注" -t "子任务1" -t "子任务2"
python3 cli.py list                           # 未完成任务摘要
python3 cli.py list --today                   # 仅今日 DDL
python3 cli.py list --week                    # 仅本周 DDL
python3 cli.py list --status todo,doing       # 按状态
python3 cli.py list --all                     # 含已完成
python3 cli.py find "接口"                    # 按标题搜索拿 id
python3 cli.py get t-8f3a                     # 详情（note 默认截断 400 字）
python3 cli.py get t-8f3a --full              # 完整备注
python3 cli.py update t-8f3a --status done
python3 cli.py delete t-8f3a
python3 cli.py goal --set "本周目标"
python3 cli.py report day 2026-08-30          # 输出当日报告原料
python3 cli.py report check week 2026-08-30   # 检查本周缺哪些日报
```

**定日计划推荐**：`today` → `add`/`update` → `list --today` 确认。

### 报告体系

- **日报 / 周报 / 月报**：CLI 只输出任务原料（含备注），**正文由 AI 用金字塔原理撰写**（结论先行 → 已完成 / 进行中 → 下一步），落盘到 `reports/`。
- **依赖链**：周报需先补齐每天日报；月报需先补齐每周周报。可用 `report check` 检查缺失。
- **完成时间口径**：某天/周/月 = 「已完成任务（completedAt 落在区间）」+「待办/进行中（ddl 落在区间且未完成）」。

## 任务模型

| 字段 | 说明 |
|---|---|
| `id` | 唯一标识，如 `t-8f3a`（子任务 `s-xxxx`） |
| `title` | 任务名 |
| `priority` | `P0`（重要且紧急）/ `P1` / `P2` |
| `status` | `todo` / `doing` / `done` / `blocked` |
| `ddl` | 截止时间（ISO），可为 null |
| `note` | Markdown 备注（可记录问题与解决方案） |
| `subtasks` | 子任务数组，`done` 逐个勾选 |
| `createdAt` / `completedAt` | 创建 / 完成时间（切 done 自动记录，切走清空） |

## Codex 和 Qoder 自动管理任务（Windows）

在项目根目录执行以下命令。安装器会备份将修改的配置和脚本至用户目录下的 `~/.plan-tool/backups/`。当前要求解释器和用户目录路径不含空格和特殊字符。

```powershell
python scripts/footprint_hooks.py install
python scripts/footprint_hooks.py status
plan today
```

- Codex CLI 用 `/hooks` 检查并信任 plan-tool 的 UserPromptSubmit 和 Stop。Qoder IDE 需要重启，CLI 重新开会话。两个客户端沿用原安装路径 `~/.plan-tool/footprints.py`。保留已有的其他 Hook。
- 提出明确需求（如「帮我优化日历布局」）时，UserPromptSubmit 在任务清单新建 P1「进行中」任务，不填截止时间。若有唯一同名待办或进行中任务，沿用其 ID、优先级、截止时间和子任务。同名候选不明确或已有受阻任务时跳过。
- 在同一会话中说「再加上移动端适配」，会更新同一条任务的补充要求。Stop 从回复首句提取进展或交付结果。备注只保留最新的补充要求和进展或结果，已被手动改写的行会保留。另起事项时可以说「新任务：整理旅行照片」。
- AI 收到固定提示，交付整项需求时用「已完成：优化日历布局并适配移动端。」等首句概括。只有识别到交付且没有未勾选子任务才会自动完成。同日继续提出明确修改时，可重新打开本会话自动完成的任务。列表按创建日或完成日显示，日历优先使用完成日或截止日，无截止时间的进行中任务显示在创建日。
- 无需手动执行命令。识别使用本地规则，不额外调用模型，不读历史聊天。只保存提取的标题、简短备注及关联用的会话和轮次摘要值，最近保留 256 个会话关联。普通问答、指定不记录的轮次、疑似敏感输入会跳过。可在请求中写「不要记录」。缺少会话 ID 的客户端只能按交付首句登记。没有轮次 ID 时无法可靠区分乱序回复。识别可能漏记或误判，可直接在列表修改，或用 `plan done "优化日历布局" -n "适配移动端"` 补录。
- 更新脚本后重新运行 install。卸载命令为 `python scripts/footprint_hooks.py uninstall`，仅撤销本工具的注册，保留任务、备份和旧版本本地数据。

## 使用边界

本工具只管理**个人事务**。公司工作（排期、业务数据、客户信息）请走公司内部工具。自动记录为用户级配置，覆盖本机各项目。过滤规则无法识别所有敏感内容，在敏感项目中请先禁用本工具的 Hook。
