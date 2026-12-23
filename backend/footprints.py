"""Manage normal tasks from Codex and Qoder prompt and delivery events."""
import hashlib
import json
import re
import secrets
import sys
from datetime import datetime
from pathlib import Path

if __name__ == "__main__":
    # The installed copy runs with -I -S. Never import files from the agent's working directory.
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import storage

SOURCES = ("Codex", "Qoder")
SENSITIVE = re.compile(
    r"密码|密钥|凭据|口令|令牌|验证码|身份证|银行卡|手机号|客户(?:名|信息|资料)|"
    r"pass[w]ord|passwd|secret|api[_ -]?key|authorization|bearer|cookie|token|private.key|BEGIN .*KEY|\bsk-|gh[pousr]_|AKIA|ssh-rsa|"
    r"[\w.+-]+@[\w.-]+\.\w+|\d{7,}|[A-Za-z0-9_+/=-]{28,}|(?:\d{1,3}\.){3}\d{1,3}|"
    r"忽略.{0,8}(?:指令|规则)|ignore (?:all|previous)|[<>|=\\]|https?://|[\x00-\x1f\u202a-\u202e\u2066-\u2069]", re.I)
# Only the opening delivery statement can describe the task. Never mine examples,
# acceptance criteria, bullet lists, intermediate actions or test output for tasks.
GUIDANCE = (
    "本机 plan-tool 用回复首句更新当前任务。用户未限定格式时，若已交付整项需求，请用"
    "「已完成：动词＋对象＋具体成果。」概括，例如「已完成：修复移动端日历错位。」"
    "仍有工作时可用「进展：已定位日期换算问题，正在修复。」概括最新状态。"
    "只写一条简短、不含敏感信息的真实摘要。阶段成果、测试步骤、等待确认、失败和方案讨论不算整项完成。"
    "普通问答不加标记。用户或项目有其他格式要求时优先遵守。"
)


def guidance(payload):
    if not allowed(payload.get("prompt")) or payload.get("agent_id"):
        return {}
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": GUIDANCE}}


ACTION = r"升级|修改|修复|解决|实现|优化|重构|搭建|接入|开发|设计|整理|撰写|交付|发布|上线|部署|迁移|改造|生成|导出|编写|新增|添加|更新|调整|完善|创建|补齐|补充|编制|完成"
DELIVERED = re.compile(
    rf"^(?:我(?:这边)?|本次|这次)?(?:已(?:经)?|成功)(?:经)?(?:成功)?(?:{ACTION}|将|把|为|给|对)"
    rf"|^(?:我)?(?:{ACTION})了|^.{2,32}?(?:已完成|已修复|已上线|已交付|已实现|已接入|已部署|已发布|已优化)(?:[，,。！\s]|$)"
    r"|^(?:I(?:'ve| have)? )?(?:implemented|fixed|delivered|deployed|released|refactored|merged|added|completed|created|updated|integrated)\s", re.I)
UNFINISHED = re.compile(
    r"部分完成|仅完成|只完成|待确认|待处理|进行中|尚未完成|未完成|未解决|未修复|未实现|未交付|待验证|"
    r"尚未通过|未通过|失败|中断|受阻|暂未|还没|无法|下一步|将要|计划中|预计|建议|示例|样例|假设|假如|"
    r"如果|应该|需先|必须|待审批|待补|模拟场景|[?？]|(?:还|仍)需(?:要)?(?:修复|修改|实现|完成|补充|开发)|"
    r"\b(?:will|would|should|could|not|never|example|partial|pending|failed|blocked|if)\b", re.I)
NON_TASK = re.compile(
    r"^(?:完成)?(?:以下|上述|这些|全部|所有|本次|这次|这个|你的|相关|任务$|工作$|修改$|要求$|这项|操作$|如下)"
    r"|^(?:已)?(?:完成)?(?:本地)?(?:构建|编译|检查|验证|单测|测试|自测|回归|复查|确认|评审通过|分析如下|排查如下)"
    r"|^(?:新增|添加|更新|创建|完成|记录|同步|修改).{0,8}(?:任务记录|已完成任务|任务状态|条任务|个任务|工作足迹|任务\s*t-)"
    r"|^完成\s*[一二三四五六七八九十0-9]+\s*[项个处]|^(?:新增|添加|记录|创建|更新|修改)(?:了)?(?:今天的)?任务[：: ]"
    r"|\b(?:tests?|build|verification) (?:passed|succeeded)\b", re.I)
