# plan-tool 安装说明（新电脑）

把 `<PLAN_TOOL>` 换成实际克隆路径，例如 `C:\Projects\plan-tool`。

前置：本机已装 **Git、Python 3.10+、Node.js 18+、Cursor**。  
仓库地址以 remote 为准（常见：`https://github.com/rebibabo/plan-tool.git`）。

## 1) 拉代码

```powershell
git clone https://github.com/rebibabo/plan-tool.git "<PLAN_TOOL>"
cd "<PLAN_TOOL>"
```

已有目录则 `git pull`（之后也可靠 `start-plan-tool.ps1` 启动时自动 fetch/pull）。

## 2) 装依赖

```powershell
cd "<PLAN_TOOL>\backend"
pip install -r requirements.txt

cd "<PLAN_TOOL>\frontend"
npm install
```

`data.json` / `reports/` 不进 git：首次可从旧机器拷贝备份，或启动后由工具/网页生成。

## 3) 把 skill 挂到 Cursor 全局

正文只维护仓库内一份：

```
<PLAN_TOOL>\.cursor\skills\plan-review\SKILL.md
```

用**目录联接**让任意项目都能用到同一份（若 `%USERPROFILE%\.cursor\skills\plan-review` 已是普通文件夹，先改名备份再联接）：

```bat
mklink /J "%USERPROFILE%\.cursor\skills\plan-review" "<PLAN_TOOL>\.cursor\skills\plan-review"
```

验证：

```powershell
cmd /c dir /AL "%USERPROFILE%\.cursor\skills"
Get-Content "$env:USERPROFILE\.cursor\skills\plan-review\SKILL.md" -TotalCount 6
```

应看到 `JUNCTION`，且能读到 skill 正文。然后**重开 Cursor**（或新开 Agent）刷新 skill 列表。

macOS / Linux：

```bash
ln -s "<PLAN_TOOL>/.cursor/skills/plan-review" ~/.cursor/skills/plan-review
```

## 4) 开机自启（Windows，可选）

新建  
`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\start-plan-tool.bat`  
内容（路径改成你的 `<PLAN_TOOL>`）：

```bat
@echo off
REM startup: plan-tool backend+frontend (hidden) then open browser
powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "<PLAN_TOOL>\start-plan-tool.ps1"
```

取消自启：删除该 `.bat`。

### 启动脚本会做什么

`start-plan-tool.ps1`（失败不阻断打开网页）：

1. `git fetch`；若本地落后远程则 `git pull --ff-only`（已最新 / 网络失败 / 本地冲突或分叉 → 跳过）。日志：`logs/update.log`
2. 后台无窗口启动后端 `127.0.0.1:8000`、前端 `localhost:5173`（端口已占用则跳过）
3. 等前端就绪后打开 `http://localhost:5173`
4. 进程日志：`logs/backend.log`、`logs/frontend.log`

停服务：结束占用 `8000` / `5173` 的 `python` / `node` 进程。

## 5) 首次手动跑通

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<PLAN_TOOL>\start-plan-tool.ps1"
```

预期：后台起服务 → 浏览器打开 `http://localhost:5173`。

## 检查清单

- [ ] `python -c "import fastapi, uvicorn"` 无报错
- [ ] `frontend\node_modules` 已存在
- [ ] `%USERPROFILE%\.cursor\skills\plan-review` 是联接且指向本仓库 skill
- [ ] （可选）Startup 目录有 `start-plan-tool.bat` 且路径正确
- [ ] 手动跑一次 `start-plan-tool.ps1` 能打开网页
