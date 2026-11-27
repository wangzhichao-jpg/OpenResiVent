"""中性设备参数包；签名仅证明字节来源，不代表认证或适用性。"""

import base64
import binascii
import hashlib
import json
import math
import os
import stat
import zipfile
from pathlib import Path

import yaml
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key, load_pem_public_key

MAX_MEMBER = 2_000_000
MAX_TOTAL = 4_100_000
MAX_MEMBERS = 3
FIELDS = {
    "flow_m3_h": ("m³/h", 0, None, False),
    "pressure_pa": ("Pa", 0, None, True),
    "efficiency": ("1", 0, 1, True),
    "leakage_m3_h": ("m³/h", 0, None, True),
    "sound_power_db": ("dB", 0, 200, True),
    "purification_m3_wh": ("m³/(W·h)", 0, None, True),
}
TYPES = {"新风机", "油烟机", "止回阀", "风机"}


def _number(value, key):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"参数 {key} 须为有限数值")
    _, low, high, inclusive = FIELDS[key]
    if value < low or (not inclusive and value == low) or (high is not None and value > high):
        raise ValueError(f"参数 {key} 超出范围")


def validate(manifest, parameters):
    """验证包元数据、SI 相关工程单位与参数取值。"""
    if not isinstance(manifest, dict) or set(manifest) != {
        "format_version",
        "device_type",
        "units",
        "test_conditions",
        "data_source",
    }:
        raise ValueError("设备清单字段不完整或未知")
    if manifest["format_version"] != 1 or manifest["device_type"] not in TYPES:
        raise ValueError("格式版本或设备类型无效")
    if not all(
        isinstance(manifest[k], str) and manifest[k].strip()
        for k in ("test_conditions", "data_source")
    ):
        raise ValueError("测试条件和数据来源不得为空")
    if (
        not isinstance(parameters, dict)
        or not parameters
        or not isinstance(manifest["units"], dict)
    ):
        raise ValueError("参数与单位须为非空映射")
    if set(parameters) != set(manifest["units"]):
        raise ValueError("参数与单位不一致")
    for key, value in parameters.items():
        if key not in FIELDS or manifest["units"][key] != FIELDS[key][0]:
            raise ValueError(f"未知参数或单位不匹配: {key}")
        if isinstance(value, list):
            if not value or len(value) > 10000:
                raise ValueError("参数数组长度无效")
            for item in value:
                _number(item, key)
        else:
            _number(value, key)
    if (
        isinstance(parameters.get("flow_m3_h"), list)
        and isinstance(parameters.get("pressure_pa"), list)
        and len(parameters["flow_m3_h"]) != len(parameters["pressure_pa"])
    ):
        raise ValueError("风量与风压曲线长度不一致")


def read_package(path: Path):
    """读取受限 ZIP，拒绝重复成员、路径穿越及过大内容。"""
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        names = [x.filename for x in entries]
        if len(names) != len(set(names)) or set(names) not in (
            {"manifest.yaml", "parameters.yaml"},
            {"manifest.yaml", "parameters.yaml", "signature.json"},
        ):
            raise ValueError("设备包成员无效")
        if (
            len(entries) > MAX_MEMBERS
            or sum(x.file_size for x in entries) > MAX_TOTAL
            or any(
                x.file_size > MAX_MEMBER or x.is_dir() or stat.S_ISLNK(x.external_attr >> 16)
                for x in entries
            )
        ):
            raise ValueError("设备包成员过大、过多或存在符号链接")
        manifest_bytes, parameter_bytes = (
            archive.read("manifest.yaml"),
            archive.read("parameters.yaml"),
        )
        signature = archive.read("signature.json") if "signature.json" in names else None
    manifest = yaml.safe_load(manifest_bytes)
    parameters = yaml.safe_load(parameter_bytes)
    validate(manifest, parameters)
    return manifest, parameters, manifest_bytes, parameter_bytes, signature


