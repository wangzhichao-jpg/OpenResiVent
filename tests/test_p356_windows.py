"""第二轮桌面反馈的跨平台回归；Windows 真机由 CI 验证。"""

import importlib.util
import json
import os
import sqlite3
from pathlib import Path, PureWindowsPath

import pytest
import yaml
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from openresivent.cli import app
from openresivent.sweep import output_lock, run_sweep

ROOT = Path(__file__).resolve().parents[1]


def test_exclusive_lock_rejects_second_sweep(tmp_path):
    """占锁期间的第二次扫描必须中文报错，释放后可重取。"""
    base = yaml.safe_load((ROOT / "cases/book/ch02/ex2-01.yaml").read_text(encoding="utf8"))
    spec = {
        "method": "factorial",
        "factors": {"occupants": {"values": [1, 2]}},
        "metrics": {"flow": "flow_m3_s"},
    }
    with (
        output_lock(tmp_path / ".sweep.lock"),
        pytest.raises(ValueError, match="输出目录正被另一扫描使用"),
    ):
        run_sweep(spec, base, tmp_path)
    assert run_sweep(spec, base, tmp_path, 1)["completed"] == 2


@pytest.mark.skipif(os.name == "nt", reason="Windows 使用原生 msvcrt 并由其他测试覆盖")
def test_windows_lock_without_fcntl(tmp_path, monkeypatch):
    """在非 Windows 上模拟 msvcrt 路径，真实互斥由 Windows 作业验证。"""
    import sys
    from types import SimpleNamespace

    import openresivent.sweep as sweep_module

    calls = []
    fake = SimpleNamespace(LK_NBLCK=1, LK_UNLCK=2, locking=lambda fd, mode, n: calls.append(mode))
    monkeypatch.setitem(sys.modules, "msvcrt", fake)
    monkeypatch.setitem(sys.modules, "fcntl", None)
    original = sweep_module.output_lock
    monkeypatch.setattr(sweep_module, "output_lock", lambda path: original(path, platform="nt"))
    base = yaml.safe_load((ROOT / "cases/book/ch02/ex2-01.yaml").read_text(encoding="utf8"))
    spec = {
        "method": "factorial",
        "factors": {"occupants": {"values": [1, 2]}},
        "metrics": {"flow": "flow_m3_s"},
    }
    assert run_sweep(spec, base, tmp_path, 1)["completed"] == 2
    assert calls == [fake.LK_NBLCK, fake.LK_UNLCK]


@pytest.mark.parametrize("failure", ["none", "open", "seek", "lock"])
def test_windows_lock_never_reads_or_writes(tmp_path, monkeypatch, failure):
    """强制锁可能拒绝读取；正常流程不得尝试读取或写入锁字节。"""
    import sys
    from types import SimpleNamespace

    class Guard:
        def __init__(self):
            self.calls = []

        def read(self, *_args):
            raise PermissionError("模拟其他进程已锁定字节，禁止读取")

        def write(self, *_args):
            raise PermissionError("模拟其他进程已锁定字节，禁止写入")

        def seek(self, offset):
            self.calls.append(("seek", offset))
            if failure == "seek":
                raise PermissionError("模拟定位失败")

        def fileno(self):
            return 17

        def close(self):
            self.calls.append(("close",))

    guard = Guard()

    def open_guard(_path, _mode):
        if failure == "open":
            raise PermissionError("模拟打开失败")
        return guard

    def locking(_fd, mode, count):
        guard.calls.append(("locking", mode, count))
        if failure == "lock" and mode == 1:
            raise PermissionError("模拟锁冲突")

    monkeypatch.setattr(Path, "open", open_guard)
    monkeypatch.setitem(
        sys.modules, "msvcrt", SimpleNamespace(LK_NBLCK=1, LK_UNLCK=2, locking=locking)
    )
    if failure == "none":
        with output_lock(tmp_path / "guard", platform="nt"):
            pass
        assert guard.calls == [
            ("seek", 0),
            ("locking", 1, 1),
            ("seek", 0),
            ("locking", 2, 1),
            ("close",),
        ]
    else:
        with (
            pytest.raises(ValueError, match="输出目录正被另一扫描使用"),
            output_lock(tmp_path / "guard", platform="nt"),
        ):
            pytest.fail("不应进入锁保护区")
        if failure != "open":
            assert guard.calls[-1] == ("close",)


@pytest.mark.parametrize("error_type", [PermissionError, RuntimeError])
def test_unlock_failure_preserves_original_exception(tmp_path, monkeypatch, error_type):
    import sys
    from types import SimpleNamespace

    def locking(_fd, mode, _count):
        if mode == 2:
            raise error_type("解锁失败")

    monkeypatch.setitem(
        sys.modules, "msvcrt", SimpleNamespace(LK_NBLCK=1, LK_UNLCK=2, locking=locking)
    )
    with (
        pytest.raises(RuntimeError, match="原始异常") as result,
        output_lock(tmp_path / "guard", platform="nt"),
    ):
        raise RuntimeError("原始异常")
    assert any("释放扫描锁" in note for note in result.value.__notes__)
    with (
        pytest.raises(error_type, match="解锁失败"),
        output_lock(tmp_path / "guard", platform="nt"),
    ):
        pass


