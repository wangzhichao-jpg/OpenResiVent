"""公开版文档基线以固定摘要核验，无需访问远程。"""

import hashlib
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = {
    "README.md": "279bc93f2c6deb686a65003fc9960f55bffb511b3907d74a499471f594573e5b",
    "README.zh-CN.md": "b266562e648bfbcc4561b59c6d158365425982a19528e5ee660a44bb72aef3f0",
    "docs/site/内测说明.md": "696217626e12133196b796d5cc11f6977bdd808affaebe4c63933493a0e19a54",
    "docs/site/下载与安装.md": "685c6ca928db87718a9cd82d44b51a2a385d623bb262ac4126d463505b8af9db",
    "CHANGELOG.md": "0637821a3182a4dca782f454c35d336ba25d23f0d8df5117553fc99f5c1d3362",
}


def check_documents(root):
    for relative, expected in PUBLISHED.items():
        content = (root / relative).read_bytes()
        if relative == "CHANGELOG.md":
            text = re.sub(
                r"\A(# [^\n]+\n\n)## 未发布\n.*?(?=## )",
                r"\1",
                content.decode("utf8"),
                count=1,
                flags=re.DOTALL,
            )
            content = text.encode("utf8")
        assert hashlib.sha256(content).hexdigest() == expected, relative


def test_published_text_baseline():
    check_documents(ROOT)


def test_export_preserves_published_text(tmp_path, monkeypatch):
    """用合成公开文档和临时 Git 仓库检查导出逐字节保持。"""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    content = "合成公开文档\n".encode()
    (repo / "README.md").write_bytes(content)
    subprocess.run(["git", "-C", str(repo), "add", "README.md"], check=True)
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    spec = importlib.util.spec_from_file_location(
        "synthetic_exporter_sync", ROOT / "tools/export_public.py"
    )
    exporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exporter)
    monkeypatch.setattr(exporter, "ROOT", repo)
    monkeypatch.setattr(exporter, "load_terms", lambda: ("合成禁词专用占位",))
    monkeypatch.setattr(
        sys.modules[__name__], "PUBLISHED", {"README.md": hashlib.sha256(content).hexdigest()}
    )
    target = tmp_path / "public"
    exporter.export(target)
    check_documents(target)
