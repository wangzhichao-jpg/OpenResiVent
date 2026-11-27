"""公开导出和通用扫描回归。"""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("public_scanner", ROOT / "tools/scan_public.py")
scanner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scanner)


def test_scanner_general_and_private(tmp_path):
    book = tmp_path / "reference"
    book.mkdir()
    sample = "甲乙丙丁戊己庚辛壬癸" * 6
    (book / "chapter.md").write_text(sample, encoding="utf8")
    root = tmp_path / "snapshot"
    root.mkdir()
    (root / "private.txt").write_text("合成禁词", encoding="utf8")
    (root / "encoded.json").write_text(
        json.dumps({"x": "合成禁词"}, ensure_ascii=True), encoding="utf8"
    )
    (root / "encoded.py").write_text(
        "x = " + json.dumps("合成禁词", ensure_ascii=True), encoding="utf8"
    )
    (root / "email.txt").write_text("nobody" + chr(64) + "example.invalid", encoding="utf8")
    (root / "book.txt").write_text(sample[:50], encoding="utf8")
    terms = tmp_path / "terms.txt"
    terms.write_text("合成禁词\n", encoding="utf8")
    findings = scanner.scan(root, book, terms=scanner.load_terms(terms))
    assert {p for p, _, _ in findings} == {
        "private.txt",
        "encoded.json",
        "encoded.py",
        "email.txt",
        "book.txt",
    }
    assert not any(label == "私有词表命中" for _, _, label in scanner.scan(root, terms=()))
    assert scanner.load_terms(tmp_path / "missing") is None


@pytest.fixture
def synthetic_exporter(tmp_path, monkeypatch):
    """仅在临时 Git 仓库准备合成文件，不以工作区私有资料为测试夹具。"""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    spec = importlib.util.spec_from_file_location(
        "synthetic_exporter", ROOT / "tools/export_public.py"
    )
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    exporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exporter)
    monkeypatch.setattr(exporter, "ROOT", repo)
    monkeypatch.setattr(exporter, "load_terms", lambda: ("合成禁词专用占位",))
    return exporter, repo


def synthetic_file(repo, relative, content="合成公开内容\n", *, tracked=False):
    path = repo / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf8")
    if tracked:
        subprocess.run(["git", "-C", str(repo), "add", "-f", "--", relative], check=True)
    return path


def test_export_whitelist_and_clean_scan(tmp_path, monkeypatch, synthetic_exporter):
    exporter, repo = synthetic_exporter
    for name in (
        "src/openresivent/cli.py",
        "src/openresivent/core/private_terms.py",
        "cases/one.yaml",
    ):
        synthetic_file(repo, name, tracked=True)
    synthetic_file(repo, ".gitignore", "data/raw_private/\ndata/raw/\n")
    synthetic_file(repo, "data/raw_private/合成.docx")
    synthetic_file(repo, "data/raw/x.csv")
    synthetic_file(repo, "src/untracked.py")
    synthetic_file(repo, "docs/management/internal.md", tracked=True)
    for name in (
        "tools/author_review.py",
        "tests/test_author_review.py",
        "tools/book_integration.py",
        "tools/book_locator.py",
        "tools/book_images.py",
        "tests/test_book_integration.py",
        "tests/test_book_locator.py",
        "tests/fixtures/book_integration/ch02.md",
        "tests/fixtures/legacy_integration/ch04.md",
    ):
        synthetic_file(repo, name, tracked=True)
    copied = []
    copyfile = exporter.shutil.copyfile

    def spy(source, target):
        copied.append(Path(source).relative_to(repo).as_posix())
        return copyfile(source, target)

    monkeypatch.setattr(exporter.shutil, "copyfile", spy)
    target = tmp_path / "public"
    exporter.export(target)
    assert set(copied) == {
        "src/openresivent/cli.py",
        "src/openresivent/core/private_terms.py",
        "cases/one.yaml",
    }
    assert (target / "src/openresivent/core/private_terms.py").is_file()
    assert not (target / "data/raw_private").exists()
    assert not (target / "data/raw").exists()
    assert not (target / "src/untracked.py").exists()
    assert not (target / "docs/management").exists()
    assert not scanner.scan(target, terms=("合成禁词专用占位",))


@pytest.mark.parametrize(
    "path",
    [
        "data/raw_private/合成.docx",
        "data/raw/x.csv",
        "data/RAW_PRIVATE/x.txt",
        "src/openresivent/rules/packs/private/x.yaml",
        "build/x.txt",
        "some/windows-feedback-test/x.txt",
        "src/private-reproduction/x.txt",
        "data/.env",
        "data/credentials.json",
        "data/.env-local",
        "data/.env/example.csv",
        "data/credentials/example.txt",
        "data/api_key.txt",
        "data/access_token.txt",
    ],
)
def test_tracked_forbidden_prevents_all_copies(tmp_path, monkeypatch, synthetic_exporter, path):
    exporter, repo = synthetic_exporter
    synthetic_file(repo, "src/safe.py", tracked=True)
    synthetic_file(repo, path, tracked=True)
    copied = []
    monkeypatch.setattr(exporter.shutil, "copyfile", lambda *args: copied.append(args))
    with pytest.raises(ValueError) as exc:
        exporter.export(tmp_path / "public")
    assert path in str(exc.value).replace("\\", "/")
    assert copied == []
    assert not (tmp_path / "public").exists()