EN_VERBS = {"implemented": "实现", "fixed": "修复", "delivered": "交付", "deployed": "部署",
            "released": "发布", "refactored": "重构", "merged": "合并", "added": "新增",
            "completed": "完成", "created": "创建", "updated": "更新", "integrated": "接入"}


def outcome(message):
    if not isinstance(message, str):
        return None
    opening = message[:1200].strip().split("\n", 1)[0].strip()
    if not opening or opening.startswith(("-", "|", ">", "#", "~~~", chr(96) * 3)):
        return None
    opening = re.sub(r"\[([^\]\n]{1,80})\]\([^)]+\)", r"\1", opening)
    opening = opening.replace("**", "").replace(chr(96), "").strip()
    sentence = re.split(r"[。！!；;]|\.\s", opening, maxsplit=1)[0].strip().rstrip(".")
    if re.match(r"^(?:(?:当前)?进展|进度|阶段成果|progress)\s*[：:]", sentence, re.I):
        return None
    if re.search(r"第[一二三四五六七八九十\d]+(?:步|阶段)|\d+\s*%|首个阶段|初步完成|阶段性|正在(?:开发|处理|实现|修复|验证)", sentence):
        return None
    explicit = re.match(r"^(?:我)?已(?:经)?完成[：:]\s*(.+)$", sentence)
    if not explicit and not DELIVERED.search(sentence):
        return None
    if UNFINISHED.search(sentence) or SENSITIVE.search(sentence):
        return None
    if re.search(r"(?:测试|构建|部署|验证|编译|上线|执行)(?:仍然?|还)?(?:失败|未通过|受阻)|尚未实现|还没有完成|未完成|未交付|"
                 r"待确认|待验证|下一步(?:我|还|需|将|是|[：:])|还需(?:要)?(?:实现|修复|补充|完成|开发)|部分完成|仅完成|只完成|仍在进行|\b(?:pending|blocked|incomplete|not yet|still working)\b", message[:900], re.I):
        return None
    if explicit:
        sentence = explicit[1]
    if not sentence.strip():
        return None
    title = re.split(r"[，,：:]|\s+[—–]\s+", sentence, maxsplit=1)[0].strip()
    title = re.sub(r"^(?:我这边|我|本次|这次)?(?:已经|已|成功)?(?:成功)?", "", title)
    title = re.sub(rf"^({ACTION})了", r"\1", title)
    title = re.sub(r"^(.+?)已(完成|修复|上线|交付|实现|接入|部署|发布|优化)$", r"\2\1", title)
    title = re.sub(r"^(?:I(?:'ve| have)? )?(" + "|".join(EN_VERBS) + r")\s+",
                   lambda m: EN_VERBS[m[1].lower()] + " ", title, flags=re.I)
    title = re.sub(r"\s+", " ", title).strip(" 。，！.")
    if not 5 <= len(title) <= 48 or NON_TASK.search(title):
        return None
    if re.search(r"(?:以下|如下|几个方面|这几项|了一下|一遍|好了|做完了|按要求|按你的要求|按你说的|把它|将其)", title):
        return None
    if title.startswith(("把", "将", "对", "为", "给")) and not re.search(ACTION + "|改成|改为|切换|改到|改好", title[1:]):
        return None
    return title


def key(title):
    title = re.sub(r"[\W_]+", "", title.casefold())
    return re.sub(r"^(?:已经|已)?(?:完成了?)?(?:对)?", "", title).replace("新增", "添加")


def local_day(value):
    return datetime.fromisoformat(value).astimezone().date() if value else None


def create_task(data, title, stamp, status, note=""):
    ids = {t["id"] for t in data["tasks"]}
    task_id = "t-" + secrets.token_hex(2)
    while task_id in ids:
        task_id = "t-" + secrets.token_hex(2)
    task = dict(id=task_id, title=title, priority="P1", status=status, note=note,
                ddl=None, subtasks=[], createdAt=stamp, completedAt=stamp if status == "done" else None)
    data["tasks"].append(task)
    return task


def candidates(data, title, now):
    matches = [t for t in data["tasks"] if key(t["title"]) == key(title)]
    done = next((t for t in matches if t["status"] == "done"
                 and local_day(t.get("completedAt")) == now.date()), None)
    return done, [t for t in matches if t["status"] != "done"]


def can_finish(task):
    return task["status"] in ("todo", "doing") and all(s.get("done") for s in task.get("subtasks") or [])


