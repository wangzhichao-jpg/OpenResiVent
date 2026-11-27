"""设备参数包及验签中立性测试。"""

import base64
import json
import zipfile
from pathlib import Path

import pytest
import yaml
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from typer.testing import CliRunner

from openresivent.cli import app
from openresivent.core.case import load_case
from openresivent.core.runner import execute
from openresivent.device import pack, pack_product_result, read_package, sign, validate, verify

ROOT = Path(__file__).resolve().parents[1]


def test_signatures_and_invariant(tmp_path, monkeypatch):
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
    unsigned = pack(tmp_path, tmp_path / "unsigned.orvdev")
    assert verify(unsigned, tmp_path / "absent.yaml") == "未签名"
    key = Ed25519PrivateKey.generate()
    private = tmp_path / "local.pem"
    private.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    signed = sign(unsigned, private, "示例签发方", tmp_path / "signed.orvdev")
    assert verify(signed, tmp_path / "absent.yaml") == "签发方不在信任列表"
    public = (
        key.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )
    trust = tmp_path / "trust.yaml"
    trust.write_text(yaml.safe_dump({"示例签发方": public}, allow_unicode=True))
    monkeypatch.setenv("ORV_TRUSTED_SIGNERS", str(trust))
    assert verify(signed) == "已验签（签发方：示例签发方）"
    m, p, mb, pb, sig = read_package(signed)
    assert m == manifest and p["flow_m3_h"] == 300
    tampered = tmp_path / "tampered.orvdev"
    with zipfile.ZipFile(tampered, "w") as archive:
        archive.writestr("manifest.yaml", mb)
        archive.writestr("parameters.yaml", pb.replace(b"300", b"301"))
        archive.writestr("signature.json", sig)
    assert verify(tampered) == "签名无效"
    with zipfile.ZipFile(tampered, "w") as archive:
        archive.writestr("manifest.yaml", mb + b"\n")
        archive.writestr("parameters.yaml", pb)
        archive.writestr("signature.json", sig)
    assert verify(tampered) == "签名无效"
    original = json.loads(sig)
    original["members"].append({"path": "hidden", "sha256": "0" * 64})
    with zipfile.ZipFile(tampered, "w") as archive:
        archive.writestr("manifest.yaml", mb)
        archive.writestr("parameters.yaml", pb)
        archive.writestr("signature.json", json.dumps(original))
    assert verify(tampered) == "签名无效"
    case = load_case(ROOT / "cases/book/ch05/ex5-07.yaml")
    a = case.model_copy(deep=True)
    a.input["device_package"] = str(unsigned)
    b = case.model_copy(deep=True)
    b.input["device_package"] = str(signed)
    assert execute(a, ROOT / "cases/book/ch05/ex5-07.yaml") == execute(
        b, ROOT / "cases/book/ch05/ex5-07.yaml"
    )
    assert CliRunner().invoke(app, ["device", "verify", str(signed)]).exit_code == 0
    assert base64.b64decode(json.loads(sig)["signature"])
    from docx import Document

    from openresivent.report.docx_report import document_text, generate

    for value, expected in ((unsigned, "未签名"), (signed, "已验签（签发方：示例签发方）")):
        obj = case.model_dump(mode="json")
        obj["input"]["device_package"] = str(value)
        casefile = tmp_path / "case.yaml"
        casefile.write_text(yaml.safe_dump(obj, allow_unicode=True), encoding="utf8")
        result = generate(casefile, tmp_path / "report.docx")
        assert expected in document_text(Document(result))
        command = CliRunner().invoke(app, ["run", str(casefile), "--out", str(tmp_path / "run")])
        assert command.exit_code == 0, command.exception
        assert expected in (tmp_path / "run" / (case.meta.id + ".md")).read_text()


@pytest.mark.parametrize("signed", [False, True])
@pytest.mark.parametrize(
    "kind", ["extra", "duplicate", "absolute", "parent", "symlink", "oversize", "count", "total"]
)
def test_hostile_archives(tmp_path, monkeypatch, signed, kind):
    path = tmp_path / "bad.orvdev"
    if kind == "oversize":
        monkeypatch.setattr("openresivent.device.MAX_MEMBER", 1)
    if kind == "total":
        monkeypatch.setattr("openresivent.device.MAX_TOTAL", 1)
    if kind == "count":
        monkeypatch.setattr("openresivent.device.MAX_MEMBERS", 1)
    with zipfile.ZipFile(path, "w") as z:
        info = zipfile.ZipInfo("manifest.yaml")
        if kind == "symlink":
            info.create_system = 3
            info.external_attr = 0o120777 << 16
        z.writestr(info, "xx")
        z.writestr("parameters.yaml", "x")
        if signed:
            z.writestr("signature.json", "{}")
        if kind == "duplicate":
            with pytest.warns(UserWarning):
                z.writestr("manifest.yaml", "x")
        elif kind in ("extra", "absolute", "parent"):
            name = {"extra": "extra", "absolute": "/abs", "parent": "../outside"}[kind]
            z.writestr(name, "x")
    with pytest.raises(ValueError):
        read_package(path)


