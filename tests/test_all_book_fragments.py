"""逐算例检查书稿四段式及未删节附录。"""

import os
import re
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from openresivent import __version__
from openresivent.cli import app
from openresivent.core.case import LEGACY_BOOK_ALIASES

ROOT = Path(__file__).resolve().parents[1]
CASES = sorted(
    p for p in (ROOT / "cases/book").glob("ch*/ex*.yaml") if p.stem not in LEGACY_BOOK_ALIASES
)
MATH = re.compile(r"(?<!\\)\$\$.*?(?<!\\)\$\$|(?<![\\$])\$(?!\$).*?(?<!\\)\$", re.DOTALL)
CHINESE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
UNICODE_SCRIPTS = re.compile(r"[¹²³\u1d62-\u1d6a\u2070-\u209c]")


def formula_has_unwrapped_chinese(text):
    for formula in MATH.findall(text):
        stripped = re.sub(r"\\(?:text|mathrm)\{(?:[^{}]|\{[^{}]*\})*\}", "", formula)
        if CHINESE.search(stripped):
            return True
    return False


def unsupported_unicode_scripts(text):
    # 全书既有单位写法；仅豁免明确单位，不豁免公式上下标。
    text = MATH.sub("", text)
    text = re.sub(r"(?<![A-Za-z])(?:cm|m|s)[²³]", "", text)
    return UNICODE_SCRIPTS.search(text)


def test_formula_style_guard():
    assert formula_has_unwrapped_chinese(r"$Q_{卧}$")
    assert formula_has_unwrapped_chinese(r"$$Q_{\text{卧}}+Q_{起}$$")
    assert not formula_has_unwrapped_chinese(r"$Q_{\text{卧}}+Q_{\mathrm{起}}$")
    assert unsupported_unicode_scripts("n₅₀ h⁻¹")
    assert not unsupported_unicode_scripts("m²、m³、cm²、m/s²")
    assert UNICODE_SCRIPTS.search(MATH.search("$x²$").group())


@pytest.mark.parametrize("case", CASES, ids=lambda p: p.stem)
def test_all_book_fragment_structure(case, tmp_path):
    data = yaml.safe_load(case.read_text(encoding="utf8"))
    if data["module"] in (
        "energy_control",
        "energy_erv",
        "vav_comparison",
        "natural_cooling",
    ) and not os.environ.get("ORV_WEATHER_DIR"):
        pytest.skip("未配置气象数据")
    if data["module"] == "cfd_compare" and not os.environ.get("ORV_CFD_DIR"):
        pytest.skip("未配置 CFD 数据")
    result = CliRunner().invoke(app, ["run", str(case), "--out", str(tmp_path)])
    assert result.exit_code == 0, result.exception
    text = (tmp_path / f"{case.stem}.md").read_text(encoding="utf8")
    assert "书稿" not in text and "原文" not in text
    assert "需作者确认" not in text
    assert not formula_has_unwrapped_chinese(text)
    assert not unsupported_unicode_scripts(text)
    assert not any(UNICODE_SCRIPTS.search(m) for m in MATH.findall(text))
    if case.stem in {"ex1-01", "ex2-02", "ex2-03"}:
        assert r"F\,h\,n" in text and "Fhn" not in text
    assert not re.search(r"本书式\s*(?:\([^)]+\)\s*[、至和及]\s*)*[1-6]-\d+", text)
    if case.stem == "ex2-06":
        assert "本书式 (2-5)、(2-1a)；文献[4]第 8–10 页" in text
    if case.stem == "ex4-04":
        assert "文献[18]第7页额定风量；恒流为示例设定" in text
    if case.stem == "ex3-04":
        assert all(f"文献[{i}]" in text for i in (7, 8, 9))
    if case.stem in {"ex4-01", "ex4-02", "ex4-03"}:
        assert "文献[14]" in text and "Lyu 等（2023）" not in text
    if case.stem == "ex4-05":
        assert "文献[16]" in text
    if case.stem == "ex4-14":
        assert "文献[18]" in text
    assert not re.search(r"论文\s*\d+|示例\s*A\d+", text)
    assert not re.search(r"\b(?:True|False|None|NaN)\b|\b\d+(?:\.\d+)?[eE][+-]\d+", text)
    prose = re.sub(r"\$\$.*?\$\$|\$[^$\n]+\$", "", text, flags=re.DOTALL)
    assert not re.search(r"\b[a-z][a-z0-9]*_[a-z][a-z0-9_]*\b", prose)
    assert text.count("敏感性说明") <= 1
    calculation = text.split("**计算**", 1)[1].split("**结果**", 1)[0]
    results = text.split("**结果**", 1)[1].split("**条文对照**", 1)[0]
    sentences = lambda part: {x.strip() for x in re.split(r"(?<=。)", part) if len(x.strip()) > 12}
    assert not (sentences(calculation) & sentences(results))
    labels = ["**已知条件**", "**计算**", "**结果**", "**条文对照**"]
    assert all(text.count(x) == 1 for x in labels)
    assert [text.index(x) for x in labels] == sorted(text.index(x) for x in labels)
    assert "| 参数 | 符号 | 数值 | 单位 | 来源 |" in text
    assert text.count("| 参数 | 符号 | 数值 | 单位 | 来源 |") == 1
    assert not re.search(
        r"第[一二三四五六七八九十]+步|合成禁词|(?:GBT|JGJT|GB)\d{3,}-\d{4}:",
        text,
    )
    assert re.search(r"^\|[\s:|\-]+\|$", text, re.MULTILINE)
    if case.stem in {"ex2-09", "ex4-08", "ex4-02", "ex4-04", "ex4-05", "ex4-09"}:
        assert re.search(r"^\|[\s:|\-]+\|$", results, re.MULTILINE)
        assert not re.search(
            r"[^|\n；]+\s(?:Pa|m³/h|kWh|dB\(A\)|d)\s+-?\d+(?:\.\d+)?[；。]", results
        )
    calculation = text.split("**计算**", 1)[1].split("**结果**", 1)[0]
    assert len(re.findall(r"^-\s*卧室\s*\d+\s*[：:]", calculation, re.MULTILINE)) <= 1
    assert len(re.findall(r"^-\s*路径\s*\d+\s*[：:]", calculation, re.MULTILINE)) <= 1
    assert text.rstrip().endswith(
        f"本算例由 OpenResiVent v{__version__} 计算，算例文件 cases/book/{case.parent.name}/{case.stem}.yaml"
    )
    full = (tmp_path / ".appendix" / f"{case.stem}.md").read_text(encoding="utf8")
    assert full and "| 参数 | 符号 | 数值 | 单位 | 来源 |" in full