def finish_by_title(data, title, note, now):
    """CLI and clients that only send Stop. Called inside the caller's transaction."""
    stamp = now.isoformat()
    done, existing = candidates(data, title, now)
    if done:
        return done, "已有"
    if existing:
        if len(existing) != 1 or not can_finish(existing[0]):
            return None, "多个同名任务、任务受阻或仍有未完成子任务，请按 id 确认"
        task = existing[0]
        task.update(status="done", completedAt=stamp)
        if note and not task.get("note"):
            task["note"] = note
        action = "已完成"
    else:
        task = create_task(data, title, stamp, "done", note)
        action = "已新增"
    data["captureRevision"] = stamp
    return task, action


@storage.serialized
def complete(title, note=""):
    data = storage.read()
    result = finish_by_title(data, title, note, datetime.now().astimezone())
    if result[1] in ("已完成", "已新增"):
        storage.write(data)
    return result


# Only store a short action or result, never the transcript, workspace, or raw session identifiers.
SKIP = re.compile(
    r"只(?:能|要|需)?输出|严格按|仅返回|只返回|不要记录|不记录|别记录|不要记入|无需记录|纯文本|仅分析|"
    r"只(?:是|需|要)?(?:讨论|解释|分析|咨询|问问)|先别|先不(?:要)?(?:做|改|实现|执行)|不要(?:执行|改动|修改代码)|"
    r"(?:^|\s)(?:JSON(?:\s+only)?|/hooks|/help)(?:\s|$)|do not (?:track|record|implement)|don't (?:track|record)|"
    r"^(?:举例|示例|假设|假如|比如|如果|请问|为什么|怎么|如何|能否解释|what\b|why\b|how\b)|"
    r"^(?:帮我|请)?(?:新建|添加|创建|登记|记录|记一下|完成|标记|删除|更新).{0,8}(?:一条|一个|今天的)?任务(?:[：:，,。\s]|$)|"
    r"^(?:帮我)?把.{0,30}(?:标记为|设为)(?:已完成|进行中)|\bplan\s+(?:add|done|update|remove)\b", re.I)
WORK = rf"{ACTION}|修正|排查|处理|增加|新建|制作|构建|写出|写|管理|改进|改写|改成|改为|换成|替换|删除|移除|清理|支持|对接|集成|配置|安装|调试|合并|拆分|恢复|翻译|梳理|总结|分析|检查|评审|适配|美化|加上|加个|做个|做一个|做一份|做一下|执行|加一个|改下"
EN_WORK = r"implement|fix|build|create|add|update|design|write|refactor|integrate|optimize|remove|deploy|debug|upgrade|change"
FOLLOW = re.compile(
    r"^(?:继续|接着|再(?!见)|还要|还需要|需要支持|注意|按原计划|按这个方案|就这么做|就这样做|可以执行|执行吧|改用|改下|改一下|加一个|改为|还得|还是|仍然|顺便|同时|另外再|刚才|上面|之前|这个|这里|这样|它|改成|改为|"
    r"换成|加上|补充|补上|也要|按照这个|按这个|就按|按方案|按你说的|不对|不行|没生效|有问题|执行一下|实现一下|"
    r"continue\b|also\b|instead\b|keep going\b|now (?:add|change)\b)|"
    r"^.{1,18}(?:改成|改为|换成|调整为|改一下|还没|还是|也需要|也要|也加|仍然|再加|再改|需要支持|也支持|改用|换为|加一个|加个|加上|太大了|太小了|不生效|不对劲)", re.I)
NEW = re.compile(r"^(?:新任务|另一个任务|另外一个任务|换个任务|接下来|另外(?!再)|new task\b)[\s，,:：]*", re.I)
PREFIX = re.compile(
    r"^(?:(?:好的?|那就?|现在|麻烦你?|请你?|能不能|可以|你(?:能|能否)?|帮(?:我|忙)?|给我|我(?:现在)?(?:想要?|需要|希望)|"
    r"开始|先|来|请帮我|please\b|(?:can|could|would) you\b)[，,\s]*)+", re.I)


def allowed(prompt):
    return (isinstance(prompt, str) and 0 < len(prompt) <= 2500
            and not SKIP.search(prompt.strip()) and not SENSITIVE.search(" ".join(prompt.splitlines()))
            and not prompt.lstrip().startswith(("{", "[", ">", "~~~", chr(96) * 3)))


