"""滤网 PM10 口径及已发表端点。"""

from pathlib import Path

from typer.testing import CliRunner

from openresivent.cli import app
from openresivent.core.case import load_case
from openresivent.core.runner import execute

ROOT = Path(__file__).resolve().parents[1]


def test_pm10_reference_and_book_table(tmp_path):
    path = ROOT / "cases/book/ch04/ex4-14.yaml"
    case = load_case(path)
    result, _ = execute(case, path)
    assert set(result["period_s"]) == {"20", "30", "50", "70", "90"}
    for concentration, published in [("20", 218), ("90", 49)]:
        assert abs(result["period_s"][concentration] / 86400 / published - 1) < 0.05
    assert [x["days"] for x in result["literature_cities"]] == [64, 71, 81]
    command = CliRunner().invoke(app, ["run", str(path), "--out", str(tmp_path)])
    assert command.exit_code == 0, command.exception
    text = (tmp_path / "ex4-14.md").read_text(encoding="utf8")
    for label in (
        "**已知条件**",
        "**计算**",
        "**结果**",
        "**条文对照**",
        "哈尔滨",
        "北京",
        "上海",
        "24.1%",
        "13.1%",
        "10.9%",
        "218 / 49",
    ):
        assert label in text
    assert "PM2.5" not in text
    assert "\\\\overline" not in text
