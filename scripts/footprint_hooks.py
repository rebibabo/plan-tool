"""Install or remove only plan-tool's own hook groups, preserving existing hook definitions."""
import argparse
import json
import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "backend" / "footprints.py"


def configs(home):
    return {"Codex": home / ".codex/hooks.json", "Qoder": home / ".qoder/settings.json"}


EVENTS = ("UserPromptSubmit", "Stop")


def group(source, home, event="Stop"):
    runner = (home / ".plan-tool" / "footprints.py").as_posix()
    python = Path(sys.executable).as_posix()
    # Avoid shell profiles, PATH lookup, user site imports and command interpolation.
    if re.search(r"[^A-Za-z0-9_:/.\-]", python + runner):
        raise ValueError("请使用不含空格和特殊字符的 Python 和用户目录")
    hook = {"type": "command", "command": f"{python} -I -S {runner} {source}", "timeout": 5, "async": True}
    if event == "UserPromptSubmit":
        hook.pop("async")
        hook["timeout"] = 3
    if source == "Qoder":
        hook["shell"] = "powershell"
    return {"hooks": [hook]}


def transform(raw, source, home, remove=False, event="Stop"):
    text = raw.decode("utf-8-sig")
    obj = json.loads(text)
    hooks = obj.setdefault("hooks", {})
    entries = hooks.setdefault(event, [])
    own = group(source, home, event)
    if not isinstance(entries, list):
        raise ValueError("Unexpected hook configuration")
    if (own in entries) != remove:
        return raw
    suffix = " -I -S " + (home / ".plan-tool/footprints.py").as_posix() + " " + source
    if any(h.get("command", "").endswith(suffix) for g in entries for h in g.get("hooks", []) if g != own):
        raise ValueError(f"{source} 已有另一版本的记录命令，保留原配置")
    # In existing configs only splice the targeted array. Validate the entire result before writing.
    match = re.search(rf'"{event}"\s*:\s*\[', text)
    if match:
        _, end = json.JSONDecoder().raw_decode(text, match.end() - 1)
        pos = end - 1
        nl = "\r\n" if "\r\n" in text else "\n"
        if remove:
            i = entries.index(own)
            start = match.end()
            for _ in range(i):
                start = text.index(",", json.JSONDecoder().raw_decode(text, start + len(text[start:]) - len(text[start:].lstrip()))[1]) + 1
            stop = json.JSONDecoder().raw_decode(text, start + len(text[start:]) - len(text[start:].lstrip()))[1]
            if i:
                start -= 1
            elif len(entries) > 1:
                stop = text.index(",", stop) + 1
            text = text[:start] + text[stop:]
            entries.remove(own)
        else:
            pos = len(text[:pos].rstrip())
            entry = json.dumps(own, ensure_ascii=False)
            text = text[:pos] + ("," if entries else "") + nl + "      " + entry + text[pos:]
            entries.append(own)
    else:
        entries.append(own)
        text = json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
    if json.loads(text) != obj:
        raise ValueError("配置校验失败，未写入")
    return text.encode("utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8")


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    os.replace(f.name, path)


def bundle(home, data_path):
    # Pin the installed data path. The hook never imports from a chat workspace.
    base = home / ".plan-tool"
    storage = SCRIPT.with_name("storage.py").read_bytes()
    storage += ("\nDATA_PATH = Path(" + repr(str(data_path)) + ")\n").encode("utf-8")
    return {base / "task_storage.py": storage,
            base / "footprints.py": SCRIPT.read_bytes().replace(b"import storage", b"import task_storage as storage")}


def run(action, home, data_path=None):
    root = home / ".plan-tool"
    files = bundle(home, data_path or SCRIPT.parents[1] / "data.json")
    changes = []
    for source, path in configs(home).items():
        if path.is_symlink():
            raise ValueError(f"不覆盖配置链接 {path}")
        before = path.read_bytes() if path.exists() else b"{}"
        config = json.loads(before.decode("utf-8-sig"))
        after = before
        for event in EVENTS:
            entries = config.get("hooks", {}).get(event, [])
            print(source, event, "groups:", len(entries), "plan-tool:", entries.count(group(source, home, event)))
            if action != "status":
                after = transform(after, source, home, action == "uninstall", event)
        if after != before:
            changes.append((path, before, after))
    if action == "status":
        print("Task recorder matches source:", all(p.exists() and p.read_bytes() == blob for p, blob in files.items()))
        return
    if action == "install":
        changes = [(p, p.read_bytes() if p.exists() else None, blob) for p, blob in files.items()
                   if not p.exists() or p.read_bytes() != blob] + changes
    if not changes:
        return
    backup = root / "backups" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup.mkdir(parents=True)
    print("Backup:", backup)
    for path, before, _ in changes:
        if before is not None and path.exists():
            (backup / path.name).write_bytes(before)
    applied = []
    try:
        for path, before, after in changes:
            if (path.read_bytes() if path.exists() else (None if path in files else b"{}")) != before:
                raise RuntimeError(f"配置已在其他进程更新 {path}")
            atomic(path, after)
            applied.append((path, before, after))
            if path.read_bytes() != after:
                raise RuntimeError(f"回读不一致 {path}")
    except Exception:
        for path, before, after in reversed(applied):
            if before is not None and path.read_bytes() == after:
                atomic(path, before)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "uninstall", "status"))
    run(parser.parse_args().action, Path.home())
