"""插件进程隔离和核心计算不变。"""

import json
import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from openresivent.cli import app
from openresivent.core.case import load_case
from openresivent.core.runner import execute
from openresivent.plugins import load_plugins

ROOT = Path(__file__).resolve().parents[1]


def test_plugin_core_invariant(tmp_path, monkeypatch):
    # 临时入口元数据与模块仅写入测试临时目录，不修改已安装环境。
    source = (ROOT / "examples/plugin_example/src/orv_example_plugin/__init__.py").read_text(
        encoding="utf8"
    )
    for old, new in [
        ("示例设备来源", "临时设备来源"),
        ("示例报告章节", "临时报告章节"),
        ("示例规则包", "临时规则包"),
    ]:
        source = source.replace(old, new)
    (tmp_path / "orv_fake_plugin.py").write_text(source, encoding="utf8")
    dist = tmp_path / "orv_fake_plugin-0.1.dist-info"
    dist.mkdir()
    (dist / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: orv-fake-plugin\nVersion: 0.1\n", encoding="utf8"
    )
    (dist / "entry_points.txt").write_text(
        "[openresivent.plugins]\nfixture = orv_fake_plugin:register\n", encoding="utf8"
    )
    monkeypatch.setenv("PYTHONPATH", str(tmp_path) + os.pathsep + os.environ.get("PYTHONPATH", ""))
    path = ROOT / "cases/book/ch02/ex2-03.yaml"
    case = load_case(path)
    before = execute(case, path)
    frozen = json.dumps(before, sort_keys=True, allow_nan=False).encode()
    plugins = load_plugins()
    assert all(len(plugins[key]) for key in ("devices", "reports", "rules"))
    assert json.dumps(execute(case, path), sort_keys=True, allow_nan=False).encode() == frozen
    command = CliRunner().invoke(app, ["plugins"])
    assert command.exit_code == 0, command.exception
    assert "临时报告章节" in command.stdout
    from openresivent.device import read_package
    from openresivent.plugins import export_resource
    from openresivent.rules.engine import load_pack

    package = export_resource("devices", "临时设备来源", tmp_path / "device.orvdev")
    assert read_package(package)[1]["flow_m3_h"] == 300
    rules = export_resource("rules", "临时规则包", tmp_path / "rules.yaml")
    assert load_pack(rules)["id"] == "example"
    report = export_resource("reports", "临时报告章节", tmp_path / "report.md")
    assert "辅助分析" in report.read_text()
    assert execute(case, path) == before


def test_plugin_subprocess_error(monkeypatch):
    import subprocess

    class Failed:
        returncode = 1
        stdout = ""

    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: Failed())
    with pytest.raises(ValueError, match="插件加载失败"):
        load_plugins()
