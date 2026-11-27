"""构建 onedir 本地测试目录与可选 zip；不上传或发布。"""

import argparse
import importlib.metadata
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def prohibited(bundle: Path) -> list[str]:
    """扫描私有规则、书稿、气象文件和 ContamX；不依赖文件扩展名大小写。"""
    bad = []
    for path in bundle.rglob("*"):
        parts = [p.lower() for p in path.relative_to(bundle).parts]
        name = path.name.lower()
        if (
            ("private" in parts and "packs" in parts)
            or any(p in ("release_v1.0", "references", "contamx", "book") for p in parts)
            or name.endswith((".epw", ".ddy", ".stat"))
            or "contamx" in name
        ):
            bad.append(str(path.relative_to(bundle)))
    return bad


def build_label() -> str:
    """仅标签构建携带可安全用于文件名的构建标识。"""
    if os.environ.get("GITHUB_REF_TYPE") != "tag":
        return ""
    ref = os.environ.get("GITHUB_REF_NAME", "")
    if not re.fullmatch(r"desktop-v[A-Za-z0-9._-]+", ref):
        raise ValueError("构建标签格式无效")
    match = re.search(r"[.-](dev\d+)$", ref)
    return match.group(1) if match else ref


def zip_name(version: str, platform: str, label: str = "") -> str:
    """版本和目标平台 → 中性压缩包名称，不改变软件版本。"""
    target = "windows" if platform == "win32" else "linux"
    suffix = f"-build-{label}" if platform == "win32" and label else ""
    return f"OpenResiVent-{version}{suffix}-{target}-x64.zip"


def add_notices(bundle: Path, platform: str):
    """将示例、使用说明及实际安装包中的许可文本加入目录。"""
    shutil.copy2(ROOT / "LICENSE", bundle / "LICENSE")
    shutil.copy2(ROOT / "THIRD_PARTY_NOTICES", bundle / "THIRD_PARTY_NOTICES")
    examples = bundle / "examples"
    examples.mkdir(exist_ok=True)
    shutil.copy2(
        ROOT / "cases/workflows/household_example.yaml", examples / "household_example.yaml"
    )
    for name in ("makeup_sweep.yaml", "makeup_base.yaml"):
        shutil.copy2(ROOT / "cases/studies" / name, examples / name)
    if platform == "win32":
        label = build_label()
        text = (
            (f"构建标签：{os.environ['GITHUB_REF_NAME']}\n" if label else "")
            + "解压整个目录后双击 resivent-desktop.exe 启动桌面界面。首次运行若出现 SmartScreen 提示，核验来源与 SHA256 后可选择“更多信息 → 仍要运行”。"
            "\n在程序目录的地址栏输入 powershell 并回车，打开 PowerShell。"
            "\n.\\resivent-desktop.exe check .\\examples\\household_example.yaml --out .\\results"
            "\n.\\resivent-desktop.exe sweep .\\examples\\makeup_sweep.yaml --out .\\sweep-results --workers 2"
            "\n界面可点击“载入随包示例”。Word 报告是 .docx，算例数据是 .json（不是报告）。"
            "\n关闭窗口或在终端按 Ctrl+C 退出；服务无认证，勿暴露公网。示例数据非实测。\n"
        )
    else:
        text = "解压整个目录后运行 ./resivent-desktop 启动；命令行使用 serve 或 check。默认仅监听 127.0.0.1:8765，Ctrl+C 退出；勿暴露公网。示例数据非实测。\n"
    (bundle / "使用说明.txt").write_text(text, encoding="utf8")
    license_root = bundle / "licenses"
    for dist in importlib.metadata.distributions():
        name = re.sub(r"[^A-Za-z0-9_.-]", "_", dist.metadata.get("Name", "unknown"))
        for entry in dist.files or ():
            leaf = Path(str(entry)).name
            if not re.match(r"^(licen[sc]e|copying|notice)(\.|$)", leaf, re.IGNORECASE):
                continue
            source = Path(dist.locate_file(entry))
            if source.is_file() and not source.is_symlink() and source.stat().st_size <= 2_000_000:
                relative = Path(str(entry))
                if relative.is_absolute() or ".." in relative.parts:
                    continue
                dest = license_root / "python" / name / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, dest)
    modules = ROOT / "web/node_modules"
    if modules.is_dir():
        for source in modules.rglob("*"):
            if (
                source.is_file()
                and not source.is_symlink()
                and re.match(r"^(licen[sc]e|copying|notice)(\.|$)", source.name, re.IGNORECASE)
                and source.stat().st_size <= 2_000_000
            ):
                dest = license_root / "frontend" / source.relative_to(modules)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, dest)
    if not license_root.is_dir() or not any(license_root.rglob("*")):
        raise ValueError("未找到依赖许可文本")


