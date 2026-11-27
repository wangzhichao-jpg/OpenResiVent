"""公开版文档基线以固定摘要核验，无需访问远程。"""

import hashlib
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = {
    "README.md": "924721374d5497890d7eaee46d377bf96da54bbfcc0a54cf0e096778d4955a00",
    "README.zh-CN.md": "bab15b505586d086b2dec0799e644f0cfbc469da8de58ef10f8f3e640337287d",
    "docs/site/内测说明.md": "4afcf9d2cd3b7272b79f59497d740e90075b86da66720b2fc05b06c37a06ce10",
    "docs/site/下载与安装.md": "7b13f96d4fb3316732a4d210ebbdcb8996f9505080525a5c95aa6bc1e3b3c581",
    "CHANGELOG.md": "1f4d7c17cf1394b9c789d8e998259b09f2c9a655980119ef251e5f1bc8031c35",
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
