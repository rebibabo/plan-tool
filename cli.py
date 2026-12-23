#!/usr/bin/env python3
"""plan-tool CLI：给 AI（Claude Code）操作本地 data.json 用。

不依赖后端进程，直接复用 backend/storage.py 的读/写/加锁，
与后端、网页共享同一份 data.json。字段约定与 backend/main.py 对齐。

定位约定：每个任务有唯一 id（形如 t-bju1）。AI 的标准工作流是
先用 `find`/`list` 拿到 id，再用 `get`/`update`/`delete <id>` 精确定位操作。
标题关键词只用于「找 id」，不作为改/删的定位依据（标题可能重复或被修改）。
"""

import argparse
import secrets
import string
import sys
from datetime import datetime, timezone, date, timedelta
from pathlib import Path

# 让 cli.py 能 import backend/ 下的 storage（data.json 定位依赖 storage 内部逻辑）。
sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))
import storage  # noqa: E402
import footprints  # noqa: E402

STATUSES = {"todo", "doing", "done", "blocked"}
PRIORITIES = {"P0", "P1", "P2"}

_STATUS_CN = {"todo": "未开始", "doing": "进行中", "done": "已完成", "blocked": "受阻"}


def _gen_task_id() -> str:
    """短随机 id，与 main.py 保持一致，形如 t-8f3a。"""
    alphabet = string.ascii_lowercase + string.digits
    return "t-" + "".join(secrets.choice(alphabet) for _ in range(4))


def _gen_subtask_id() -> str:
    """子任务 id，随机 4 位保证唯一，形如 s-8f3a。"""
    alphabet = string.ascii_lowercase + string.digits
    return "s-" + "".join(secrets.choice(alphabet) for _ in range(4))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _week_start() -> date:
    """本周周一（自然周，周一起始，与后端/前端日历一致）。"""
    today = date.today()
    return today - timedelta(days=today.weekday())


# ---- 定位辅助 ----

def _find_by_id(tasks, task_id):
    for t in tasks:
        if t.get("id") == task_id:
            return t
    return None


def _find_by_keyword(tasks, keyword):
    kw = keyword.lower()
    return [t for t in tasks if kw in (t.get("title") or "").lower()]


def _require_task(task_id):
    """按 id 找任务，找不到时给出清晰错误并提示如何定位。"""
    data = storage.read()
    task = _find_by_id(data["tasks"], task_id)
    if task is None:
        print(f"错误：找不到任务 {task_id}。", file=sys.stderr)
        print("  提示：用 `cli.py find <关键词>` 或 `cli.py list` 查 id。", file=sys.stderr)
        sys.exit(1)
    return data, task


# ---- 各命令 ----

@storage.serialized
def add_task(args) -> int:
    if args.priority not in PRIORITIES:
        print(f"错误：priority 必须是 {sorted(PRIORITIES)} 之一", file=sys.stderr)
        return 1
    if args.status not in STATUSES:
        print(f"错误：status 必须是 {sorted(STATUSES)} 之一", file=sys.stderr)
        return 1

    subtasks = [
        {"id": _gen_subtask_id(), "title": s, "done": False}
        for s in args.subtask
    ]
    task = {
        "id": _gen_task_id(),
        "title": args.title,
        "priority": args.priority,
        "ddl": args.ddl,
        "status": args.status,
        "note": args.note,
        "subtasks": subtasks,
        "createdAt": _now(),
        "completedAt": _now() if args.status == "done" else None,
    }

    data = storage.read()
    data["tasks"].append(task)
    storage.write(data)

    print(f"✅ 已新增任务 {task['id']}：{task['title']}")
    if subtasks:
        print(f"   子任务 {len(subtasks)} 个：" + "、".join(s["title"] for s in subtasks))
    if args.ddl:
        print(f"   ddl：{args.ddl}")
    return 0


def _parse_status_filter(raw: str):
    """解析逗号分隔 status；非法值返回 (None, error_msg)。"""
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    if not parts:
        return None, "status 过滤不能为空"
    bad = [p for p in parts if p not in STATUSES]
    if bad:
        return None, f"非法 status：{bad}，可选 {sorted(STATUSES)}"
    return set(parts), None


def _ddl_date(task):
    return _iso_to_date(task.get("ddl"))


