"""Check installed commands without sending real or simulated work into the live list."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import footprint_hooks as hooks

home = Path.home()
for script, contents in hooks.bundle(home, ROOT / "data.json").items():
    assert script.read_bytes() == contents
for source, path in hooks.configs(home).items():
    config = json.loads(path.read_bytes().decode("utf-8-sig"))
    for name in hooks.EVENTS:
        own = hooks.group(source, home, name)
        assert config["hooks"][name].count(own) == 1
        args = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", own["hooks"][0]["command"]]
        # No final answer. Never exercise writes against the user's task file in this test.
        event = dict(hook_event_name=name, prompt="不要记录")
        result = subprocess.run(args, input=json.dumps(event, ensure_ascii=False).encode(),
                                capture_output=True, timeout=5, check=True)
        assert not result.stderr
        reply = json.loads(result.stdout)
        assert reply == {}
        print(source, name, "OK")
