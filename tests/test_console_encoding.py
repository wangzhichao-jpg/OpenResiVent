"""模拟西文控制台，确保命令和打包输出使用 UTF-8。"""

import io
import json
import os
import subprocess
import sys
from pathlib import Path

from openresivent.core.console import configure_console

ROOT = Path(__file__).resolve().parents[1]


def test_console_reconfigure_and_fallback(monkeypatch):
    class Stream:
        def __init__(self):
            self.calls = []

        def reconfigure(self, **kwargs):
            self.calls.append(kwargs)

    first, second = Stream(), Stream()
    with monkeypatch.context() as context:
        context.setattr(sys, "stdout", first)
        context.setattr(sys, "stderr", second)
        configure_console()
    assert first.calls == second.calls == [{"encoding": "utf-8", "errors": "replace"}]

    class Unsupported:
        def reconfigure(self, **kwargs):
            raise io.UnsupportedOperation("不可重配置")

    with monkeypatch.context() as context:
        context.setattr(sys, "stdout", Unsupported())
        context.setattr(sys, "stderr", object())
        configure_console()


def test_cp1252_console_entrypoints(tmp_path):
    env = os.environ.copy()
    env["PYTHONUTF8"] = "0"
    env["PYTHONIOENCODING"] = "cp1252:strict"
    env["PYTHONPATH"] = str(ROOT / "src")
    cli = Path(sys.executable).parent / ("resivent.exe" if sys.platform == "win32" else "resivent")
    out = tmp_path / "result"
    commands = [
        [str(cli), "--help"],
        [str(cli), "--version"],
        [
            str(cli),
            "check",
            str(ROOT / "cases/workflows/household_example.yaml"),
            "--out",
            str(out),
        ],
        [sys.executable, str(ROOT / "packaging/desktop_entry.py"), "--help"],
    ]
    stderr_probe = subprocess.run(
        [
            sys.executable,
            "-c",
            'import openresivent.cli; import sys; print("错误输出", file=sys.stderr)',
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        check=False,
    )
    assert stderr_probe.returncode == 0 and "错误输出" in stderr_probe.stderr.decode("utf8")
    for command in commands:
        result = subprocess.run(command, cwd=tmp_path, env=env, capture_output=True, check=False)
        assert result.returncode == 0, result.stderr.decode("utf8", errors="replace")
        assert b"UnicodeEncodeError" not in result.stderr
        result.stdout.decode("utf8")
        result.stderr.decode("utf8")
    assert (
        abs(
            json.loads((out / "result.json").read_text(encoding="utf8"))["ventilation"]["design"]
            * 3600
            - 194
        )
        < 0.01
    )

    bundle = tmp_path / "中文目录/dist/resivent-desktop"
    for name in (
        "LICENSE",
        "THIRD_PARTY_NOTICES",
        "使用说明.txt",
        "examples/household_example.yaml",
    ):
        target = bundle / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("示例", encoding="utf8")
    (bundle / "licenses").mkdir()
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "packaging/build_desktop.py"),
            "--dist",
            str(bundle.parent),
            "--zip-only",
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode("utf8", errors="replace")
    assert "中文目录" in result.stdout.decode("utf8")
    failed = subprocess.run(
        [
            sys.executable,
            str(ROOT / "packaging/build_desktop.py"),
            "--dist",
            str(tmp_path / "不存在"),
            "--zip-only",
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        check=False,
    )
    assert failed.returncode != 0
    assert "桌面目录不存在" in failed.stderr.decode("utf8")
    assert b"UnicodeEncodeError" not in failed.stderr