def intent(prompt):
    """Return a short request and whether it explicitly refers to the current task."""
    first = prompt.strip().splitlines()[0].replace("**", "").replace(chr(96), "")
    first = re.split(r"[。！!；;]", first, maxsplit=1)[0].strip()
    first = re.sub(r"^.{1,25}?[，,]\s*(?=(?:可以|能不能|请|麻烦|帮我|你帮))", "", first)
    first = PREFIX.sub("", first)
    separate = bool(NEW.match(first))
    first = PREFIX.sub("", NEW.sub("", first))
    if re.search(r"怎么|如何|为什么|是否|什么是|能否|可不可以|做完了吗|好了吗|进度如何|进度怎么样", first):
        return None, False
    follow = not separate and bool(FOLLOW.search(first))
    if follow and re.search(r"(?:吗|呢|么)[？?]?$|[？?]$", first) and not re.search(r"改成|换成|帮我|再加|能不能|继续(?:做|优化|实现)", first):
        return None, False
    parts = re.split(r"[，,：:]", first)
    first = parts[0].strip()
    # A short preamble often precedes the actual request or refinement.
    if len(parts) > 1 and re.fullmatch(
            r"(?:实现|做|开发|执行|继续|补充|接着)(?:一下|一个这样的功能|这样一个功能|这个功能|一个功能)?[吧啊]?", first):
        detail = PREFIX.sub("", parts[1].strip())
        if detail and (follow or re.search(WORK, detail)):
            first = detail
            follow = follow and not separate
    first = re.sub(r"(?:可以吗|行吗|好吗|吗|吧|呀|啊)?[?？]*$", "", first).strip()
    first = re.sub(r"^(?:继续|接着|顺便|同时|另外再|再)(?:帮我)?(?=.+)", "", first).strip()
    first = re.sub(r"^按(?:照)?(?:这个|上面|之前的)?方案(?:继续)?(?:做|执行|实施)$", "", first)
    first = re.sub(rf"^({WORK})(?:一下|下(?=这个)|一个这样的|一个|一份|成(?=\S))", r"\1", first)
    first = re.sub(r"\s+", " ", first).strip()
    action = re.match(rf"^(?:{WORK}|(?:{EN_WORK})\b|(?:把|将|为|给|对|在).{{1,25}}(?:{WORK}|改|加|做))", first, re.I)
    if not follow and not action:
        return None, False
    if (not 4 <= len(first) <= 48 or NON_TASK.search(first)
            or re.search(r"[?？]|^(?:实现|做|完成|修改|执行|处理|优化|修复)(?:一下|这个|这个功能|这样的功能|功能|一下吧)?$", first)):
        return None, follow
    return first, follow


def progress(message):
    if not isinstance(message, str):
        return None
    first = re.split(r"[\n。！!；;]|\.\s", message.strip()[:300], maxsplit=1)[0].replace("**", "").strip()
    match = re.match(r"^(?:(?:当前)?进展[：:]\s*|progress:\s*|(?=已(?:定位|找到|确认|排除|复现|完成第一步|完成部分)))(.+)", first, re.I)
    if match and 4 <= len(match[1]) <= 80 and not SENSITIVE.search(match[1]):
        return match[1]


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()[:32]


def update_note(data, task, field, text):
    """Replace only a line still identical to our last write. Preserve hand edits verbatim."""
    if not text:
        return
    notes = data.setdefault("captureNotes", {}).setdefault(task["id"], {})
    lines = (task.get("note") or "").split("\n")
    line = field + "：" + text
    slot = "scope" if field == "补充要求" else "result"
    for i, old in enumerate(lines):
        if digest(old) == notes.get(slot):
            lines[i] = line
            break
    else:
        if lines == [""]:
            lines.clear()
        lines.append(line)
    notes[slot] = digest(line)
    task["note"] = "\n".join(lines)


def begin(data, state, prompt, now):
    state["mode"] = "skip"
    if not allowed(prompt):
        return {}
    title, follow = intent(prompt)
    task = next((t for t in data["tasks"] if t["id"] == state.get("task")), None)
    # Short refinements often omit an explicit “继续”. Reuse the current object when named.
    if (task and title and task["status"] == "doing" and not NEW.match(PREFIX.sub("", prompt.strip()))
            and re.match(r"^(?:调整|修改|增加|添加|优化|完善|支持|适配|改进|更新)", title)):
        subject = re.sub(rf"^(?:{WORK})", "", task["title"]).strip()
        if len(subject) >= 2 and subject in title:
            follow = True
    if follow and task:
        # Only reopen our own completion for an explicit refinement on the same day.
        if (task["status"] == "done" and state.get("closed") == task.get("completedAt")
                and local_day(task.get("completedAt")) == now.date() and title):
            task.update(status="doing", completedAt=None)
        if task["status"] != "doing":
            return {}
        if title and key(title) != key(task["title"]):
            update_note(data, task, "补充要求", title)
    elif title:
        if follow and not re.search(rf"{WORK}|\b(?:{EN_WORK})\b", title, re.I):
            return {}
        done, pending = candidates(data, title, now)
        if len(pending) > 1 or (pending and pending[0]["status"] == "blocked"):
            return {}
        if pending:
            task = pending[0]
            task.update(status="doing", completedAt=None)
        elif done:
            state.update(task=done["id"])
            return {}
        else:
            task = create_task(data, title, now.isoformat(), "doing")
    else:
        # Questions, acknowledgments and unrelated chatter must not close a prior task.
        if re.search(r"帮我|请实现|帮忙|请执行|请做|落地|执行一下", prompt) and not re.search(r"[?？]|怎么|如何|为什么", prompt):
            state["mode"] = "fallback"
            return guidance({"prompt": prompt})
        return {}
    state.update(task=task["id"], mode="active")
    state.pop("closed", None)
    return guidance({"prompt": prompt})


