"""书稿编号集中映射及算例元数据解析。"""

import json
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from openresivent.core.book_refs import book_ref
from openresivent.core.case import Meta

ROOT = Path(__file__).resolve().parents[1]


def test_book_case_references_are_centralized():
    mapping = yaml.safe_load((ROOT / "data/book_refs.yaml").read_text(encoding="utf8"))
    paths = sorted(p for p in (ROOT / "cases/book").glob("ch*/ex*.yaml") if p.stem != "ex6-06")
    assert len(paths) == 36
    assert set(mapping["cases"]) == {p.stem for p in paths}
    for path in paths:
        meta = yaml.safe_load(path.read_text(encoding="utf8"))["meta"]
        assert meta["book_ref"] == "@book"
        assert Meta.model_validate(meta).book_ref == mapping["cases"][path.stem]
    assert book_ref("equations", "dilution") == "2-6"
    assert book_ref("equations", "co2_example") == "2-7"
    assert book_ref("tables", "ventilation_modes") == "6-1"


def test_cross_flow_fragment_retains_original_equation_number(tmp_path):
    from typer.testing import CliRunner

    from openresivent.cli import app

    path = ROOT / "cases/book/ch03/ex3-01.yaml"
    result = CliRunner().invoke(app, ["run", str(path), "--out", str(tmp_path)])
    assert result.exit_code == 0, result.exception
    text = (tmp_path / "ex3-01.md").read_text(encoding="utf8")
    assert r"(3\text{-}6)" in text
    results = text.split("**结果**", 1)[1].split("**条文对照**", 1)[0]
    assert r"$\Delta P_{total}=4.86$ Pa" in results
    assert r"$C_d A_{eq}=0.485$ m²" in results
    assert "两房总容积 120 m³，换气次数为 41.4 h$^{-1}$" in results
    assert r"(C_d A_{eq})^{-2}=\sum_i(C_{d,i}A_i)^{-2}" in text
    data = yaml.safe_load(path.read_text(encoding="utf8"))["input"]
    raw = json.loads((tmp_path / "ex3-01.json").read_text(encoding="utf8"))
    assert sum(f["delta_p"] for f in raw["flows"]) == pytest.approx(4.86)
    assert sum(
        (link["discharge"] * link["area_m2"]) ** -2 for link in data["links"]
    ) ** -0.5 == pytest.approx(0.48514832678)
    assert raw["flows"][0]["volume_flow"] * 3600 / sum(
        z.get("volume_m3", 0) for z in data["zones"].values()
    ) == pytest.approx(41.42269035)


def test_cross_flow_summary_tracks_actual_input(tmp_path):
    from typer.testing import CliRunner

    from openresivent.cli import app

    data = yaml.safe_load((ROOT / "cases/book/ch03/ex3-01.yaml").read_text(encoding="utf8"))
    data["input"]["wind_speed_m_s"] = 2.0
    data["input"]["zones"]["living"]["volume_m3"] = 30
    data["input"]["links"][0]["area_m2"] = 2.0
    case = tmp_path / "cases/book/ch03/ex3-01.yaml"
    case.parent.mkdir(parents=True)
    case.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf8")
    result = CliRunner().invoke(app, ["run", str(case), "--out", str(tmp_path)])
    assert result.exit_code == 0, result.exception
    raw = json.loads((tmp_path / "ex3-01.json").read_text(encoding="utf8"))
    fragment = (tmp_path / "ex3-01.md").read_text(encoding="utf8")
    area = sum((v["discharge"] * v["area_m2"]) ** -2 for v in data["input"]["links"]) ** -0.5
    ach = abs(raw["flows"][0]["volume_flow"]) * 3600 / 90
    assert f"{sum(v['delta_p'] for v in raw['flows']):.2f}$ Pa" in fragment
    assert f"{area:.3f}$ m²" in fragment
    assert f"两房总容积 90 m³，换气次数为 {ach:.1f} h$^{{-1}}$" in fragment


def test_unknown_book_reference_is_rejected():
    with pytest.raises(ValidationError, match="缺少映射"):
        Meta(id="unknown", title="示例", book_ref="@book")
