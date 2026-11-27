"""算例执行命令行。"""

import json
from pathlib import Path
from typing import Annotated

import typer

from openresivent import __version__
from openresivent.core.case import load_case
from openresivent.core.console import configure_console
from openresivent.core.provenance import activity_data_path, parameter_data_path, provenance
from openresivent.core.runner import execute
from openresivent.report.markdown import render
from openresivent.ventrate.calculation import co2_flow

configure_console()

app = typer.Typer(help="住宅通风计算工具", no_args_is_help=True, invoke_without_command=True)
device_app = typer.Typer(help="设备参数包")
app.add_typer(device_app, name="device")


@device_app.command("pack")
def device_pack(directory: Path, out: Annotated[Path, typer.Option("--out")]):
    """从目录生成未签名设备参数包。"""
    from openresivent.device import pack

    typer.echo(str(pack(directory, out)))


@device_app.command("from-product")
def device_from_product(
    case_path: Path,
    out: Annotated[Path, typer.Option("--out")],
    conditions: Annotated[str, typer.Option("--conditions")],
    source: Annotated[str, typer.Option("--source")],
):
    """直接运行产品检测算例，将显热效率导出为未签名设备包。"""
    from openresivent.device import pack_product_result

    case = load_case(case_path)
    if case.module != "product_test":
        raise typer.BadParameter("需要产品检测算例")
    result, _ = execute(case, case_path)
    typer.echo(str(pack_product_result(result["exchange"], out, conditions, source)))


@device_app.command("verify")
def device_verify(package: Path):
    """使用本机信任列表校验设备包。"""
    from openresivent.device import verify

    typer.echo(verify(package))


@device_app.command("sign")
def device_sign(
    package: Path,
    key: Annotated[Path, typer.Option("--key")],
    signer: Annotated[str, typer.Option("--signer")],
    out: Annotated[Path, typer.Option("--out")],
):
    """离线签发；私钥只在本机读取。"""
    from openresivent.device import sign

    typer.echo(str(sign(package, key, signer, out)))


@app.callback()
def main(
    version: Annotated[bool, typer.Option("--version", is_eager=True, help="显示版本号")] = False,
):
    """住宅通风计算与校核。"""
    if version:
        typer.echo(__version__)
        raise typer.Exit()


@app.command()
def version():
    """输出软件版本。"""
    typer.echo(__version__)


@app.command()
def run(case_path: Path, out: Annotated[Path, typer.Option("--out")]):
    """执行 YAML 算例，将 JSON 和 Markdown 写入 out 目录。"""
    case = load_case(case_path)
    if case.module == "co2":
        data = case.input
        generation = float(data["occupants"]) * float(data["co2_l_h_person"]) * 1e-3 / 3600
        result = {
            "flow_m3_s": co2_flow(
                generation,
                float(data["co2_outdoor_ppm"]) * 1e-6,
                float(data["co2_limit_ppm"]) * 1e-6,
            )
        }
        packs = {"JGJT440-2018": "2018"}
    else:
        result, packs = execute(case, case_path)
    data_files = {"co2_activity.yaml": activity_data_path()} if case.module == "ventrate" else {}
    if case.module in ("energy_erv", "energy_control", "vav_comparison"):
        from openresivent.energy.examples import weather_files

        data_files.update({f"{city}.epw": path for city, path in weather_files().items()})
    if case.module == "natural_cooling":
        from os import environ

        data_files["guangzhou.epw"] = Path(environ["ORV_WEATHER_DIR"]) / "guangzhou.epw"
    if case.module == "duct_network":
        data_files["duct_fittings.yaml"] = parameter_data_path("duct_fittings.yaml")
    if case.module == "health_pah":
        data_files["pah_tef.yaml"] = parameter_data_path("pah_tef.yaml")
        data_files["exposure_defaults.yaml"] = parameter_data_path("exposure_defaults.yaml")
    if case.module in ("tracer", "air_age") and "csv" in case.input:
        data_files[case.input["csv"]] = case_path.parent / case.input["csv"]
    output = {"id": case.meta.id, **result, "provenance": provenance(case_path, packs, data_files)}
    markdown = render(case.meta.title, case.module, case.input, result)
    if "device_package" in case.input:
        from openresivent.device import verify

        device_path = Path(case.input["device_package"])
        if not device_path.is_absolute():
            device_path = case_path.parent / device_path
        markdown += "\n\n设备参数来源：" + verify(device_path) + "\n"
    parts = case_path.resolve().parts
    if "cases" in parts and "book" in parts and case_path.parent.name.startswith("ch"):
        from openresivent.report.book import render_book

        appendix = out / ".appendix"
        appendix.mkdir(parents=True, exist_ok=True)
        (appendix / f"{case.meta.id}.md").write_text(markdown, encoding="utf8")
        markdown = render_book(
            case.meta.title, case.meta.id, case_path.parent.name, markdown, result, case.input
        )
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{case.meta.id}.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    (out / f"{case.meta.id}.md").write_text(markdown, encoding="utf8")


