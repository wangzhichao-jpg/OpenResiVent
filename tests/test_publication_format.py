"""书稿片段的文献来源和结果表体例。"""

import pytest

from openresivent.report.book import _publication_sources, render_book


def test_literature_mapping_and_unknown_rejected():
    assert (
        _publication_sources("论文11、论文12、论文13", "ch03", "ex3-04")
        == "文献[8]、文献[9]、文献[7]"
    )
    assert (
        _publication_sources("论文1、论文2、论文4", "ch04", "ex4-04")
        == "文献[14]、文献[18]、文献[16]"
    )
    assert _publication_sources("论文图11", "ch04", "ex4-02") == "文献[14]图11"
    assert _publication_sources("文献[4]第 8–10 页", "ch02", "ex2-06") == "文献[4]第 8–10 页"
    with pytest.raises(ValueError, match="尚未核实"):
        _publication_sources("论文99", "ch04", "ex4-04")
    with pytest.raises(ValueError, match="内部算例"):
        _publication_sources("示例 A7", "ch04", "ex4-04")


def test_result_values_are_preserved_as_a_table():
    full = (
        "| 参数 | 符号 | 数值 | 单位 | 来源 |\n|---|---|---|---|---|\n| 面积 | A | 1 | m² | 假设，需作者确认 |\n\n"
        "**第一步：计算。**\n计算过程。\n\n| 管段 | 沿程 Pa | 局部 Pa |\n|---|---:|---:|\n| 干管 | 2.97 | 1.37 |\n| 支管 | 2.11 | 0.92 |\n"
    )
    text = render_book("算例", "ex4-08", "ch04", full, {})
    result = text.split("**结果**", 1)[1].split("**条文对照**", 1)[0]
    assert "| 管段 | 沿程 Pa | 局部 Pa |" in result
    assert "| 干管 | 2.97 | 1.37 |" in result and "| 支管 | 2.11 | 0.92 |" in result
    assert "沿程 Pa 2.97；" not in result