def _filter_tasks(tasks, *, keyword=None, statuses=None, today=False, week=False, active=False):
    """按关键词 / 状态 / 今日或本周 DDL / active 过滤。statuses=None 表示不过滤状态。"""
    out = list(tasks)
    if keyword:
        out = _find_by_keyword(out, keyword)
    if statuses is not None:
        out = [t for t in out if t.get("status") in statuses]
    if today and week:
        raise ValueError("--today 与 --week 不能同时使用")
    if today:
        d = date.today()
        out = [t for t in out if _ddl_date(t) == d]
    elif week:
        start, end = _week_range(date.today())
        out = [t for t in out if (dd := _ddl_date(t)) is not None and start <= dd <= end]
    if active:
        # 未完成，且无 DDL 或 DDL 未早于 30 天前（丢掉长期僵尸待办的噪音）
        floor = date.today() - timedelta(days=30)
        filtered = []
        for t in out:
            if t.get("status") == "done":
                continue
            dd = _ddl_date(t)
            if dd is None or dd >= floor:
                filtered.append(t)
        out = filtered
    return out


def _print_task_line(t):
    subs = len(t.get("subtasks", []))
    ddl = f"  截止 {t['ddl']}" if t.get("ddl") else ""
    print(f"  [{t['priority']}] {t['id']}  {t['title']}  ({t['status']}, {subs} 子任务{ddl})")


def list_tasks(args) -> int:
    data = storage.read()
    tasks = data["tasks"]

    if args.all and args.status:
        print("错误：--all 与 --status 不能同时使用", file=sys.stderr)
        return 1
    if args.today and args.week:
        print("错误：--today 与 --week 不能同时使用", file=sys.stderr)
        return 1

    if args.all:
        statuses = None
    elif args.status:
        statuses, err = _parse_status_filter(args.status)
        if err:
            print(f"错误：{err}", file=sys.stderr)
            return 1
    else:
        # 默认排除已完成，避免 AI 通读历史 done
        statuses = STATUSES - {"done"}

    try:
        tasks = _filter_tasks(
            tasks,
            keyword=args.keyword,
            statuses=statuses,
            today=args.today,
            week=args.week,
            active=args.active,
        )
    except ValueError as e:
        print(f"错误：{e}", file=sys.stderr)
        return 1

    scope = []
    if args.today:
        scope.append("今日DDL")
    elif args.week:
        scope.append("本周DDL")
    if args.active:
        scope.append("active")
    if args.all:
        scope.append("含done")
    elif args.status:
        scope.append(f"status={args.status}")
    else:
        scope.append("排除done")
    label = "，".join(scope) if scope else ""

    print(f"共 {len(tasks)} 个任务" + (f"（{label}）：" if label else "："))
    for t in tasks:
        _print_task_line(t)
    return 0


def get_task(args) -> int:
    _, task = _require_task(args.task_id)
    print(f"任务 {task['id']}")
    print(f"  标题：{task['title']}")
    print(f"  优先级：{task['priority']}    状态：{task['status']}（{_STATUS_CN.get(task['status'], task['status'])}）")
    print(f"  截止：{task.get('ddl') or '无'}")
    print(f"  创建：{task.get('createdAt', '')}")
    print(f"  完成：{task.get('completedAt') or '—'}")
    subs = task.get("subtasks") or []
    print(f"  子任务（{len(subs)} 个）：")
    for s in subs:
        mark = "✓" if s.get("done") else " "
        print(f"    [{mark}] {s.get('id')}  {s.get('title')}")
    note = task.get("note") or ""
    if note:
        if args.full:
            shown = note
            truncated = False
        else:
            limit = args.note_max
            if limit is not None and limit >= 0 and len(note) > limit:
                shown = note[:limit]
                truncated = True
            else:
                shown = note
                truncated = False
        print("  备注：")
        for line in shown.splitlines() or [shown]:
            print(f"    {line}")
        if truncated:
            print(f"    …（已截断，共 {len(note)} 字；全文：cli.py get {task['id']} --full）")
    return 0