def test_fan_valve_and_product_workflow(tmp_path):
    def make(kind, params, units):
        (tmp_path / "manifest.yaml").write_text(
            yaml.safe_dump(
                {
                    "format_version": 1,
                    "device_type": kind,
                    "units": units,
                    "test_conditions": "示例工况",
                    "data_source": "示例数据",
                },
                allow_unicode=True,
            ),
            encoding="utf8",
        )
        (tmp_path / "parameters.yaml").write_text(yaml.safe_dump(params), encoding="utf8")
        return pack(tmp_path, tmp_path / f"{kind}.orvdev")

    fan = make(
        "新风机", {"flow_m3_h": 500, "pressure_pa": 400}, {"flow_m3_h": "m³/h", "pressure_pa": "Pa"}
    )
    casefile = ROOT / "cases/book/ch04/ex4-08.yaml"
    case = load_case(casefile)
    case.input["device_package"] = str(fan)
    assert "fan_operating_point" in execute(case, casefile)[0]
    valve = make("止回阀", {"leakage_m3_h": 4}, {"leakage_m3_h": "m³/h"})
    casefile = ROOT / "cases/studies/shaft_base.yaml"
    case = load_case(casefile)
    case.input["device_package"] = str(valve)
    assert execute(case, casefile)[0]["floors"]
    result = CliRunner().invoke(
        app,
        [
            "device",
            "from-product",
            str(ROOT / "cases/book/ch04/ex4-13.yaml"),
            "--out",
            str(tmp_path / "product.orvdev"),
            "--conditions",
            "示例工况",
            "--source",
            "示例数据",
        ],
    )
    assert result.exit_code == 0, result.exception
    assert verify(tmp_path / "product.orvdev") == "未签名"


def test_product_efficiency_reused(tmp_path, monkeypatch):
    import openresivent.energy.examples as energy
    from openresivent.core.case import Case

    package = pack_product_result({"sensible": 0.6}, tmp_path / "unit.orvdev", "示例", "示例")
    monkeypatch.setattr(
        energy, "run_energy_example", lambda kind, data: {"efficiency": data["sensible_efficiency"]}
    )
    case = Case.model_validate(
        {
            "meta": {"id": "sample", "title": "示例"},
            "module": "energy_erv",
            "input": {"device_package": str(package)},
        }
    )
    assert execute(case, tmp_path / "case.yaml")[0]["efficiency"] == 0.6


@pytest.mark.parametrize(
    "changes, params",
    [
        ({"format_version": 9}, {"flow_m3_h": 300}),
        ({"device_type": "其他"}, {"flow_m3_h": 300}),
        ({"test_conditions": ""}, {"flow_m3_h": 300}),
        ({"units": {"flow_m3_h": "错误单位"}}, {"flow_m3_h": 300}),
        ({"units": {}}, {"flow_m3_h": 300}),
        ({}, {"flow_m3_h": 0}),
        ({}, {"flow_m3_h": float("inf")}),
        ({}, {"flow_m3_h": True}),
        ({}, {"flow_m3_h": []}),
        ({}, {"flow_m3_h": [10, -1]}),
    ],
)
def test_invalid_manifest_and_parameters(changes, params):
    manifest = {
        "format_version": 1,
        "device_type": "油烟机",
        "units": {"flow_m3_h": "m³/h"},
        "test_conditions": "示例",
        "data_source": "示例",
    }
    manifest.update(changes)
    with pytest.raises(ValueError):
        validate(manifest, params)


def test_invalid_signature_envelopes(tmp_path):
    manifest = {
        "format_version": 1,
        "device_type": "油烟机",
        "units": {"flow_m3_h": "m³/h"},
        "test_conditions": "示例",
        "data_source": "示例",
    }
    mb = yaml.safe_dump(manifest, allow_unicode=True).encode()
    pb = b"flow_m3_h: 300\n"
    archive = tmp_path / "sample.orvdev"
    for content in (b"not json", b"{}", b'{"signer": 123, "signature": "x", "members": []}'):
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("manifest.yaml", mb)
            z.writestr("parameters.yaml", pb)
            z.writestr("signature.json", content)
        assert verify(archive) == "签名无效"


def test_invalid_and_product(tmp_path):
    with pytest.raises(ValueError):
        validate(
            {
                "format_version": 1,
                "device_type": "新风机",
                "units": {"efficiency": "1"},
                "test_conditions": "示例",
                "data_source": "示例",
            },
            {"efficiency": 1.1},
        )
    path = pack_product_result(
        {"sensible": 0.5}, tmp_path / "result.orvdev", "示例工况", "示例数据"
    )
    assert verify(path) == "未签名"