def test_lock_across_processes(tmp_path):
    import subprocess
    import sys

    code = (
        "import sys; from openresivent.sweep import output_lock; "
        "lock=output_lock(sys.argv[1]); lock.__enter__(); "
        "print('locked',flush=True); sys.stdin.readline(); lock.__exit__(None,None,None)"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", code, str(tmp_path / ".sweep.lock")],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf8",
    )
    try:
        assert proc.stdout.readline().strip() == "locked"
        with (
            pytest.raises(ValueError, match="输出目录正被另一扫描使用"),
            output_lock(tmp_path / ".sweep.lock"),
        ):
            pass
    finally:
        proc.communicate(input="stop\n", timeout=15)
    assert proc.returncode == 0


def test_progress_uri_and_windows_drive(tmp_path):
    from openresivent.api import _sweep_jobs
    from openresivent.api import app as api

    assert (
        PureWindowsPath(r"C:\用户 文件\a#b\samples.sqlite3").as_uri()
        == "file:///C:/%E7%94%A8%E6%88%B7%20%E6%96%87%E4%BB%B6/a%23b/samples.sqlite3"
    )
    folder = tmp_path / "扫描 # %"
    folder.mkdir()
    with sqlite3.connect(folder / "samples.sqlite3") as db:
        db.execute("create table samples (id integer)")
        db.executemany("insert into samples values (?)", [(1,), (2,)])
    _sweep_jobs["p356"] = {"status": "running", "completed": 0, "total": 3, "output": str(folder)}
    try:
        assert TestClient(api).get("/sweep/p356").json()["completed"] == 2
    finally:
        del _sweep_jobs["p356"]


def test_check_errors_and_example(tmp_path):
    runner = CliRunner()
    paths = []
    for index, content in enumerate(
        ("base_case: a.yaml\nfactors: {}\nmetrics: {}\n", "", "a: [", "title: test\n")
    ):
        p = tmp_path / f"input{index}.yaml"
        p.write_text(content, encoding="utf8")
        paths.append(p)
    nested = yaml.safe_load(
        (ROOT / "cases/workflows/household_example.yaml").read_text(encoding="utf8")
    )
    del nested["ventilation"]["input"]["area_m2"]
    nested_path = tmp_path / "nested.yaml"
    nested_path.write_text(yaml.safe_dump(nested, allow_unicode=True), encoding="utf8")
    for p in [*paths, nested_path, tmp_path / "missing.yaml"]:
        result = runner.invoke(app, ["check", str(p), "--out", str(tmp_path / "out")])
        assert result.exit_code == 2, result.output
        assert "Traceback" not in result.output
        assert any(word in result.output for word in ("参数扫描定义", "输入", "读取", "必填字段"))
    assert "sweep" in runner.invoke(app, ["check", str(paths[0])]).output
    result = runner.invoke(
        app,
        [
            "check",
            str(ROOT / "cases/workflows/household_example.yaml"),
            "--out",
            str(tmp_path / "ok"),
        ],
    )
    assert result.exit_code == 0, result.output
    values = json.loads((tmp_path / "ok/result.json").read_text(encoding="utf8"))
    assert values["ventilation"]["design"] * 3600 == pytest.approx(194.0, abs=0.05)
    assert values["inverse"]["1.0"]["mechanical"]["value"] * 3600 == pytest.approx(175.6, abs=0.05)
    assert values["inverse"]["0.6"]["mechanical"]["value"] * 3600 == pytest.approx(211.7, abs=0.05)


def test_packaging_label_and_instructions(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "p356_packaging", ROOT / "packaging/build_desktop.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setenv("GITHUB_REF_TYPE", "tag")
    monkeypatch.setenv("GITHUB_REF_NAME", "desktop-v0.5.0rc3.dev6")
    assert module.build_label() == "dev6"
    assert (
        module.zip_name("0.5.0rc3.dev0", "win32", module.build_label())
        == "OpenResiVent-0.5.0rc3.dev0-build-dev6-windows-x64.zip"
    )
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    module.add_notices(bundle, "win32")
    text = (bundle / "使用说明.txt").read_text(encoding="utf8")
    for token in (
        "desktop-v0.5.0rc3.dev6",
        "powershell",
        " check ",
        " sweep ",
        ".docx",
        ".json",
        "载入随包示例",
    ):
        assert token in text
    assert (bundle / "examples/makeup_sweep.yaml").is_file()
    assert (bundle / "examples/makeup_base.yaml").is_file()
    monkeypatch.setenv("GITHUB_REF_TYPE", "branch")
    assert module.build_label() == ""
    assert (
        module.zip_name("0.5.0rc3.dev0", "win32", module.build_label())
        == "OpenResiVent-0.5.0rc3.dev0-windows-x64.zip"
    )


def test_windows_workflows_have_frozen_sweep_and_ci():
    if not (ROOT / ".github/workflows/ci.yml").is_file():
        pytest.skip("公开快照不包含私有构建工作流")
    workflow = yaml.load(
        (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf8"), Loader=yaml.BaseLoader
    )
    job = workflow["jobs"]["windows-tests"]
    assert job["runs-on"] == "windows-latest"
    assert job["steps"][0]["with"]["persist-credentials"] == "false"
    assert "test_p356_windows.py" in job["steps"][-1]["run"]
    assert any(step.get("uses", "").startswith("actions/setup-node@") for step in job["steps"])
    frontend = next(
        step for step in job["steps"] if step.get("name") == "安装前端依赖并运行前端回归"
    )
    assert "vite-node.mjs" in frontend["run"] and "npm run test" in frontend["run"]
    source = (ROOT / ".github/workflows/windows-desktop.yml").read_text(encoding="utf8")
    assert "packaging/windows_sweep_smoke.py" in source
    smoke = (ROOT / "packaging/windows_sweep_smoke.py").read_text(encoding="utf8")
    assert '"--workers",' in smoke and '"/sweep"' in smoke and "results.xlsx" in smoke