def today_view(args) -> int:
    """今日视图：本周目标 + 今日 DDL 任务 + 进行中但非今日 DDL（避免漏掉）。"""
    data = storage.read()
    today = date.today()
    week_start = _week_start()
    week_end = week_start + timedelta(days=6)

    goal = data.get("weeklyGoal")
    print(f"📅 今日视图（{today.isoformat()}）")
    if goal and goal.get("week") == week_start.isoformat():
        print(f"本周目标（{week_start} ~ {week_end}）：{goal.get('text')}")
    else:
        print(f"本周目标：未设置（范围 {week_start} ~ {week_end}）")
    print()

    open_statuses = STATUSES - {"done"}
    today_tasks = _filter_tasks(
        data["tasks"], statuses=open_statuses, today=True
    )
    print(f"今日截止（{len(today_tasks)}，排除 done）：")
    if today_tasks:
        for t in today_tasks:
            _print_task_line(t)
    else:
        print("  （无）")
    print()

    completed = [t for t in data["tasks"] if t.get("status") == "done" and _iso_to_date(t.get("completedAt")) == today]
    print(f"今日已完成（{len(completed)}）：")
    for t in completed:
        _print_task_line(t)
    if not completed:
        print("  （无）")
    print()

    today_ids = {t.get("id") for t in today_tasks}
    doing_else = [
        t for t in data["tasks"]
        if t.get("status") == "doing" and t.get("id") not in today_ids
    ]
    print(f"进行中·非今日DDL（{len(doing_else)}）：")
    if doing_else:
        for t in doing_else:
            _print_task_line(t)
    else:
        print("  （无）")
    return 0


def find_task(args) -> int:
    data = storage.read()
    matches = _find_by_keyword(data["tasks"], args.keyword)
    if not matches:
        print(f"没有标题包含「{args.keyword}」的任务。")
        return 0
    print(f"找到 {len(matches)} 个匹配：")
    for t in matches:
        print(f"  {t['id']}  {t['title']}  ({t['status']})")
    return 0


@storage.serialized
def update_task(args) -> int:
    data, task = _require_task(args.task_id)

    fields = {}
    if args.title is not None:
        fields["title"] = args.title
    if args.priority is not None:
        if args.priority not in PRIORITIES:
            print(f"错误：priority 必须是 {sorted(PRIORITIES)} 之一", file=sys.stderr)
            return 1
        fields["priority"] = args.priority
    if args.status is not None:
        if args.status not in STATUSES:
            print(f"错误：status 必须是 {sorted(STATUSES)} 之一", file=sys.stderr)
            return 1
        fields["status"] = args.status
    if args.clear_ddl:
        fields["ddl"] = None
    elif args.ddl is not None:
        fields["ddl"] = args.ddl
    if args.note is not None:
        fields["note"] = args.note

    # 子任务：追加 / 按标题删除。
    subs = list(task.get("subtasks") or [])
    if args.add_subtask:
        for s in args.add_subtask:
            subs.append({"id": _gen_subtask_id(), "title": s, "done": False})
    if args.rm_subtask:
        before = len(subs)
        subs = [s for s in subs if s.get("title") not in args.rm_subtask]
        if len(subs) == before:
            print(f"警告：子任务中没有标题匹配 {args.rm_subtask}，未删除。", file=sys.stderr)
    if args.add_subtask or args.rm_subtask:
        fields["subtasks"] = subs

    if not fields:
        print("没有提供任何要修改的字段。", file=sys.stderr)
        return 1

    for key, val in fields.items():
        task[key] = val

    # 状态切到 done 记完成时间，切走则清空（与 main.py 约定一致）。
    if "status" in fields:
        if task["status"] == "done":
            task["completedAt"] = task.get("completedAt") or _now()
        else:
            task["completedAt"] = None

    storage.write(data)

    print(f"✅ 已更新任务 {task['id']}：{task['title']}")
    for key in fields:
        val = task.get(key)
        # note 可能很长，只回长度，避免刷屏进 AI 上下文
        if key == "note" and isinstance(val, str) and len(val) > 80:
            print(f"   note → （{len(val)} 字，cli.py get {task['id']} --full 查看）")
        else:
            print(f"   {key} → {val}")
    return 0


@storage.serialized
def delete_task(args) -> int:
    data, task = _require_task(args.task_id)
    data["tasks"] = [t for t in data["tasks"] if t.get("id") != args.task_id]
    storage.write(data)
    print(f"🗑  已删除任务 {args.task_id}：{task['title']}")
    return 0


