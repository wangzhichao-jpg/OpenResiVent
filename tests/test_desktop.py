"""桌面回退、回环绑定和包内容红线。"""

import importlib.util
import sys
import time
from pathlib import Path

from typer.testing import CliRunner

from openresivent import desktop as desktop_module
from openresivent.cli import app

ROOT = Path(__file__).resolve().parents[1]


def test_fallback_browser_and_loopback(monkeypatch):
    calls = {}

    class Config:
        def __init__(self, app, **kwargs):
            calls["config"] = kwargs

    class Server:
        def __init__(self, config):
            self.started = False
            self.should_exit = False
            calls["server"] = self

        def run(self, sockets):
            calls["address"] = sockets[0].getsockname()
            self.started = True
            while not self.should_exit:
                time.sleep(0.001)

    monkeypatch.setattr(desktop_module.uvicorn, "Config", Config)
    monkeypatch.setattr(desktop_module.uvicorn, "Server", Server)
    monkeypatch.setitem(sys.modules, "webview", None)

    def opened(url):
        calls["url"] = url
        calls["server"].should_exit = True
        return True

    monkeypatch.setattr(desktop_module.webbrowser, "open", opened)
    desktop_module.desktop()
    assert calls["address"][0] == "127.0.0.1" and calls["address"][1] > 0
    assert calls["url"] == f"http://127.0.0.1:{calls['address'][1]}/"
    assert calls["config"]["host"] == "127.0.0.1"


def test_embedded_window_enables_save_dialog(monkeypatch):
    from types import SimpleNamespace

    class Server:
        def __init__(self, config):
            self.started = False
            self.should_exit = False

        def run(self, sockets):
            self.started = True
            while not self.should_exit:
                time.sleep(0.001)

    calls = []
    settings = {"ALLOW_DOWNLOADS": False}
    module = SimpleNamespace(
        settings=settings,
        create_window=lambda title, url: calls.append((settings["ALLOW_DOWNLOADS"], url)),
        start=lambda: None,
    )
    monkeypatch.setattr(desktop_module.uvicorn, "Config", lambda *args, **kwargs: None)
    monkeypatch.setattr(desktop_module.uvicorn, "Server", Server)
    monkeypatch.setitem(sys.modules, "webview", module)
    desktop_module.desktop()
    assert calls and calls[0][0] is True
    assert calls[0][1].startswith("http://127.0.0.1:")


def test_cli_desktop_invokes_launcher(monkeypatch):
    invoked = []
    monkeypatch.setattr(desktop_module, "desktop", lambda: invoked.append(True))
    result = CliRunner().invoke(app, ["desktop"])
    assert result.exit_code == 0 and invoked == [True]


def test_frozen_entry_defaults_to_desktop(monkeypatch):
    import runpy

    calls = []
    monkeypatch.setattr(desktop_module, "desktop", lambda: calls.append("desktop"))
    monkeypatch.setattr(sys, "argv", ["resivent-desktop"])
    runpy.run_path(str(ROOT / "packaging/desktop_entry.py"), run_name="__main__")
    assert calls == ["desktop"]


def test_packaging_zip_name_and_exclusions(tmp_path):
    import zipfile

    spec = importlib.util.spec_from_file_location(
        "build_desktop", ROOT / "packaging/build_desktop.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.zip_name("0.5.0rc3.dev0", "win32") == "OpenResiVent-0.5.0rc3.dev0-windows-x64.zip"
    assert module.zip_name("0.5.0rc3.dev0", "linux") == "OpenResiVent-0.5.0rc3.dev0-linux-x64.zip"
    bundle = tmp_path / "resivent-desktop"
    bundle.mkdir()
    (bundle / "resivent-desktop.exe").write_bytes(b"test")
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
    archive = module.make_zip(bundle, tmp_path / "output.zip")
    with zipfile.ZipFile(archive) as z:
        assert "resivent-desktop/resivent-desktop.exe" in z.namelist()
        assert "resivent-desktop/examples/household_example.yaml" in z.namelist()
    (bundle / "forbidden.epw").write_text("example")
    import pytest

    with pytest.raises(ValueError, match="禁止项"):
        module.make_zip(bundle, tmp_path / "bad.zip")


def test_exclusion_scan(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "build_desktop", ROOT / "packaging/build_desktop.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    (tmp_path / "_internal/openresivent/rules/packs/private").mkdir(parents=True)
    (tmp_path / "beijing.epw").write_text("not weather")
    assert len(module.prohibited(tmp_path)) >= 2