def test_tracked_symlink_rejected_before_copy(tmp_path, monkeypatch, synthetic_exporter):
    exporter, repo = synthetic_exporter
    synthetic_file(repo, "src/safe.py", tracked=True)
    link = repo / "src/link.py"
    try:
        link.symlink_to(repo / "src/safe.py")
    except OSError:
        pytest.skip("平台不支持符号链接")
    subprocess.run(["git", "-C", str(repo), "add", "-f", "src/link.py"], check=True)
    copied = []
    monkeypatch.setattr(exporter.shutil, "copyfile", lambda *args: copied.append(args))
    with pytest.raises(ValueError, match="符号链接"):
        exporter.export(tmp_path / "public")
    assert copied == []


def test_raw_outside_data_and_private_terms_not_rejected():
    spec = importlib.util.spec_from_file_location("exporter_paths", ROOT / "tools/export_public.py")
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        exporter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(exporter)
        assert not exporter.forbidden(Path("src/raw/safe.py"))
        assert not exporter.forbidden(Path("src/openresivent/core/private_terms.py"))
    finally:
        sys.path.pop(0)


def test_book_comparison_excludes_only_generated_fragments(tmp_path):
    book = tmp_path / "book"
    book.mkdir()
    root = tmp_path / "snapshot"
    root.mkdir()
    passage = "甲乙丙丁戊己庚辛壬癸" * 6
    (root / "example.py").write_text(passage, encoding="utf8")
    chapter = book / "ch01.md"
    chapter.write_text(
        f"章节前文\n<!-- resivent:ex1-01 -->\n{passage}\n<!-- /resivent:ex1-01 -->\n章节后文",
        encoding="utf8",
    )
    assert not scanner.scan(root, book, terms=())
    chapter.write_text(chapter.read_text(encoding="utf8") + "\n" + passage, encoding="utf8")
    assert ("example.py", 0, "正文连续片段") in scanner.scan(root, book, terms=())


@pytest.mark.parametrize(
    "text",
    [
        "<!-- resivent:ex1-01 -->未关闭",
        "<!-- /resivent:ex1-01 -->",
        "<!-- resivent:ex1-01 -->内容<!-- /resivent:ex1-02 -->",
        "<!-- resivent:ex1-01 -->内容<!-- resivent:ex1-02 -->内容<!-- /resivent:ex1-02 --><!-- /resivent:ex1-01 -->",
        "<!-- resivent: -->",
        "<!-- resivent:ex1-01",
    ],
)
def test_book_comparison_rejects_unpaired_or_malformed_markers(tmp_path, text):
    (tmp_path / "ch01.md").write_text(text, encoding="utf8")
    with pytest.raises(ValueError, match="标记"):
        scanner.book_windows(tmp_path)


def test_optional_private_file_auto_load(tmp_path, monkeypatch):
    terms = tmp_path / "terms.txt"
    terms.write_text("合成禁词\n", encoding="utf8")
    monkeypatch.setattr(scanner, "PRIVATE_TERMS", terms)
    root = tmp_path / "snapshot"
    root.mkdir()
    (root / "sample.txt").write_text("合成禁词", encoding="utf8")
    assert any(label == "私有词表命中" for _, _, label in scanner.scan(root))


def test_missing_private_fails_export(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("exporter", ROOT / "tools/export_public.py")
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        exporter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(exporter)
        monkeypatch.setattr(exporter, "load_terms", lambda: None)
        with pytest.raises(ValueError, match="未加载私有词表"):
            exporter.export(tmp_path / "out")
    finally:
        sys.path.pop(0)


def test_license_email_exception_is_exact(tmp_path):
    source = ROOT / "web/licenses/zlib-1.2.13.txt"
    target = tmp_path / "web/licenses/zlib-1.2.13.txt"
    target.parent.mkdir(parents=True)
    target.write_bytes(source.read_bytes())
    assert not scanner.scan(tmp_path, terms=())
    target.write_bytes(target.read_bytes() + b" ")
    assert any(label == "邮箱" for _, _, label in scanner.scan(tmp_path, terms=()))


def test_scanner_rejects_binary_and_symlink(tmp_path):
    (tmp_path / "bytes.unknown").write_bytes(b"\xff\x00")
    try:
        (tmp_path / "link").symlink_to(tmp_path / "bytes.unknown")
    except OSError:
        pytest.skip("平台不支持符号链接")
    labels = {label for _, _, label in scanner.scan(tmp_path, terms=())}
    assert {"非 UTF-8 或二进制文件", "符号链接"} <= labels
