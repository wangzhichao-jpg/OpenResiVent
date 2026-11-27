"""中性案例包：输入、设备包、结果、报告和版本；导入前严格校验。"""

import getpass
import json
import re
import stat
import tempfile
import zipfile
from pathlib import Path

import yaml

from openresivent import __version__
from openresivent.core.case import Case, load_case
from openresivent.core.runner import execute
from openresivent.report.markdown import render
from openresivent.ventrate.calculation import co2_flow

MAX_TOTAL = 8_000_000


def _private_check(text):
    username = getpass.getuser()
    if re.search(
        r"""(?:^|[\s"'=])/(?!/)[^\s"']+|[A-Za-z]:\\{1,2}(?:[^\s"']+)""", text, re.IGNORECASE
    ):
        raise ValueError("输入包含本机路径，请先去标识")
    if len(username) >= 3 and re.search(
        r"(?<![\w])" + re.escape(username) + r"(?![\w])", text, re.IGNORECASE
    ):
        raise ValueError("输入包含本机用户名，请先去标识")


def _compute(case, path):
    if case.module == "co2":
        d = case.input
        return {
            "flow_m3_s": co2_flow(
                float(d["occupants"]) * float(d["co2_l_h_person"]) * 1e-3 / 3600,
                float(d["co2_outdoor_ppm"]) * 1e-6,
                float(d["co2_limit_ppm"]) * 1e-6,
            )
        }, {"JGJT440-2018": "2018"}
    return execute(case, path)


def _check_module(case):
    if case.module not in (
        "co2",
        "ventrate",
        "dwelling_pressure",
        "makeup_design",
        "shaft",
        "duct_network",
    ):
        raise ValueError("此模块暂不支持案例打包")


def export_case(source: Path, output: Path):
    """将算例和相对设备引用封装；发现本机路径或用户名时拒绝。"""
    case = load_case(source)
    _check_module(case)
    values = case.model_dump(mode="json")
    device_bytes = None
    if "device_package" in values["input"]:
        from openresivent.device import read_package

        raw = Path(values["input"]["device_package"])
        path = raw if raw.is_absolute() else source.parent / raw
        manifest, params, _, _, signature = read_package(path)
        _private_check(json.dumps([manifest, params], ensure_ascii=False))
        if signature is not None:
            _private_check(signature.decode("utf8"))
        device_bytes = path.read_bytes()
        values["input"]["device_package"] = "device.orvdev"
    _private_check(json.dumps(values, ensure_ascii=False))
    with tempfile.TemporaryDirectory(prefix="orv-case-") as tmp:
        root = Path(tmp)
        path = root / "case.yaml"
        path.write_text(yaml.safe_dump(values, allow_unicode=True, sort_keys=True), encoding="utf8")
        if device_bytes is not None:
            (root / "device.orvdev").write_bytes(device_bytes)
        normalized = Case.model_validate(values)
        result, packs = _compute(normalized, path)
        result_bytes = (
            json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        ).encode()
        metadata = json.dumps(
            {"software_version": __version__, "rule_packs": packs}, ensure_ascii=False, indent=2
        ).encode()
        report_text = render(case.meta.title, case.module, normalized.input, result)
        if device_bytes is not None:
            from openresivent.device import verify

            report_text += "\n设备参数来源：" + verify(root / "device.orvdev") + "\n"
        report = report_text.encode()
        _private_check(result_bytes.decode())
        _private_check(report.decode())
        output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("case.yaml", path.read_bytes())
            z.writestr("result.json", result_bytes)
            z.writestr("report.md", report)
            z.writestr("versions.json", metadata)
            if device_bytes is not None:
                z.writestr("device.orvdev", device_bytes)
    return output


def import_case(bundle: Path, destination: Path):
    """拒绝异常成员，重算并逐项对比后再写入空目标目录。"""
    required = {"case.yaml", "result.json", "report.md", "versions.json"}
    with zipfile.ZipFile(bundle) as z:
        entries = z.infolist()
        names = [x.filename for x in entries]
        if (
            len(names) != len(set(names))
            or set(names) not in (required, required | {"device.orvdev"})
            or sum(x.file_size for x in entries) > MAX_TOTAL
            or any(
                x.is_dir() or stat.S_ISLNK(x.external_attr >> 16) or x.file_size > MAX_TOTAL
                for x in entries
            )
        ):
            raise ValueError("案例包成员异常")
        contents = {name: z.read(name) for name in names}
    for name in required:
        _private_check(contents[name].decode("utf8"))
    raw = yaml.safe_load(contents["case.yaml"])
    case = Case.model_validate(raw)
    _check_module(case)
    ref = case.input.get("device_package")
    if (ref is None) != ("device.orvdev" not in contents) or (
        ref is not None and ref != "device.orvdev"
    ):
        raise ValueError("设备引用无效")
    expected = json.loads(contents["result.json"])
    with tempfile.TemporaryDirectory(prefix="orv-import-") as tmp:
        root = Path(tmp)
        path = root / "case.yaml"
        path.write_bytes(contents["case.yaml"])
        if ref:
            from openresivent.device import read_package

            (root / ref).write_bytes(contents[ref])
            manifest, params, _, _, signature = read_package(root / ref)
            _private_check(json.dumps([manifest, params], ensure_ascii=False))
            if signature is not None:
                _private_check(signature.decode("utf8"))
        actual, packs = _compute(case, path)
        if actual != expected:
            raise ValueError("案例包重算与原结果不同")
        versions = json.loads(contents["versions.json"])
        if packs != versions["rule_packs"]:
            raise ValueError("规则包版本不一致")
    if destination.exists() and (not destination.is_dir() or any(destination.iterdir())):
        raise ValueError("目标目录必须为空")
    destination.mkdir(parents=True, exist_ok=True)
    for name, data in contents.items():
        (destination / name).write_bytes(data)
    return actual