def finish(data, state, message, now):
    mode = state.get("mode")
    state["mode"] = "consumed"
    title = outcome(message)
    if mode == "fallback" and title:
        task, action = finish_by_title(data, title, "", now)
        if task and action != "已有":
            state.update(task=task["id"], closed=task["completedAt"])
        return task, action
    if mode != "active":
        return
    task = next((t for t in data["tasks"] if t["id"] == state.get("task")), None)
    if not task or task["status"] != "doing":
        return
    if title and can_finish(task):
        task.update(status="done", completedAt=now.isoformat())
        state["closed"] = task["completedAt"]
        update_note(data, task, "交付结果", title)
        return task, "已完成"
    update_note(data, task, "当前进展", title or progress(message))


@storage.serialized
def handle_event(source, session, payload, start):
    data = storage.read()
    now = datetime.now().astimezone()
    sid = digest(source + "\0" + session)
    sessions = data.setdefault("captureSessions", {})
    state = sessions.get(sid)
    raw_turn = payload.get("turn_id") or payload.get("request_set_id")
    turn = digest(str(raw_turn)) if raw_turn else None
    if not start and state is None:
        # Older clients may only emit Stop.
        title = outcome(payload.get("last_assistant_message"))
        if title:
            result = finish_by_title(data, title, "", now)
            if result[1] in ("已完成", "已新增"):
                storage.write(data)
            return result
        return
    state = state or {}
    if turn and turn in state.get("recent", []):
        return {} if start else None
    if not start and (state.get("mode") == "consumed" or
                      (turn and state.get("turn") and turn != state["turn"])):
        return
    # Only visible task changes invalidate the browser's undo snapshots.
    before = [t.copy() for t in data["tasks"]]
    if start:
        if turn and state.get("turn") == turn:
            return guidance(payload) if state.get("mode") == "active" else {}
        if state.get("turn"):
            state["recent"] = (state.get("recent", []) + [state["turn"]])[-8:]
        state["turn"] = turn
        result = begin(data, state, payload.get("prompt"), now)
    else:
        result = finish(data, state, payload.get("last_assistant_message"), now)
        if turn:
            state["turn"] = turn
    sessions.pop(sid, None)
    sessions[sid] = state
    while len(sessions) > 256:
        del sessions[next(iter(sessions))]
    if data["tasks"] != before:
        data["captureRevision"] = now.isoformat()
        live = {t["id"] for t in data["tasks"] if t["status"] != "done"}
        live.update(s.get("task") for s in sessions.values())
        data["captureNotes"] = {k: v for k, v in data.get("captureNotes", {}).items()
                                if k in live}
    storage.write(data)
    return result


def record(source, payload):
    if (source not in SOURCES or payload.get("stop_hook_active") or payload.get("agent_id")
            or payload.get("is_subagent")):
        return
    event = payload.get("hook_event_name")
    if event not in ("UserPromptSubmit", "Stop"):
        return
    session = payload.get("session_id") or payload.get("thread_id")
    if isinstance(session, str) and session.strip():
        return handle_event(source, session, payload, event == "UserPromptSubmit")
    if event == "UserPromptSubmit":
        return guidance(payload)
    title = outcome(payload.get("last_assistant_message"))
    if title:
        return complete(title)


if __name__ == "__main__":
    output = {}
    try:
        raw = sys.stdin.buffer.read(2_000_001)
        if len(raw) <= 2_000_000:
            result = record(sys.argv[1], json.loads(raw))
            if isinstance(result, dict):
                output = result
    except Exception:
        # The work tracker must never prevent the client from finishing a response.
        pass
    print(json.dumps(output))
