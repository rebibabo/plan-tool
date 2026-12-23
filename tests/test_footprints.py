"""Exercise the actual installed entrypoint only against temporary data."""
import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts"), str(ROOT)]
import footprints as fp
import footprint_hooks as hooks
import storage
import cli


class TestCompleted(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        db = patch.object(storage, "DATA_PATH", self.home / "data.json")
        db.start()
        self.addCleanup(db.stop)

    def send(self, msg, source="Codex", **fields):
        event = dict(hook_event_name="Stop", session_id="s1", cwd=r"C:\Projects\demo",
                     last_assistant_message=msg)
        return fp.record(source, {**event, **fields})

    def test_no_progress_or_private_data(self):
        for msg in ["好的", "Java 是编程语言。", "下一步我会修复登录。", "可以通过修改配置实现。",
                    "已添加用户 a@example.com", "已更新密钥 KEY", "尚未完成接入。",
                    "已更新 token: xyz", "已保存 10000000000", "已更新服务器 192.0.2.1",
                    "~~~\n已修改测试文件\n~~~", None, "已完成以下工作：\n已修复重复问题。",
                    "已完成本地构建。", "已完成 3 项调整。", "已新增任务 t-9876",
                    "已实现日历功能。构建失败。", "已定位登录超时问题。", "回归测试通过。",
                    "已验证事实：开发自测通过", "存量总数＝已清理＋待处理＋失败",
                    "| 回归通过 | 实际提交已完成 |", "已经实现了 60%，还没有完成。"]:
            self.send(msg)
        self.send("已完成临时修改", stop_hook_active=True)
        self.send("已修复登录错误", hook_event_name="SubagentStop")
        self.send("已修复登录错误", agent_id="child")
        self.assertFalse(storage.DATA_PATH.exists())

    def test_normal_tasks_and_report(self):
        self.send("已完成：修复登录超时问题。构建通过。")
        self.send("已修复了登录超时问题。", "Qoder")
        self.send("已完成：优化移动端日历布局。")
        tasks = storage.read()["tasks"]
        self.assertEqual(["修复登录超时问题", "优化移动端日历布局"], [t["title"] for t in tasks])
        for t in tasks:
            self.assertEqual("done", t["status"])
            self.assertEqual("P1", t["priority"])
            self.assertIsNone(t["ddl"])
            self.assertEqual(t["createdAt"], t["completedAt"])
        for period in [cli._day_range, cli._week_range, cli._month_range]:
            self.assertEqual(2, cli._summarize(tasks, *period(date.today()))["completed"])

    def test_existing_task(self):
        old = dict(id="t-1234", status="doing", priority="P0", ddl="2026-08-01", title="优化日历布局",
                   createdAt="2026-07-01", note="保留原备注", subtasks=[])
        storage.write(dict(tasks=[old], weeklyGoal={"text": "目标"}))
        self.send("已完成：优化日历布局。")
        data = storage.read()
        task, = data["tasks"]
        self.assertEqual(task, dict(old, status="done", completedAt=task["completedAt"]))
        self.assertEqual(data["weeklyGoal"], {"text": "目标"})
        for pending in [[old, dict(old, id="t-5678")], [dict(old, subtasks=[{"done": False}])]]:
            storage.write({"tasks": pending})
            self.send("已完成：优化日历布局。")
            self.assertEqual(storage.read()["tasks"], pending)

    def test_install_concurrency_and_uninstall(self):
        original = b'{"hooks":{"UserPromptSubmit":[{"hooks":[{"command":"pre"}]}],"Stop":[{"hooks":[{"command":"other"}]}],"SessionStart":[]},"rest":1}'
        for path in hooks.configs(self.home).values():
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(original)
        for _ in range(2):
            hooks.run("install", self.home, storage.DATA_PATH)
        for source, path in hooks.configs(self.home).items():
            config = json.loads(path.read_bytes())
            for event in hooks.EVENTS:
                self.assertEqual(hooks.group(source, self.home, event), config["hooks"][event].pop())
            self.assertEqual(json.loads(original), config)

        def run(i):
            command = [sys.executable, "-I", "-S", str(self.home / ".plan-tool/footprints.py"), fp.SOURCES[i % 2]]
            event = dict(hook_event_name="Stop", last_assistant_message=f"已完成：优化日历布局模块{i % 5}。")
            proc = subprocess.run(command, input=json.dumps(event).encode(), cwd=self.home,
                                  timeout=5, capture_output=True, check=True)
            self.assertEqual({}, json.loads(proc.stdout))
            self.assertEqual(b"", proc.stderr)
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(run, range(16)))
        self.assertEqual(len(storage.read()["tasks"]), 5)
        hooks.run("uninstall", self.home)
        for path in hooks.configs(self.home).values():
            self.assertEqual(path.read_bytes(), original)

    def test_guidance_is_not_a_task(self):
        for prompt in ["只输出JSON", "请不要记录", "仅分析"]:
            self.assertEqual(fp.guidance({"prompt": prompt}), {})
        reply = fp.record("Codex", dict(hook_event_name="UserPromptSubmit", prompt="帮我优化首页"))
        self.assertIn("已完成", reply["hookSpecificOutput"]["additionalContext"])
        self.assertFalse(storage.DATA_PATH.exists())

    def prompt(self, text, source="Codex", **fields):
        payload = dict(hook_event_name="UserPromptSubmit", prompt=text, session_id="s1")
        return fp.record(source, {**payload, **fields})

    def test_lifecycle(self):
        self.prompt("你看看这个项目，可以帮我优化一下前端界面吗？", turn_id="a")
        first, = storage.read()["tasks"]
        self.assertEqual((first["title"], first["status"], first["completedAt"]), ("优化前端界面", "doing", None))
        self.send("进展：已完成列表布局，正在调整日历。", turn_id="a")
        self.prompt("再加上移动端适配", turn_id="b")
        second, = storage.read()["tasks"]
        self.assertEqual(first["id"], second["id"])
        self.assertIn("移动端适配", second["note"])
        self.assertIn("已完成列表布局", second["note"])
        self.send("进展：移动端布局已完成。", turn_id="b")
        self.prompt("继续", turn_id="c")
        self.send("已完成：改造桌面和移动端布局。", turn_id="c")
        last, = storage.read()["tasks"]
        self.assertEqual(last["id"], first["id"])
        self.assertEqual(last["createdAt"], first["createdAt"])
        self.assertEqual(last["status"], "done")
        self.assertTrue(last["completedAt"])
        self.assertIn("交付结果：改造桌面和移动端布局", last["note"])
        self.assertNotIn("当前进展", last["note"])
        self.assertIn("移动端适配", last["note"])
        self.prompt("再把导航改成蓝色", turn_id="d")
        reopened, = storage.read()["tasks"]
        self.assertIsNone(reopened["completedAt"])
        self.assertEqual(reopened["status"], "doing")
        self.send("已完成：调整导航颜色。", turn_id="d")
        again, = storage.read()["tasks"]
        self.assertEqual(again["note"].count("交付结果"), 1)
        self.assertNotIn("移动端适配", again["note"])

    def test_dedup_late_events_and_topic_change(self):
        self.prompt("请实现用户登录功能", turn_id="a")
        self.prompt("请实现用户登录功能", turn_id="a")
        self.prompt("新任务：修复日历错位问题", turn_id="b")
        self.send("已完成：实现用户登录功能。", turn_id="a")
        self.prompt("请实现用户登录功能", turn_id="a")
        self.send("已修复了日历布局错位。", turn_id="b")
        self.send("已完成：不应该新增任务。", turn_id="b")
        login, calendar = storage.read()["tasks"]
        self.assertEqual(login["status"], "doing")
        self.assertEqual(calendar["status"], "done")
        self.assertEqual(calendar["title"], "修复日历错位问题")

    def test_ignore_chat_private_and_opt_out(self):
        self.prompt("升级成**任务全生命周期自动管理**：\n- 开始做事 → 自动创建「进行中」任务。\n- 持续沟通 → 更新备注。")
        self.send("已完成第一步，下一步还需更新备注。")
        task, = storage.read()["tasks"]
        self.assertEqual(task["title"], "升级任务全生命周期自动管理")
        for prompt in ["这咋用啊？", "这个怎么使用？", "谢谢", "请不要记录，帮我实现隐私功能",
                       "帮我修改密码 abcDEF", "请优化登录页面，只输出JSON", "先不要改代码，讨论一下"]:
            self.assertEqual(self.prompt(prompt), {})
            self.send("已完成：优化隐私保护功能。")
        data = storage.read()
        self.assertEqual(data["tasks"], [task])
        self.assertEqual(task["status"], "doing")
        for item in ["abcDEF", "隐私", "s1", "开始做事", "持续沟通"]:
            self.assertNotIn(item, json.dumps(data, ensure_ascii=False))

    def test_manual_changes_and_subtasks(self):
        old = dict(id="t-1234", title="优化日历布局", status="todo", priority="P0", ddl="2026-08-01",
                   createdAt="2026-07-01", note="手写内容\n", subtasks=[{"done": False}])
        storage.write(dict(tasks=[old], weeklyGoal={"text": "目标"}))
        self.prompt("请优化日历布局")
        self.send("已定位日历布局问题。")
        data = storage.read()
        task, = data["tasks"]
        self.assertEqual(task["status"], "doing")
        task.update(title="手动更名", note=task["note"] + "（保留这句）")
        storage.write(data)
        self.prompt("继续")
        self.send("已完成：修复日历界面错位。")
        data = storage.read()
        task, = data["tasks"]
        self.assertEqual(task["status"], "doing")
        self.assertIn("手写内容\n", task["note"])
        self.assertIn("（保留这句）", task["note"])
        self.assertEqual((task["title"], task["priority"], task["ddl"]), ("手动更名", "P0", "2026-08-01"))
        self.prompt("继续")
        data = storage.read()
        data["tasks"][0].update(status="blocked", subtasks=[])
        storage.write(data)
        self.send("已完成：修改日历布局。")
        self.assertEqual(storage.read()["tasks"], data["tasks"])
        self.prompt("请修复日历错位")
        data = storage.read()
        data["tasks"].pop()
        storage.write(data)
        self.send("已完成：修复日历错位。")
        self.assertEqual(storage.read()["tasks"], data["tasks"])

    def test_distinct_clients_and_uncertain_delivery(self):
        self.prompt("请实现用户登录功能")
        self.prompt("修复移动端日历", "Qoder", request_set_id="q1")
        self.send("已完成：优化移动端日历。", "Qoder", request_set_id="q1")
        self.send("已实现用户登录功能。测试失败。")
        first, second = storage.read()["tasks"]
        self.assertEqual((first["status"], second["status"]), ("doing", "done"))
        self.prompt("继续")
        self.send("已完成：实现用户登录功能。还需要修复授权。")
        self.assertEqual(storage.read()["tasks"][0]["status"], "doing")
        self.prompt("继续")
        self.send("已完成：支持手机号登录。")
        self.assertEqual(storage.read()["tasks"][0]["status"], "doing")
        self.prompt("继续")
        self.send("已完成：接入登录服务。")
        self.assertEqual(storage.read()["tasks"][0]["status"], "done")

    def test_natural_followups_and_cross_day(self):
        self.prompt("好的，那你帮我实现一下吧，先接入 Codex 和 Qoder，自动记录任务。")
        first, = storage.read()["tasks"]
        self.assertEqual(first["title"], "接入 Codex 和 Qoder")
        self.send("进展：已经接通输入事件。")
        self.prompt("补充一下，需要兼容手机")
        self.send("已完成第一阶段。")
        data = storage.read()
        task, = data["tasks"]
        self.assertEqual(task["status"], "doing")
        self.assertIn("需要兼容手机", task["note"])
        task["createdAt"] = "2026-01-01T11:00:00+08:00"
        storage.write(data)
        self.prompt("继续")
        self.send("已完成：支持两端自动管理。")
        self.prompt("这个能用吗？")
        self.send("已完成：不应覆盖原任务。")
        task, = storage.read()["tasks"]
        self.assertEqual(task["status"], "done")
        self.assertEqual(task["id"], first["id"])
        self.assertTrue(task["createdAt"].startswith("2026-01-01"))
        self.assertIn("支持两端自动管理", task["note"])

    def test_installed_multiturn(self):
        hooks.run("install", self.home, storage.DATA_PATH)
        for source in fp.SOURCES:
            def fire(kind, **fields):
                proc = subprocess.run([sys.executable, "-I", "-S", str(self.home / ".plan-tool/footprints.py"), source],
                                      input=json.dumps(dict(hook_event_name=kind, session_id="session", **fields),
                                                       ensure_ascii=False).encode(), cwd=self.home,
                                      capture_output=True, timeout=5, check=True)
                self.assertEqual(proc.stderr, b"")
                return json.loads(proc.stdout)
            res = fire("UserPromptSubmit", prompt=f"接入 {source} 自动管理功能")
            self.assertIn("进展", res["hookSpecificOutput"]["additionalContext"])
            initial = storage.read()["tasks"][-1]
            self.assertEqual(initial["status"], "doing")
            fire("Stop", last_assistant_message="进展：已实现自动识别需求，正在测试。")
            fire("UserPromptSubmit", prompt="再加上去重逻辑")
            self.assertIn("去重逻辑", storage.read()["tasks"][-1]["note"])
            fire("Stop", last_assistant_message="已完成：实现自动管理和去重。")
            last = storage.read()["tasks"][-1]
            self.assertEqual(last["id"], initial["id"])
            self.assertEqual(last["status"], "done")
        self.assertEqual(len(storage.read()["tasks"]), 2)

    def test_bad_stdin_never_blocks(self):
        runner = [sys.executable, "-I", "-S", str(hooks.SCRIPT), "Qoder"]
        result = subprocess.run(runner, input=b"malformed", capture_output=True, timeout=5)
        self.assertEqual(0, result.returncode)
        self.assertEqual({}, json.loads(result.stdout))
        self.assertEqual(b"", result.stderr)


if __name__ == "__main__":
    unittest.main()
