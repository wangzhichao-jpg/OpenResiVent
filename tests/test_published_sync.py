"""公开版文档基线以固定摘要核验，无需访问远程。"""

import hashlib
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = {
    "README.md": "b4a7dfc2ff6f222638bfb10f34486d160096f92a8980e661df98f32b40187f86",
    "README.zh-CN.md": "a55e7c00b93855dadf8cfaa88946046fa2b313431ee67f33bbbd7a93474c6652",
    "docs/site/内测说明.md": "f81786a3a7da8474cd11d24e3e8f7aeb599a891af85fa9332bad349d888169cb",
    "docs/site/下载与安装.md": "9af5373666f6b5f3dd49258fe03e625ef0a03862407c4734dbcc92f9fa2d401e",
    "CHANGELOG.md": "779af6ca5f795d625300525342006ce291bf36bfe05258e6d5a199412b57636a",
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
