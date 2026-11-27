"""算例分派与书稿锁验收。"""

import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from openresivent.cli import app

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("path", ["ch01/ex1-01.yaml", "ch02/ex2-03.yaml", "ch06/ex6-01.yaml"])
def test_dispatch(path, tmp_path):
    result = CliRunner().invoke(
        app, ["run", str(ROOT / "cases/book" / path), "--out", str(tmp_path)]
    )
    assert result.exit_code == 0, result.exception
    payload = json.loads((tmp_path / (Path(path).stem + ".json")).read_text())
    assert len(payload["provenance"]["input_sha256"]) == 64
    if "design" in payload:
        assert payload["checks"] and all(x["passed"] for x in payload["checks"])
        assert payload["international"]["ashrae_m3_s"] == pytest.approx(0.0275)
    else:
        ci = payload["points"]["point_1"]["ci95"]
        assert ci[0] < 0.8 / 3600 < ci[1]


def test_lock_detects_changed_input(tmp_path, monkeypatch, capsys):
    book_source = Path(os.environ.get("ORV_BOOK_DIR", ROOT / "external-book-not-provided"))
    if not os.environ.get("ORV_BOOK_DIR") and not (book_source / "ch02.md").is_file():
        pytest.skip("未提供书稿；设置 ORV_BOOK_DIR 可运行嵌入测试")
    approval_source = Path(
        os.environ.get("ORV_BOOK_APPROVAL", book_source.parent / "audit/case_numbering.csv")
    )
    lock_source = Path(os.environ.get("ORV_BOOK_LOCK", ROOT / "build/book_integration/book.lock"))
    assert approval_source.is_file(), "未找到核准表，请设置 ORV_BOOK_APPROVAL"
    assert lock_source.is_file(), "未找到已有 book.lock，请设置 ORV_BOOK_LOCK"

    # 只复制章节、核准表、现有锁和算例；绝不重新生成正式锁或写入书稿。
    project = tmp_path / "project"
    book = tmp_path / "book"
    book.mkdir()
    for i in range(1, 7):
        shutil.copyfile(book_source / f"ch0{i}.md", book / f"ch0{i}.md")
    approval = tmp_path / "case_numbering.csv"
    shutil.copyfile(approval_source, approval)
    shutil.copytree(ROOT / "cases/book", project / "cases/book")
    output = project / "build/book_integration"
    output.mkdir(parents=True)
    shutil.copyfile(lock_source, output / "book.lock")

    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    import book_integration

    spec = importlib.util.spec_from_file_location(
        "inject_cases_under_test", ROOT / "tools/inject_cases.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(book_integration, "ROOT", project)
    monkeypatch.setattr(book_integration, "OUTPUT", output)
    monkeypatch.setattr(book_integration, "_revision", lambda: "a" * 40)
    monkeypatch.setattr(book_integration, "_dirty", lambda: False)
    expected = {
        r["id"] for r in book_integration.read_approval(approval) if r["action"] != "不纳入"
    }
    lock = json.loads((output / "book.lock").read_text(encoding="utf8"))
    assert len(expected) == 36 and set(lock) == expected
    monkeypatch.setattr(
        sys, "argv", ["inject", "--approval", str(approval), "--book-dir", str(book), "--check"]
    )
    assert module.main() == 0
    assert "ex2-01: 替换 通过" in capsys.readouterr().out

    chapter = book / "ch02.md"
    original = chapter.read_text(encoding="utf8")
    start = original.index("<!-- resivent:ex2-01 -->")
    end = original.index("<!-- /resivent:ex2-01 -->", start)
    fragment = original[start:end]
    assert "m³/h" in fragment
    changed = fragment.replace("m³/h", "m²/h", 1)
    assert sum(a != b for a, b in zip(fragment, changed, strict=True)) == 1
    chapter.write_text(original[:start] + changed + original[end:], encoding="utf8")
    with pytest.raises(SystemExit) as error:
        module.main()
    assert error.value.code == 1
    diagnostic = capsys.readouterr().err
    assert "ex2-01：片段第" in diagnostic and "行不一致" in diagnostic
    assert (output / "book.lock").read_bytes() == lock_source.read_bytes()
    print("原副本 --check 退出码 0，36 个锁条目通过")
    print(f"标记内单字符篡改 --check 退出码 {error.value.code}：{diagnostic.strip()}")