@storage.serialized
def goal(args) -> int:
    """查看 / 设置 / 清空本周目标。"""
    week_start = _week_start()
    week_end = week_start + timedelta(days=6)

    if args.set is not None:
        data = storage.read()
        data["weeklyGoal"] = {"week": week_start.isoformat(), "text": args.set}
        storage.write(data)
        print(f"✅ 已设置本周目标（{week_start} ~ {week_end}）：{args.set}")
        return 0

    if args.clear:
        data = storage.read()
        data["weeklyGoal"] = None
        storage.write(data)
        print("已清空本周目标。")
        return 0

    data = storage.read()
    goal = data.get("weeklyGoal")
    if not goal or goal.get("week") != week_start.isoformat():
        print("本周还没有设置目标。")
        print(f"  本周范围：{week_start} ~ {week_end}")
        print("  设置：cli.py goal --set \"目标文本\"")
        return 0

    print(f"本周目标（{goal['week']} 起）：{goal['text']}")
    return 0


# ---- 报告 ----
# 报告口径（与 plan-review skill 一致）：已完成 = completedAt 落在区间；
# 进行中/待办 = ddl 落在区间且未完成。
# CLI 只做「数据提供器」：输出任务原料（含备注 note）+ 检查报告缺失清单，
# 金字塔正文由 AI（Claude/Cursor）撰写并落盘到 reports/*.md。

REPORTS_DIR = Path(__file__).resolve().parent / "reports"


def _parse_date(s):
    return date.fromisoformat(s) if s else date.today()


def _day_range(d):
    return d, d


def _week_range(d):
    start = d - timedelta(days=d.weekday())
    return start, start + timedelta(days=6)


def _month_range(d):
    start = d.replace(day=1)
    nxt = d.replace(year=d.year + 1, month=1, day=1) if d.month == 12 else d.replace(month=d.month + 1, day=1)
    return start, nxt - timedelta(days=1)


def _iso_to_date(iso):
    try:
        return datetime.fromisoformat(iso).astimezone().date()
    except (ValueError, TypeError):
        return None


def _in_range(iso, start, end):
    d = _iso_to_date(iso)
    return d is not None and start <= d <= end


def _summarize(tasks, start, end):
    completed = [t for t in tasks if _in_range(t.get("completedAt"), start, end)]
    open_tasks = [t for t in tasks if t.get("status") != "done" and _in_range(t.get("ddl"), start, end)]
    all_tasks = completed + open_tasks
    pri = {"P0": 0, "P1": 0, "P2": 0}
    for t in all_tasks:
        p = t.get("priority")
        if p in pri:
            pri[p] += 1
    return {
        "total": len(all_tasks),
        "completed": len(completed),
        "open": len(open_tasks),
        "priorities": pri,
        "completed_tasks": completed,
        "open_tasks": open_tasks,
    }


def _report_path(kind, d):
    return REPORTS_DIR / f"report-{d.isoformat()}-{kind}.md"


def _print_task(t):
    """输出单个任务原料，含备注 note（问题/解决由 AI 自行提炼）。"""
    subs = t.get("subtasks") or []
    done = sum(1 for s in subs if s.get("done"))
    prog = f"（子任务 {done}/{len(subs)}）" if subs else ""
    print(f"  - [{t.get('priority')}] {t.get('title')}{prog}")
    note = (t.get("note") or "").strip()
    if note:
        lines = note.splitlines()
        for i, ln in enumerate(lines):
            prefix = "    备注：" if i == 0 else "          "
            print(f"{prefix}{ln}")


def record_done(args):
    title = args.title.strip()
    if not title or "\n" in title:
        print("请提供一行任务标题", file=sys.stderr)
        return 1
    task, result = footprints.complete(title, args.note.strip())
    if not task:
        print(result, file=sys.stderr)
        return 1
    print(f"{result} {task['id']}  {task['title']} (done)")
    return 0


def _print_report_data(label, s):
    print(f"📅 {label}")
    print(f"摘要：任务 {s['total']} 个 | 完成 {s['completed']} | 待办 {s['open']} | P0×{s['priorities']['P0']} P1×{s['priorities']['P1']} P2×{s['priorities']['P2']}")
    print()
    print(f"已完成（{s['completed']}）：")
    if s["completed_tasks"]:
        for t in s["completed_tasks"]:
            _print_task(t)
    else:
        print("  （无）")
    print()
    print(f"进行中/待办（{s['open']}）：")
    if s["open_tasks"]:
        for t in s["open_tasks"]:
            _print_task(t)
    else:
        print("  （无）")
    print()
    print("—— 以上为任务原料，请按金字塔法则撰写正文并落盘。 ——")


