"""Dashboard routes for the quarter cabinet.

Mounted at ``/api/plugins/thought-we-wouldnt-notice/`` by the Hermes
dashboard. FastAPI comes with the dashboard process; this plugin does not
declare it as a Python dependency.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import FileResponse

router = APIRouter()

_ROOT = Path(__file__).resolve().parents[1]
# Official 16:9 dashboard hero. Drop-in path: assets/banner.jpg at the plugin root.
# The 2:1 catalog cover lives beside it at assets/catalog.jpg.
BANNER_PATH = _ROOT / "assets" / "banner.jpg"


def _load_library() -> ModuleType:
    """Import this install's ``hermes_twwn`` package by path, under a private name.

    The dashboard imports this file on its own, outside the plugin package, so a
    relative import is not available. Putting the plugin folder on ``sys.path``
    would let its files shadow Hermes' own top-level modules for the rest of the
    process, so the package is loaded from its path instead, under a name unique
    to this install (two profiles' installs never share module state).
    """
    pkg_dir = Path(__file__).resolve().parents[1] / "hermes_twwn"
    name = "_hermes_twwn_" + hashlib.sha1(str(pkg_dir).encode()).hexdigest()[:12]
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(
        name, pkg_dir / "__init__.py", submodule_search_locations=[str(pkg_dir)])
    if spec is None or spec.loader is None:  # pragma: no cover - broken install
        raise ImportError(f"cannot load {pkg_dir}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


_lib = _load_library()


def _lib_mod(sub: str) -> ModuleType:
    return importlib.import_module("." + sub, _lib.__name__)


def _lib_attr(name: str) -> Any:
    try:
        return getattr(_lib, name)
    except AttributeError:
        return _lib_mod(name)


def _state() -> ModuleType:
    """The cabinet ledger module. Prefer the copy the gateway already loaded in this
    process (the same file), so both halves share one module; otherwise this install's
    library, loaded by path."""
    target = (_ROOT / "hermes_twwn" / "cabinet_state.py").resolve()
    for mod in list(sys.modules.values()):
        file = getattr(mod, "__file__", None)
        if not file or not hasattr(mod, "list_drops"):
            continue
        try:
            if Path(file).resolve() == target:
                return mod
        except OSError:
            continue
    return _lib_mod("cabinet_state")


@router.get("/drops")
async def get_drops(since: int = 0):
    """Drops newer than ``since``. The overlay polls this."""
    if since < 0:
        since = 0
    return _state().list_drops(since=since)


@router.post("/score")
async def post_score(body: dict = Body(...)):
    """Remember a high score when the run ends."""
    score = body.get("score", 0) if isinstance(body, dict) else 0
    return _state().submit_score(score)


def cabinet_popup_html() -> str:
    """Self-contained Top Sails page for the Desktop popup."""
    # The dashboard imports this file on its own, so neither a top-level nor a
    # parent-relative import of the page module can work here; use this
    # install's library, loaded by path.
    return _lib_mod("cabinet_page").cabinet_popup_html()


@router.get("/cabinet")
async def cabinet_page():
    """HTML document the Desktop half loads into a sandboxed frame."""
    return {"html": cabinet_popup_html()}


@router.get("/banner")
async def get_banner():
    """Official cabinet art at assets/banner.jpg. Served unchanged."""
    path = BANNER_PATH
    if not path.is_file():
        raise HTTPException(status_code=404, detail="assets/banner.jpg is not in the plugin yet")
    return FileResponse(path, media_type="image/jpeg", content_disposition_type="inline")
