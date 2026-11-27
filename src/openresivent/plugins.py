"""显式启用的插件注册：子进程收集纯数据，不向核心计算传入可变对象。"""

import json
import subprocess
import sys


def load_plugins(timeout: float = 10.0) -> dict:
    """子进程枚举已安装入口并返回设备来源、报告章节和规则包声明。

    插件是用户主动安装并执行的代码；子进程提供内存隔离，不是安全沙箱。
    """
    completed = subprocess.run(
        [sys.executable, "-m", "openresivent.plugin_worker"],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if completed.returncode:
        raise ValueError("插件加载失败，请核对已安装插件")
    if len(completed.stdout.encode("utf8")) > 1_000_000:
        raise ValueError("插件注册数据过大")
    value = json.loads(completed.stdout)
    if not isinstance(value, dict) or set(value) != {"devices", "reports", "rules"}:
        raise ValueError("插件注册数据无效")
    for category, items in value.items():
        if not isinstance(items, list) or len(items) > 1000:
            raise ValueError("插件注册数量无效")
        for item in items:
            if (
                not isinstance(item, dict)
                or set(item) != {"name", "content"}
                or not all(
                    isinstance(item[k], str) and 0 < len(item[k]) <= 10000
                    for k in ("name", "content")
                )
            ):
                raise ValueError(f"插件注册项无效: {category}")
    return value


def export_resource(category: str, name: str, output):
    """显式将注册的资源导出；设备包和规则包在写入前验证。"""
    import tempfile
    from pathlib import Path

    import yaml

    registry = load_plugins()
    if category not in registry:
        raise ValueError("未知插件资源类型")
    entries = [item for item in registry[category] if item["name"] == name]
    if len(entries) != 1:
        raise ValueError("插件资源不存在或名称重复")
    content = entries[0]["content"]
    output = Path(output)
    if category == "devices":
        from openresivent.device import pack, validate

        data = yaml.safe_load(content)
        if not isinstance(data, dict) or set(data) != {"manifest", "parameters"}:
            raise ValueError("设备资源格式无效")
        validate(data["manifest"], data["parameters"])
        with tempfile.TemporaryDirectory(prefix="orv-plugin-") as tmp:
            root = Path(tmp)
            (root / "manifest.yaml").write_text(
                yaml.safe_dump(data["manifest"], allow_unicode=True), encoding="utf8"
            )
            (root / "parameters.yaml").write_text(
                yaml.safe_dump(data["parameters"], allow_unicode=True), encoding="utf8"
            )
            return pack(root, output)
    if category == "rules":
        from openresivent.rules.engine import load_pack

        with tempfile.TemporaryDirectory(prefix="orv-plugin-") as tmp:
            path = Path(tmp) / "rules.yaml"
            path.write_text(content, encoding="utf8")
            load_pack(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(content, encoding="utf8")
    return output
