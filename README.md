# 个人计划管理工具 (plan-tool)

本地部署、单人使用的个人计划管理工具。**网页给人交互，CLI 给 AI 操作**，三者共享同一份本地 `data.json` 作为唯一数据源。

- 🌐 **前端**：Vue 3 + Vite，日历 / 列表 / 报告视图
- ⚙️ **后端**：Python (FastAPI)，读/写 `data.json`
- 🤖 **CLI**：`cli.py`，给 AI 用的命令入口（增删改查 + 报告原料）

## 结构

```
plan-tool/
├── cli.py            # AI 用的 CLI（新增/更新/查询/删除 + 报告原料）
├── backend/          # FastAPI 后端，读写 data.json
│   ├── main.py
│   └── storage.py    # data.json 原子读写
├── frontend/         # Vue 3 + Vite 前端
│   └── src/
└── data.json         # 唯一数据源（不提交，本地生成）
```

> `data.json` 和 `reports/` 是个人数据，已在 `.gitignore` 中排除，不会提交到仓库。

## 运行

```bash
# 后端（需先 pip install -r backend/requirements.txt）
cd backend && uvicorn main:app --reload

# 前端
cd frontend && npm install && npm run dev
```

打开前端地址即可使用。CLI 用法见下方。

## CLI 用法（给 AI / 终端）

```bash
python3 cli.py add "写接口文档" -p P1 -d "2026-08-31" -n "备注" -t "子任务1" -t "子任务2"
python3 cli.py list              # 列出任务
python3 cli.py find "接口"       # 按标题搜索拿 id
python3 cli.py get t-8f3a        # 查看详情
python3 cli.py update t-8f3a --status done
python3 cli.py delete t-8f3a
python3 cli.py goal --set "本周目标"
python3 cli.py report day 2026-08-30        # 输出当日报告原料
python3 cli.py report check week 2026-08-30 # 检查本周缺哪些日报
```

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

## 使用边界

本工具只管理**个人事务**。公司工作（排期、业务数据、客户信息）请走公司内部工具——因为这里的任务数据会进入 AI 上下文，等同外发。
