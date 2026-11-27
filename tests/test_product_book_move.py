"""检测算例迁移、旧别名和新版书稿插入位置。"""

import importlib.util
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from openresivent.cli import app
from openresivent.core.case import load_case
from openresivent.core.runner import execute

ROOT = Path(__file__).resolve().parents[1]


def test_moved_example_and_legacy(tmp_path):
    old = ROOT / "cases/book/ch06/ex6-06.yaml"
    new = ROOT / "cases/book/ch04/ex4-13.yaml"
    with pytest.warns(FutureWarning, match="ex4-13"):
        previous = load_case(old)
    revised = load_case(new)
    a, _ = execute(previous, old)
    b, _ = execute(revised, new)
    for key in ("exchange", "fan", "specific", "purification"):
        assert b[key] == a[key]
    checks = b["selection_checks"]
    assert all(
        checks[key]
        for key in (
            "sensible_nominal",
            "total_nominal",
            "sensible_season",
            "total_season",
            "flow_nominal",
            "power_nominal",
        )
    )
    command = CliRunner().invoke(app, ["run", str(new), "--out", str(tmp_path)])
    assert command.exit_code == 0, command.exception
    text = (tmp_path / "ex4-13.md").read_text(encoding="utf8")
    for token in (
        "**已知条件**",
        "**计算**",
        "**结果**",
        "**条文对照**",
        "93.75%",
        "80.22%",
        "95%",
        "110%",
        "3.00",
        "节能级",
        "示例设定",
    ):
        assert token in text
    assert "SFP" not in text and "相似定律" not in text


def test_new_book_insertion_position():
    source = ROOT.parent / "Release_v1.0/book/ch04.md"
    if not source.is_file() or not (ROOT / "tools/book_locator.py").is_file():
        pytest.skip("未提供书稿或集成工具")
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        spec = importlib.util.spec_from_file_location(
            "book_locator", ROOT / "tools/book_locator.py"
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.pop(0)
    text = source.read_text(encoding="utf8")
    preview = mod.embed(
        text, "ex4-13", "合成示例", "4.5.3", "**新风机组选型的关键技术指标：**", "", "新插入"
    )
    assert (
        preview.index("**（3）检测指标与选型核查**")
        < preview.index("<!-- resivent:ex4-13 -->")
        < preview.index("### 4.5.4")
    )
    assert (
        mod.embed(
            preview, "ex4-13", "合成示例", "4.5.3", "**新风机组选型的关键技术指标：**", "", "新插入"
        )
        == preview
    )
