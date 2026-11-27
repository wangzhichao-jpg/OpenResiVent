"""案例包往返与边界。"""

import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from openresivent.api import app
from openresivent.case_bundle import export_case, import_case
from openresivent.cli import app as cli
from openresivent.core.case import load_case

ROOT = Path(__file__).resolve().parents[1]


def test_roundtrip_and_ui(tmp_path):
    source = ROOT / "cases/book/ch02/ex2-03.yaml"
    bundle = export_case(source, tmp_path / "test.orvcase")
    result = import_case(bundle, tmp_path / "imported")
    with zipfile.ZipFile(bundle) as z:
        assert result == json.loads(z.read("result.json"))
        assert set(z.namelist()) == {"case.yaml", "result.json", "report.md", "versions.json"}
        for name in z.namelist():
            assert str(Path.home()).encode() not in z.read(name)
    assert (
        CliRunner()
        .invoke(cli, ["import-case", str(bundle), "--out", str(tmp_path / "cli")])
        .exit_code
        == 0
    )
    response = TestClient(app).post("/export-case", json=load_case(source).model_dump(mode="json"))
    assert response.status_code == 200, response.text
    assert response.content.startswith(b"PK")


def test_bundle_with_device_reference(tmp_path):
    import yaml

    from openresivent.device import pack

    manifest = {
        "format_version": 1,
        "device_type": "油烟机",
        "units": {"flow_m3_h": "m³/h"},
        "test_conditions": "示例工况",
        "data_source": "示例数据",
    }
    (tmp_path / "manifest.yaml").write_text(
        yaml.safe_dump(manifest, allow_unicode=True), encoding="utf8"
    )
    (tmp_path / "parameters.yaml").write_text("flow_m3_h: 300\n")
    pack(tmp_path, tmp_path / "device.orvdev")
    obj = load_case(ROOT / "cases/book/ch05/ex5-07.yaml").model_dump(mode="json")
    obj["input"]["device_package"] = "device.orvdev"
    casefile = tmp_path / "case.yaml"
    casefile.write_text(yaml.safe_dump(obj, allow_unicode=True), encoding="utf8")
    bundle = export_case(casefile, tmp_path / "bundle.orvcase")
    assert import_case(bundle, tmp_path / "imported")
    assert (tmp_path / "imported/device.orvdev").is_file()


def test_private_text_paths_and_username(monkeypatch):
    from openresivent.case_bundle import _private_check

    monkeypatch.setattr("getpass.getuser", lambda: "syntheticuser")
    for value in ("/tmp/secret", r"C:\\Users\\sample\\file", "syntheticuser"):
        with pytest.raises(ValueError):
            _private_check(value)
    _private_check("https://example.invalid/sample")


def test_reject_tamper_and_paths(tmp_path):
    source = ROOT / "cases/book/ch02/ex2-03.yaml"
    bundle = export_case(source, tmp_path / "test.orvcase")
    with zipfile.ZipFile(bundle) as z:
        files = {name: z.read(name) for name in z.namelist()}
    files["result.json"] = b"{}"
    bad = tmp_path / "bad.orvcase"
    with zipfile.ZipFile(bad, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    with pytest.raises(ValueError, match="重算"):
        import_case(bad, tmp_path / "result")
    assert not (tmp_path / "result").exists()
    with zipfile.ZipFile(bad, "a") as z:
        z.writestr("../escape", "x")
    with pytest.raises(ValueError, match="成员"):
        import_case(bad, tmp_path / "result")
