"""个人计划管理工具后端：极简 FastAPI，只做 JSON 读写 + 任务 CRUD + 报告生成。"""

import secrets
import string
from datetime import datetime, timezone, date, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException, Header, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import storage

REPORTS_DIR = Path(__file__).resolve().parent.parent / "reports"

app = FastAPI(title="plan-tool")

# 单人本地：只放行 Vite 前端来源。
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Capture-Revision"],
)

# 状态与优先级取值，前后端约定一致。
STATUSES = {"todo", "doing", "done", "blocked"}
PRIORITIES = {"P0", "P1", "P2"}


def _gen_id() -> str:
    """短随机 id，形如 t-8f3a，保证网页和 AI 定位同一对象。"""
    alphabet = string.ascii_lowercase + string.digits
    return "t-" + "".join(secrets.choice(alphabet) for _ in range(4))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _week_start() -> date:
    """本周周一（自然周，周一起始，与前端日历一致）。"""
    today = date.today()
    return today - timedelta(days=today.weekday())


class TaskIn(BaseModel):
    """新增/更新任务用的输入模型。"""

    title: str = Field(min_length=1)
    priority: str = "P1"
    ddl: str | None = None
    status: str = "todo"
    note: str = ""
    subtasks: list = []


class TaskPatch(BaseModel):
    """部分更新：字段都可选，只改传了的字段。"""

    title: str | None = None
    priority: str | None = None
    ddl: str | None = None
    status: str | None = None
    note: str | None = None
    subtasks: list | None = None


@app.get("/tasks")
def list_tasks(response: Response):
    data = storage.read()
    response.headers["X-Capture-Revision"] = data.get("captureRevision", "0")
    return data["tasks"]


@app.put("/tasks")
@storage.serialized
def replace_tasks(tasks: list[dict], x_capture_revision: str = Header("0")):
    """整体替换任务列表，用于前端撤销/重做。"""
    data = storage.read()
    if x_capture_revision != data.get("captureRevision", "0"):
        raise HTTPException(409, "任务列表已更新，旧快照已失效")
    data["tasks"] = tasks
    storage.write(data)
    return data["tasks"]


@app.post("/tasks", status_code=201)
@storage.serialized
def create_task(t: TaskIn):
    if t.priority not in PRIORITIES:
        raise HTTPException(400, f"priority 必须是 {sorted(PRIORITIES)} 之一")
    if t.status not in STATUSES:
        raise HTTPException(400, f"status 必须是 {sorted(STATUSES)} 之一")
    data = storage.read()
    task = {
        "id": _gen_id(),
        "title": t.title,
        "priority": t.priority,
        "ddl": t.ddl,
        "status": t.status,
        "note": t.note,
        "subtasks": t.subtasks,
        "createdAt": _now(),
        "completedAt": _now() if t.status == "done" else None,
    }
    data["tasks"].append(task)
    storage.write(data)
    return task


@app.patch("/tasks/{task_id}")
@storage.serialized
def update_task(task_id: str, patch: TaskPatch):
    if patch.status is not None and patch.status not in STATUSES:
        raise HTTPException(400, f"status 必须是 {sorted(STATUSES)} 之一")
    if patch.priority is not None and patch.priority not in PRIORITIES:
        raise HTTPException(400, f"priority 必须是 {sorted(PRIORITIES)} 之一")
    data = storage.read()
    for task in data["tasks"]:
        if task["id"] == task_id:
            fields = patch.model_dump(exclude_unset=True)
            for key, val in fields.items():
                task[key] = val
            # 状态切到 done 记完成时间，切走则清空。
            if "status" in fields:
                if task["status"] == "done":
                    task["completedAt"] = task.get("completedAt") or _now()
                else:
                    task["completedAt"] = None
            storage.write(data)
            return task
    raise HTTPException(404, f"任务 {task_id} 不存在")


@app.delete("/tasks/{task_id}", status_code=204)
@storage.serialized
def delete_task(task_id: str):
    data = storage.read()
    before = len(data["tasks"])
    data["tasks"] = [t for t in data["tasks"] if t["id"] != task_id]
    if len(data["tasks"]) == before:
        raise HTTPException(404, f"任务 {task_id} 不存在")
    storage.write(data)


# ---- 报告 ----
# 报告由 AI（Claude Code / Cursor + plan-review skill）生成，写到 reports/*.md。
# 后端只负责「读取并展示」已生成的报告，不自己生成总结。

class ReportIn(BaseModel):
    type: str = "day"  # day | week | month
    date: str | None = None  # YYYY-MM-DD，缺省今天


def _parse_date(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%d")


@app.get("/reports")
def list_reports():
    """列出所有已生成的报告文件（按时间倒序）。"""
    if not REPORTS_DIR.exists():
        return []
    items = []
    for f in sorted(REPORTS_DIR.glob("report-*.md"), reverse=True):
        items.append({"name": f.name, "path": str(f), "modified": f.stat().st_mtime})
    return items


@app.post("/reports")
def read_report(r: ReportIn):
    """读取指定日期 + 类型的报告文件内容。"""
    if r.type not in {"day", "week", "month"}:
        raise HTTPException(400, "type 必须是 day/week/month")
    base = _parse_date(r.date) if r.date else datetime.now()
    filename = f"report-{base.strftime('%Y-%m-%d')}-{r.type}.md"
    path = REPORTS_DIR / filename
    if not path.exists():
        raise HTTPException(404, f"报告 {filename} 不存在，请先用 AI 生成")
    # utf-8-sig：去掉 Windows/编辑器可能写入的 BOM，否则首行「# 标题」无法被 Markdown 识别
    return {"content": path.read_text(encoding="utf-8-sig"), "path": str(path)}


@app.get("/reports/read")
def read_report_by_name(name: str):
    """按文件名读取报告（用于从报告列表直接打开）。"""
    path = REPORTS_DIR / name
    if not path.exists() or not path.is_file():
        raise HTTPException(404, f"报告 {name} 不存在")
    return {"content": path.read_text(encoding="utf-8-sig"), "path": str(path)}


class ReportWriteIn(BaseModel):
    content: str


@app.put("/reports/write")
def write_report_by_name(name: str, body: ReportWriteIn):
    """保存（覆盖）报告内容，用于前端手动编辑后写回 reports/*.md。"""
    if ".." in name or "/" in name or "\\" in name:
        raise HTTPException(400, "非法文件名")
    path = REPORTS_DIR / name
    # 写入前去掉 BOM，避免再次污染 Markdown 首行标题
    path.write_text(body.content.lstrip("\ufeff"), encoding="utf-8")
    return {"name": name, "path": str(path)}


# ---- 周目标 ----
# 单个目标（一句话），按自然周（周一起始）自动滚动：
# 存的 week 不是本周周一时，GET 返回 null，表示本周尚未设置。

class WeeklyGoalIn(BaseModel):
    text: str = Field(min_length=1)


@app.get("/weekly-goal")
def get_weekly_goal():
    data = storage.read()
    goal = data.get("weeklyGoal")
    if not goal or goal.get("week") != _week_start().isoformat():
        return None
    return goal


@app.put("/weekly-goal")
@storage.serialized
def set_weekly_goal(g: WeeklyGoalIn):
    data = storage.read()
    goal = {"week": _week_start().isoformat(), "text": g.text}
    data["weeklyGoal"] = goal
    storage.write(data)
    return goal