def report_day(args) -> int:
    d = _parse_date(args.date)
    data = storage.read()
    s = _summarize(data["tasks"], d, d)
    _print_report_data(f"日报告（{d.month}月{d.day}日）", s)
    return 0


def report_week(args) -> int:
    d = _parse_date(args.date)
    start, end = _week_range(d)
    data = storage.read()
    s = _summarize(data["tasks"], start, end)
    _print_report_data(f"周报告（{start.month}月{start.day}日 – {end.month}月{end.day}日）", s)
    return 0


def report_month(args) -> int:
    d = _parse_date(args.date)
    start, end = _month_range(d)
    data = storage.read()
    s = _summarize(data["tasks"], start, end)
    _print_report_data(f"月报告（{start.year}年{start.month}月）", s)
    return 0


def _check_reports(kind, d):
    """检查某周/月范围内，下级报告哪些已生成、哪些缺失。"""
    if kind == "week":
        start, end = _week_range(d)
        print(f"📋 周报检查（{start.month}月{start.day}日 – {end.month}月{end.day}日）：")
        missing = []
        for i in range(7):
            dd = start + timedelta(days=i)
            if _report_path("day", dd).exists():
                print(f"  ✅ {dd.month}月{dd.day}日 日报已生成")
            else:
                print(f"  ❌ {dd.month}月{dd.day}日 日报缺失")
                missing.append(dd)
        wf = _report_path("week", end)
        if wf.exists():
            print(f"  ✅ 周报已生成：{wf.name}")
        else:
            print(f"  ❌ 周报缺失：{wf.name}")
        print(f"\n需补 {len(missing)} 天日报，再汇总周报。" if missing else "\n7 天日报齐全，可直接汇总周报。")
    else:  # month
        start, end = _month_range(d)
        print(f"📋 月报检查（{start.year}年{start.month}月）：")
        missing = []
        cur = _week_range(start)[0]
        while cur <= end:
            we = cur + timedelta(days=6)
            if _report_path("week", we).exists():
                print(f"  ✅ 周报已生成：{cur.month}月{cur.day}日 – {we.month}月{we.day}日")
            else:
                print(f"  ❌ 周报缺失：{cur.month}月{cur.day}日 – {we.month}月{we.day}日")
                missing.append((cur, we))
            cur += timedelta(days=7)
        mf = _report_path("month", end)
        if mf.exists():
            print(f"  ✅ 月报已生成：{mf.name}")
        else:
            print(f"  ❌ 月报缺失：{mf.name}")
        print(f"\n需补 {len(missing)} 周周报，再汇总月报。" if missing else "\n各周周报齐全，可直接汇总月报。")


def report_check_week(args) -> int:
    _check_reports("week", _parse_date(args.date))
    return 0


