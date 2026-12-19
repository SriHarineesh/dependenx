import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

_DATA = tempfile.mkdtemp(prefix="dependenx-test-")
os.environ["DEPENDENX_DATA_DIR"] = _DATA
os.environ["DEPENDENX_DATABASE_URL"] = ""
os.environ["DEPENDENX_GITHUB_TOKEN"] = ""
os.environ.pop("GITHUB_TOKEN", None)
os.environ["DEPENDENX_SAMPLE"] = "shoplite"  # the engine tests are written against ShopLite

SAMPLES = BACKEND / "samples" / "shoplite"


def make_snapshots(tmp_path: Path, overlay: str) -> tuple[Path, Path, list[str]]:
    base = tmp_path / overlay / "base"
    head = tmp_path / overlay / "head"
    shutil.copytree(SAMPLES / "base", base)
    shutil.copytree(SAMPLES / "base", head)
    src = SAMPLES / "overlays" / overlay
    shutil.copytree(src, head, dirs_exist_ok=True)
    changed = [p.relative_to(src).as_posix() for p in src.rglob("*") if p.is_file()]
    return base, head, changed


@pytest.fixture
def snapshots(tmp_path):
    return lambda overlay: make_snapshots(tmp_path, overlay)


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c
    shutil.rmtree(_DATA, ignore_errors=True)