@app.command()
def report(
    case_path: Path,
    format: Annotated[str, typer.Option("--format")] = "docx",
    out: Annotated[Path, typer.Option("--out")] = Path("build/reports"),
    type: Annotated[str, typer.Option("--type")] = "design",
):
    """根据算例生成设计、竖井或验收运维报告。"""
    if format != "docx":
        raise typer.BadParameter("目前仅支持 docx")
    from openresivent.report.docx_report import generate

    case = load_case(case_path)
    if type == "design":
        path = generate(case_path, out / f"{case.meta.id}.docx")
    elif type in ("shaft", "commissioning"):
        from openresivent.report.special_reports import generate_special

        path = generate_special(case_path, out / f"{case.meta.id}.docx", type)
    else:
        raise typer.BadParameter("报告类型须为 design、shaft 或 commissioning")
    typer.echo(str(path))


@app.command()
def check(
    case_path: Path,
    out: Annotated[Path, typer.Option("--out")] = Path("build/household-check"),
):
    """执行一户校核 JSON/YAML 并生成结果与合并 DOCX。"""
    import yaml
    from pydantic import ValidationError

    from openresivent.household_check import HouseholdCheck, calculate, result_json, save_report

    try:
        raw = yaml.safe_load(case_path.read_text(encoding="utf8"))
        if isinstance(raw, dict) and any(key in raw for key in ("base_case", "factors", "metrics")):
            typer.echo(
                "这是参数扫描定义，请使用 resivent-desktop.exe sweep 定义文件 --out 输出目录",
                err=True,
            )
            raise typer.Exit(2)
        data = HouseholdCheck.model_validate(raw)
    except (OSError, UnicodeError):
        typer.echo("无法读取输入文件，请检查文件路径和 UTF-8 编码。", err=True)
        raise typer.Exit(2) from None
    except yaml.YAMLError:
        typer.echo("输入不是有效的 JSON 或 YAML，请检查文件格式。", err=True)
        raise typer.Exit(2) from None
    except ValidationError as exc:
        fields = sorted({".".join(map(str, issue["loc"])) or "根节点" for issue in exc.errors()})
        typer.echo("一户校核输入格式或字段无效：" + "、".join(fields), err=True)
        raise typer.Exit(2) from None
    try:
        result = calculate(data)
    except KeyError as exc:
        typer.echo(f"一户校核缺少必填字段：{exc.args[0]}", err=True)
        raise typer.Exit(2) from None
    except (ValueError, TypeError, ArithmeticError):
        typer.echo("一户校核输入的字段类型、范围或工况无效，请检查输入。", err=True)
        raise typer.Exit(2) from None
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(result_json(result), encoding="utf8")
    save_report(data, result, out / "report.docx")
    typer.echo(str(out / "report.docx"))


@app.command()
def sweep(
    definition: Path,
    out: Annotated[Path, typer.Option("--out")],
    workers: Annotated[int, typer.Option("--workers")] = 1,
):
    """执行 YAML 参数扫描，结果写入指定本地目录并可断点续算。"""
    import yaml

    from openresivent.sweep import run_sweep

    spec = yaml.safe_load(definition.read_text(encoding="utf8"))
    base_path = (definition.parent / spec["base_case"]).resolve()
    base = yaml.safe_load(base_path.read_text(encoding="utf8"))
    typer.echo(json.dumps(run_sweep(spec, base, out, workers), ensure_ascii=False))


@app.command("plugins")
def plugins_command():
    """显式加载已安装插件并列出扩展声明。"""
    from openresivent.plugins import load_plugins

    typer.echo(json.dumps(load_plugins(), ensure_ascii=False, indent=2))


@app.command("plugin-resource")
def plugin_resource(category: str, name: str, out: Annotated[Path, typer.Option("--out")]):
    """显式导出已注册设备包、报告章节或规则包。"""
    from openresivent.plugins import export_resource

    typer.echo(str(export_resource(category, name, out)))


@app.command("export-case")
def export_case_command(case_path: Path, out: Annotated[Path, typer.Option("--out")]):
    """将算例、计算结果与引用设备包导出。"""
    from openresivent.case_bundle import export_case

    typer.echo(str(export_case(case_path, out)))


@app.command("import-case")
def import_case_command(bundle: Path, out: Annotated[Path, typer.Option("--out")]):
    """校验并重算案例包，再导入空目录。"""
    from openresivent.case_bundle import import_case

    import_case(bundle, out)
    typer.echo(str(out))


@app.command()
def desktop():
    """启动本机桌面窗口；缺少窗口组件时使用浏览器。"""
    from openresivent.desktop import desktop as launch

    launch()


@app.command()
def serve(
    host: Annotated[str, typer.Option("--host")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port")] = 8765,
):
    """启动本地 API；非本机监听需要用户显式指定。"""
    import uvicorn

    uvicorn.run("openresivent.api:app", host=host, port=port)


if __name__ == "__main__":
    app()