def make_zip(bundle: Path, destination: Path):
    """检查排除项后打包目录；不覆盖不相关文件。"""
    bad = prohibited(bundle)
    if bad:
        raise ValueError("打包内容包含禁止项：" + ", ".join(bad))
    required = ["LICENSE", "THIRD_PARTY_NOTICES", "使用说明.txt", "examples/household_example.yaml"]
    if (
        any(not (bundle / name).is_file() for name in required)
        or not (bundle / "licenses").is_dir()
    ):
        raise ValueError("许可、使用说明或示例文件缺失")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(
        destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
    ) as archive:
        for path in sorted(bundle.rglob("*")):
            if path.is_symlink():
                target = path.resolve(strict=True)
                if not target.is_relative_to(bundle.resolve()) or not target.is_file():
                    raise ValueError(f"不允许越界或目录符号链接: {path}")
                archive.write(target, (Path(bundle.name) / path.relative_to(bundle)).as_posix())
            elif path.is_file():
                archive.write(path, (Path(bundle.name) / path.relative_to(bundle)).as_posix())
    return destination


def main():
    from openresivent.core.console import configure_console

    configure_console()
    parser = argparse.ArgumentParser()
    parser.add_argument("--dist", type=Path, default=ROOT / "build/desktop-dist")
    parser.add_argument("--zip", action="store_true", help="同时生成本地测试压缩包")
    parser.add_argument("--zip-only", action="store_true", help="仅为已检查的目录生成测试压缩包")
    args = parser.parse_args()
    if args.zip_only:
        from openresivent import __version__

        bundle = args.dist / "resivent-desktop"
        if not bundle.is_dir():
            raise SystemExit("桌面目录不存在")
        print(make_zip(bundle, args.dist / zip_name(__version__, sys.platform, build_label())))
        return
    web = ROOT / "build/web"
    if not (web / "index.html").is_file():
        raise SystemExit("请先构建前端")
    work = ROOT / "build/desktop-build"
    spec = ROOT / "build/desktop-spec"
    spec.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--name",
        "resivent-desktop",
        "--distpath",
        str(args.dist),
        "--workpath",
        str(work),
        "--specpath",
        str(spec),
        "--paths",
        str(ROOT / "src"),
        "--collect-submodules",
        "openresivent",
        "--collect-data",
        "docx",
        "--exclude-module",
        "openresivent.rules.packs.private",
        "--exclude-module",
        "openresivent.network.contamx",
        "--exclude-module",
        "setuptools",
    ]
    # 测试和浏览器原型可能预先准备运行时；桌面包不带该运行时。
    staging = ROOT / "build/desktop-web"
    if staging.exists():
        shutil.rmtree(staging)
    shutil.copytree(web, staging, ignore=shutil.ignore_patterns("pyodide", "*.wasm", "*.whl"))
    pairs = [(staging, "openresivent/web")]
    pairs.extend(
        (x, "openresivent/rules/packs")
        for x in sorted((ROOT / "src/openresivent/rules/packs").glob("*.yaml"))
    )
    pairs.extend((x, "openresivent/data") for x in sorted((ROOT / "data").glob("*.yaml")))
    for source, dest in pairs:
        cmd.extend(["--add-data", f"{source}{os.pathsep}{dest}"])
    cmd.append(str(ROOT / "packaging/desktop_entry.py"))
    subprocess.run(cmd, check=True, cwd=ROOT)
    # PyInstaller 将 Python 模块压进 PYZ，文件名扫描本身无法发现内部模块。
    from PyInstaller.archive.readers import ZlibArchiveReader

    archive = ZlibArchiveReader(str(work / "resivent-desktop" / "PYZ-00.pyz"))
    forbidden_modules = [
        name
        for name in archive.toc
        if "contamx" in name.lower() or name.startswith("openresivent.rules.packs.private")
    ]
    if forbidden_modules:
        raise SystemExit("模块归档包含禁止项：" + ", ".join(forbidden_modules))
    bundle = args.dist / "resivent-desktop"
    # python-docx 基于 parts/../templates 构造路径；即使模块在 PYZ，parts 目录也必须存在。
    parts = bundle / "_internal/docx/parts"
    parts.mkdir(parents=True, exist_ok=True)
    (parts / ".keep").write_text("用于定位文档模板。\n", encoding="utf8")
    add_notices(bundle, sys.platform)
    executable = bundle / (
        "resivent-desktop.exe" if sys.platform == "win32" else "resivent-desktop"
    )
    if not executable.is_file():
        raise SystemExit("桌面可执行文件缺失")
    bad = prohibited(bundle)
    if bad:
        raise SystemExit("打包内容包含禁止项：\n" + "\n".join(bad))
    if args.zip:
        from openresivent import __version__

        archive_path = make_zip(
            bundle, args.dist / zip_name(__version__, sys.platform, build_label())
        )
        print(f"本地测试压缩包：{archive_path}")
    size = sum(p.stat().st_size for p in bundle.rglob("*") if p.is_file())
    print(f"打包检查通过：{bundle}，文件合计 {size} 字节；仅用于本机冒烟，不发布。")


if __name__ == "__main__":
    main()