def report_check_month(args) -> int:
    _check_reports("month", _parse_date(args.date))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="cli.py",
        description="plan-tool 本地 CLI，直接读写 data.json",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    done = sub.add_parser("done", help="记录今天完成的任务，同名时复用已有任务")
    done.add_argument("title", help="动词和成果，例如「优化 plan-tool 前端界面」")
    done.add_argument("-n", "--note", default="", help="简短的成果说明")
    done.set_defaults(func=record_done)

    a = sub.add_parser("add", help="新增任务")
    a.add_argument("title", help="任务名称")
    a.add_argument("--priority", "-p", default="P1", choices=sorted(PRIORITIES), help="优先级，默认 P1")
    a.add_argument("--status", "-s", default="todo", choices=sorted(STATUSES), help="状态，默认 todo")
    a.add_argument("--ddl", "-d", default=None, help="截止时间，如 2026-09-03 或 2026-09-03T10:00:00")
    a.add_argument("--note", "-n", default="", help="备注，支持 Markdown")
    a.add_argument("--subtask", "-t", action="append", default=[], help="子任务标题，可重复传入")
    a.set_defaults(func=add_task)

    l = sub.add_parser("list", help="列出任务（默认排除 done；可按今日/本周 DDL、status 过滤）")
    l.add_argument("--keyword", "-k", default=None, help="标题关键词过滤")
    l.add_argument("--today", action="store_true", help="只看 DDL 落在今天的任务")
    l.add_argument("--week", action="store_true", help="只看 DDL 落在本周（周一至周日）的任务")
    l.add_argument(
        "--status",
        default=None,
        help="按状态过滤，逗号分隔，如 todo,doing；与 --all 互斥",
    )
    l.add_argument("--all", action="store_true", help="包含已完成；默认排除 done")
    l.add_argument(
        "--active",
        action="store_true",
        help="未完成且（无 DDL 或 DDL 不早于 30 天前）",
    )
    l.set_defaults(func=list_tasks)

    g = sub.add_parser("get", help="按 id 查看单个任务详情")
    g.add_argument("task_id", help="任务 id，如 t-bju1")
    g.add_argument(
        "--note-max",
        type=int,
        default=400,
        help="备注最大输出字数，默认 400；--full 时忽略",
    )
    g.add_argument("--full", action="store_true", help="输出完整备注，不截断")
    g.set_defaults(func=get_task)

    td = sub.add_parser("today", help="今日视图：本周目标 + 今日 DDL + 进行中非今日")
    td.set_defaults(func=today_view)

    f = sub.add_parser("find", help="按标题关键词搜索，返回候选 id")
    f.add_argument("keyword", help="标题关键词")
    f.set_defaults(func=find_task)

    u = sub.add_parser("update", help="按 id 修改任务（只改传入的字段）")
    u.add_argument("task_id", help="任务 id，如 t-bju1")
    u.add_argument("--title", default=None, help="新标题")
    u.add_argument("--priority", "-p", default=None, choices=sorted(PRIORITIES), help="新优先级")
    u.add_argument("--status", "-s", default=None, choices=sorted(STATUSES), help="新状态")
    u.add_argument("--ddl", "-d", default=None, help="新截止时间")
    u.add_argument("--clear-ddl", action="store_true", help="清除截止时间")
    u.add_argument("--note", "-n", default=None, help="新备注（传空字符串 --note \"\" 可清空）")
    u.add_argument("--add-subtask", action="append", default=[], help="追加子任务，可重复传入")
    u.add_argument("--rm-subtask", action="append", default=[], help="按标题删除子任务，可重复传入")
    u.set_defaults(func=update_task)

    d = sub.add_parser("delete", help="按 id 删除任务")
    d.add_argument("task_id", help="任务 id，如 t-bju1")
    d.set_defaults(func=delete_task)

    g = sub.add_parser("goal", help="查看/设置/清空本周目标")
    g.add_argument("--set", "-s", default=None, help="设置本周目标文本")
    g.add_argument("--clear", action="store_true", help="清空本周目标")
    g.set_defaults(func=goal)

    r = sub.add_parser("report", help="报告数据提供器（输出任务原料，正文由 AI 写）")
    rs = r.add_subparsers(dest="kind", required=True)
    rd = rs.add_parser("day", help="输出某天任务原料（含备注）")
    rd.add_argument("date", nargs="?", default=None, help="日期 YYYY-MM-DD，默认今天")
    rd.set_defaults(func=report_day)
    rw = rs.add_parser("week", help="输出某周任务汇总（含备注）")
    rw.add_argument("date", nargs="?", default=None, help="日期 YYYY-MM-DD，默认今天所在周")
    rw.set_defaults(func=report_week)
    rm = rs.add_parser("month", help="输出某月任务汇总（含备注）")
    rm.add_argument("date", nargs="?", default=None, help="日期 YYYY-MM-DD，默认今天所在月")
    rm.set_defaults(func=report_month)

    rc = rs.add_parser("check", help="检查下级报告缺失清单")
    rcs = rc.add_subparsers(dest="check_type", required=True)
    rcw = rcs.add_parser("week", help="检查某周每天日报是否生成")
    rcw.add_argument("date", nargs="?", default=None, help="日期 YYYY-MM-DD，默认今天所在周")
    rcw.set_defaults(func=report_check_week)
    rcm = rcs.add_parser("month", help="检查某月每周周报是否生成")
    rcm.add_argument("date", nargs="?", default=None, help="日期 YYYY-MM-DD，默认今天所在月")
    rcm.set_defaults(func=report_check_month)

    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