def _members(manifest_bytes, parameter_bytes):
    return [
        {"path": name, "sha256": hashlib.sha256(content).hexdigest()}
        for name, content in sorted(
            {"manifest.yaml": manifest_bytes, "parameters.yaml": parameter_bytes}.items()
        )
    ]


def _message(members, signer):
    return b"ORVDEV-1\x00" + json.dumps(
        {"members": members, "signer": signer},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf8")


def _write(path, manifest_bytes, parameter_bytes, signature=None):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.yaml", manifest_bytes)
        archive.writestr("parameters.yaml", parameter_bytes)
        if signature is not None:
            archive.writestr("signature.json", signature)


def pack(directory: Path, output: Path):
    """由清单和参数文件打包，默认不签名。"""
    m, p = (directory / "manifest.yaml").read_bytes(), (directory / "parameters.yaml").read_bytes()
    validate(yaml.safe_load(m), yaml.safe_load(p))
    output.parent.mkdir(parents=True, exist_ok=True)
    _write(output, m, p)
    return output


def sign(package: Path, key_path: Path, signer: str, output: Path):
    """以本地 PEM 私钥离线签名；私钥不写入包。"""
    if not signer.strip() or len(signer) > 200:
        raise ValueError("签发方名称无效")
    _, _, m, p, _ = read_package(package)
    key = load_pem_private_key(key_path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise TypeError("需要 Ed25519 私钥")
    members = _members(m, p)
    signature = key.sign(_message(members, signer))
    envelope = json.dumps(
        {
            "signer": signer,
            "members": members,
            "signature": base64.b64encode(signature).decode("ascii"),
        },
        ensure_ascii=False,
        sort_keys=True,
    ).encode("utf8")
    _write(output, m, p, envelope)
    return output


def pack_product_result(result: dict, output: Path, test_conditions: str, data_source: str):
    """将检测处理结果中的显热效率导出为未签名设备包。"""
    manifest = {
        "format_version": 1,
        "device_type": "新风机",
        "units": {"efficiency": "1"},
        "test_conditions": test_conditions,
        "data_source": data_source,
    }
    parameters = {"efficiency": result["sensible"]}
    validate(manifest, parameters)
    output.parent.mkdir(parents=True, exist_ok=True)
    _write(
        output,
        yaml.safe_dump(manifest, allow_unicode=True).encode(),
        yaml.safe_dump(parameters).encode(),
    )
    return output


def verify(package: Path, trust_path: Path | None = None) -> str:
    """验证签名；信任列表缺失默认为空，不改变参数。"""
    _, _, m, p, signature = read_package(package)
    if signature is None:
        return "未签名"
    try:
        envelope = json.loads(signature)
        if (
            set(envelope) != {"signer", "members", "signature"}
            or not isinstance(envelope["signer"], str)
            or envelope["members"] != _members(m, p)
        ):
            return "签名无效"
        name = envelope["signer"]
        signed = base64.b64decode(envelope["signature"], validate=True)
        if len(signed) != 64:
            return "签名无效"
    except (ValueError, TypeError, UnicodeError, binascii.Error):
        return "签名无效"
    trust = trust_path or Path(
        os.environ.get(
            "ORV_TRUSTED_SIGNERS", Path.home() / ".config/openresivent/trusted_signers.yaml"
        )
    )
    listing = yaml.safe_load(trust.read_text(encoding="utf8")) if trust.is_file() else {}
    if not isinstance(listing, dict):
        raise TypeError("信任列表须为签发方到 PEM 公钥的映射")
    if name not in listing:
        return "签发方不在信任列表"
    try:
        public = load_pem_public_key(listing[name].encode("utf8"))
        if not isinstance(public, Ed25519PublicKey):
            return "签名无效"
        public.verify(signed, _message(envelope["members"], name))
    except (ValueError, TypeError, InvalidSignature):
        return "签名无效"
    return f"已验签（签发方：{name}）"
