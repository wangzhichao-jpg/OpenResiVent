"""只导出 Git 跟踪文件；私有目录复制前硬拒绝，后续风险扫描不自动转换。"""

import argparse
import os
import shutil
import subprocess
from pathlib import Path

from scan_public import load_terms, scan

ROOT = Path(__file__).resolve().parents[1]
DIRS = (
    "src",
    "tests",
    "cases",
    "data",
    "web",
    "tools",
    "packaging",
    "examples/plugin_example",
    "docs/theory",
    "docs/verification",
    "docs/site",
    "docs/images",
    ".github/ISSUE_TEMPLATE",
    ".gitee/ISSUE_TEMPLATE",
)
FILES = (
    "README.md",
    "README.zh-CN.md",
    "LICENSE",
    "NOTICE",
    "CITATION.cff",
    "CONTRIBUTING.md",
    "CHANGELOG.md",
    "THIRD_PARTY_NOTICES",
    "pyproject.toml",
    "mkdocs.yml",
    ".gitignore",
)
EXCLUDED_DIRS = {"node_modules", "build", ".venv", "__pycache__", ".git", "private"}
EXCLUDED_SUFFIXES = {
    ".pyc",
    ".epw",
    ".ddy",
    ".stat",
    ".prj",
    ".pdf",
    ".zip",
    ".exe",
    ".dll",
    ".so",
    ".whl",
    ".docx",
}
EXCLUDED_FILES = {
    "tools/inject_cases.py",
    "tests/test_inject_markers.py",
    "tools/preview_ch04.py",
    "tests/test_preview_ch04.py",
    "data/cfd_case_migration.json",
    "tools/migrate_cfd_cases.py",
    "tests/test_cfd_migration.py",
    "tools/author_review.py",
    "tests/test_author_review.py",
    "tools/book_integration.py",
    "tools/book_locator.py",
    "tools/book_images.py",
    "tests/test_book_integration.py",
    "tests/test_book_locator.py",
}
EXCLUDED_PREFIXES = (
    Path("tests/fixtures/book_integration"),
    Path("tests/fixtures/legacy_integration"),
)


def allowed(relative: Path) -> bool:
    """拒绝外部文件、私有路径、缓存和本机生成物。"""
    low = str(relative).lower()
    return not (
        any(part.lower() in EXCLUDED_DIRS for part in relative.parts)
        or relative.suffix.lower() in EXCLUDED_SUFFIXES
        or "contamx" in low
        or relative.as_posix() in EXCLUDED_FILES
        or any(relative.is_relative_to(prefix) for prefix in EXCLUDED_PREFIXES)
        or relative.name in {".coverage", "book.lock"}
    )


def forbidden(relative: Path) -> bool:
    """精确识别不可进入公开快照的路径，不屏蔽公开的 private_terms.py。"""
    parts = tuple(part.lower() for part in relative.parts)
    forbidden_part = any(
        part in {"raw_private", "private-reproduction", "build"}
        or part.startswith("windows-feedback")
        for part in parts
    )
    data_raw = any(parts[i : i + 2] == ("data", "raw") for i in range(len(parts)))
    private_packs = any(
        parts[i : i + 3] == ("rules", "packs", "private") for i in range(len(parts))
    )

    def credential_name(name: str) -> bool:
        return (
            name == ".env"
            or name.startswith((".env.", ".env-", ".env_"))
            or name in {".netrc", ".npmrc", ".pypirc", ".envrc", "id_rsa", "id_ed25519"}
            or any(
                name == prefix or name.startswith(prefix + separator)
                for prefix in (
                    "credential",
                    "credentials",
                    "secret",
                    "secrets",
                    "token",
                    "tokens",
                    "password",
                    "api_key",
                    "apikey",
                    "access_token",
                    "private_key",
                )
                for separator in (".", "_", "-")
            )
            or name.endswith((".pem", ".key", ".p12", ".pfx"))
        )

    credential = any(credential_name(part) for part in parts)
    return forbidden_part or data_raw or private_packs or credential


def tracked_paths() -> list[Path]:
    """从 Git 索引读取零分隔的跟踪路径；不遍历未跟踪目录。"""
    result = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "--cached", "--full-name", "-z"],
        check=True,
        capture_output=True,
    )
    return [Path(os.fsdecode(name)) for name in result.stdout.split(b"\0") if name]


def whitelisted(relative: Path) -> bool:
    """只接受原有白名单中的文件路径。"""
    return relative.as_posix() in FILES or any(relative.is_relative_to(Path(d)) for d in DIRS)


def export(destination: Path) -> None:
    """向空目录复制 Git 跟踪的允许文件；私有路径在复制前拒绝。"""
    terms = load_terms()
    if not terms:
        raise ValueError("未加载私有词表，禁止从开发库导出")
    destination = destination.resolve()
    if destination == ROOT or ROOT in destination.parents or destination in ROOT.parents:
        raise ValueError("目标不得为源仓库、其内部或父目录")
    if destination.exists() and (not destination.is_dir() or any(destination.iterdir())):
        raise ValueError("目标目录必须为空")
    tracked = tracked_paths()
    rejected = [p for p in tracked if forbidden(p)]
    if rejected:
        raise ValueError("Git 跟踪列表含禁止导出的私有路径：" + "、".join(map(str, rejected)))
    paths = [p for p in tracked if whitelisted(p) and allowed(p)]
    for relative in paths:
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"源路径无效: {relative}")
        source = ROOT / relative
        if any(
            (ROOT.joinpath(*relative.parts[: i + 1])).is_symlink()
            for i in range(len(relative.parts))
        ):
            raise ValueError(f"源路径含符号链接: {relative}")
        if not source.is_file():
            raise ValueError(f"Git 跟踪文件不存在或非普通文件: {relative}")
    destination.mkdir(parents=True, exist_ok=True)
    for relative in paths:
        source = ROOT / relative
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    findings = scan(destination, terms=terms)
    if findings:
        for path, line, category in findings:
            print(f"{path}:{line}: {category}")
        raise ValueError(f"导出检查发现 {len(findings)} 项，须直接修改源文件后重新导出")
    print("快照已写入", destination, "；未初始化仓库、未设置远程。")


def main() -> None:
    parser = argparse.ArgumentParser(description="向空目录原样导出可审查快照；不推送。")
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    export(args.destination)


if __name__ == "__main__":
    main()
