"""The dashboard imports dashboard/plugin_api.py on its own (hermes_cli.plugin_isolation),
with no plugin package around it and the plugin folder not on sys.path. Every route must
work that way, including /cabinet, which 0.1.7 broke ("attempted relative import with no
known parent package")."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

_CHILD = r'''
import importlib.util, json, sys
from pathlib import Path
api_path = Path(sys.argv[1])
spec = importlib.util.spec_from_file_location("hermes_dashboard_plugin_twwn_standalone", api_path)
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)
html = mod.cabinet_popup_html()
state = mod._state()
print(json.dumps({"html_len": len(html), "has_doctype": "<!doctype html" in html.lower(),
                  "drops": state.list_drops(since=0)["total"]}))
'''


def _inside(path: str) -> bool:
    try:
        Path(path).resolve().relative_to(ROOT.resolve())
        return True
    except ValueError:
        return False


def test_cabinet_route_works_when_the_dashboard_loads_the_api_alone():
    pytest.importorskip("fastapi")
    inherited = [p for p in sys.path if p and not _inside(p)]
    with tempfile.TemporaryDirectory() as cwd:
        env = {**os.environ, "PYTHONPATH": os.pathsep.join(inherited), "HERMES_HOME": cwd}
        r = subprocess.run([sys.executable, "-c", _CHILD, str(ROOT / "dashboard" / "plugin_api.py")],
                           cwd=cwd, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    got = json.loads(r.stdout.strip().splitlines()[-1])
    assert got["html_len"] > 1000
    assert got["has_doctype"]
    assert got["drops"] == 0
