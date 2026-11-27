"""将完整演算压缩为书稿正文；完整资料独立留存供复核。"""

import re

from openresivent import __version__
from openresivent.core.book_refs import equation_label


def _publication_sources(text: str, chapter: str, case_id: str) -> str:
    """将内部文献代号转为 BK-14 后所在章的文献编号。"""
    sources = {
        "ch03": {"11": "文献[8]", "12": "文献[9]", "13": "文献[7]"},
        "ch04": {"1": "文献[14]", "2": "文献[18]", "4": "文献[16]"},
    }

    def replace(match):
        ident = match.group(1)
        try:
            return sources[chapter][ident]
        except KeyError as exc:
            raise ValueError(f"{case_id} 存在尚未核实的文献代号：{ident}") from exc

    text = re.sub(r"论文\s*(\d+)", replace, text)
    if case_id == "ex4-02":
        text = text.replace("论文图11", "文献[14]图11")
    if re.search(r"示例\s*A\d+", text):
        raise ValueError(f"{case_id} 存在内部算例代号")
    return text


def render_book(
    title: str, case_id: str, chapter: str, full: str, result: dict, inputs: dict | None = None
) -> str:
    """生成四段式正文。详细演算原样进入附录，不修改求解结果。"""
    lines = full.splitlines()
    try:
        start = next(
            i for i, x in enumerate(lines) if x.strip() == "| 参数 | 符号 | 数值 | 单位 | 来源 |"
        )
    except StopIteration as exc:
        raise ValueError(f"{case_id} 缺少输入参数表") from exc
    end = start
    while end < len(lines) and lines[end].lstrip().startswith("|"):
        end += 1
    table_lines = lines[start:end]
    if case_id == "ex4-13":
        omitted = ("| 原风机风量 |", "| 原风机压力 |", "| 原风机功率 |", "| 转速比 |")
        table_lines = [line for line in table_lines if not line.startswith(omitted)]
    table = "\n".join(table_lines)
    if case_id == "ex4-13":
        table = table.replace("假设，需作者确认", "示例值，需作者确认")
    # 摘出结果表的关键行；详细逐路径/逐层中间结果留在完整附录。
    highlights = []
    i = end
    while i + 1 < len(lines):
        if lines[i].lstrip().startswith("|") and re.match(r"^\|[\s:|\-]+\|$", lines[i + 1].strip()):
            headers = [x.strip() for x in lines[i].strip().strip("|").split("|")]
            i += 2
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                if i + 1 < len(lines) and re.match(r"^\|[\s:|\-]+\|$", lines[i + 1].strip()):
                    break
                rows.append([x.strip() for x in lines[i].strip().strip("|").split("|")])
                i += 1
            detailed = any(
                x in headers[0] for x in ("路径", "房间", "楼层", "管段", "气密性", "积尘")
            )
            if detailed and len(rows) > 2:
                rows = [rows[0], rows[-1]]
            valid_rows = [row for row in rows if len(row) == len(headers)]
            if valid_rows:
                highlights.append(
                    "| "
                    + " | ".join(headers)
                    + " |\n"
                    + "| "
                    + " | ".join("---" for _ in headers)
                    + " |\n"
                    + "\n".join("| " + " | ".join(row) + " |" for row in valid_rows)
                )
            continue
        i += 1
    core = []
    clauses = []
    on_clause = False
    skip_detail = False
    for line in lines[end:]:
        text = line.strip()
        if text.startswith("|"):
            continue
        if re.match(r"\*\*第[一二三四五六七八九十]+步", text):
            on_clause = "条文" in text
            continue
        if "条文判定：" in text or "本例不涉及条文判定" in text:
            if "不涉及条文" not in text:
                clauses.append(text.replace("条文判定：", ""))
            continue
        if text in ("各路径代入：", "各管段计算结果：", "逐层计算结果："):
            skip_detail = True
            continue
        if skip_detail and (text.startswith(("- 卧室", "$Q_B", "甲醛散发量"))):
            continue
        if skip_detail and not text:
            skip_detail = False
            continue
        if on_clause and text.startswith("- "):
            clauses.append(text)
            continue
        if ("满足" in text or "不满足" in text) and re.search(r"GB/T|JGJ/T|GB |标准|条文", text):
            clauses.append(text)
            continue
        if on_clause and not text:
            on_clause = False
            continue
        if text.startswith("### "):
            continue
        core.append(line)
    # 正文只保留首个房间或路径作为代入示例，其余完整明细留在附录。
    filtered = []
    seen = set()
    discard_continuation = False
    for line in core:
        match = re.match(r"^-\s*(卧室|路径)\s*\d+\s*[：:]", line.strip())
        if match:
            kind = match.group(1)
            discard_continuation = kind in seen
            seen.add(kind)
            if discard_continuation:
                continue
        elif discard_continuation:
            if line.startswith("  ") or not line.strip():
                continue
            discard_continuation = False
        filtered.append(line)
    core = filtered
    calc = "\n".join(core).strip()
    # 保存原有计算主线，结果摘要只引用原演算中明确的结果语句。
    candidates = [
        x.strip()
        for x in core
        if x.strip()
        and re.search(r"结果|设计风量|风机风量|全户设计|工作点|中和面", x)
        and re.search(r"\d", x)
    ]
    if not candidates:
        candidates = [
            x.strip() for x in core if re.search(r"\d", x) and not x.strip().startswith("$$")
        ][-1:]
    summary = "\n\n".join(candidates[-3:]) if candidates else "计算所得各项结果见完整演算附录。"
    if highlights:
        summary = "\n\n".join(highlights)
    if case_id == "ex3-01":
        # 该例的串联开口等效面积式沿用书稿已有编号；不改变网络求解数值。
        calc += "\n\n" + (
            r"$$(C_d A_{eq})^{-2}=\sum_i(C_{d,i}A_i)^{-2}"
            + rf" \qquad {equation_label('cross_opening')}$$"
        )
        links = inputs["links"]
        effective_area = (
            sum((float(link["discharge"]) * float(link["area_m2"])) ** -2 for link in links) ** -0.5
        )
        total_pressure = sum(float(flow["delta_p"]) for flow in result["flows"])
        volume = sum(
            float(zone.get("volume_m3", 0))
            for zone in inputs["zones"].values()
            if not zone.get("fixed", False)
        )
        flow = abs(float(result["flows"][0]["volume_flow"]))
        summary += (
            f"\n\n总风压差 $\\Delta P_{{total}}={total_pressure:.2f}$ Pa，"
            f"等效流通能力 $C_d A_{{eq}}={effective_area:.3f}$ m²；"
            f"两房总容积 {volume:g} m³，换气次数为 {flow * 3600 / volume:.1f} h$^{{-1}}$。"
        )
    if case_id == "ex4-13":
        e, p, checks = result["exchange"], result["purification"], result["selection_checks"]
        calc = (
            "按干空气质量流量及进、排风状态计算温度与焓交换效率；以名义值为基准计算风量和功率比，再以风量、过滤效率及输入功率计算净化能效。"
            + "\n\n"
            + r"$$\eta_s=\dot m_s(T_s-T_o)/[\dot m_{min}(T_e-T_o)],\quad \eta_t=\dot m_s(h_s-h_o)/[\dot m_{min}(h_e-h_o)]$$"
        )
        summary = (
            f"温度交换效率 {e['sensible'] * 100:.2f}%（名义 {inputs['nominal_sensible'] * 100:.1f}%），焓交换效率 {e['total'] * 100:.2f}%（名义 {inputs['nominal_total'] * 100:.1f}%）。"
            + "\n\n"
            + f"检测示例风量 {inputs['test_flow_m3_h']:.1f} m³/h（名义 {inputs['nominal_flow_m3_h']:.1f} m³/h）；输入功率 {inputs['test_power_w']:.1f} W（名义 {inputs['nominal_power_w']:.1f} W）。"
            + "\n\n"
            + f"PM2.5 净化能效 {p['value_m3_wh']:.2f} m³/(W·h)，{p['grade']}。"
        )
        yes = lambda key: "满足" if checks[key] else "不满足"
        season = "制热" if inputs["season"] == "heating" else "制冷"
        clauses = [
            f"{season}示例按书稿限值比较：温度效率大于 {checks['season_limits']['sensible'] * 100:g}%：{yes('sensible_season')}，焓效率大于 {checks['season_limits']['total'] * 100:g}%：{yes('total_season')}；风量不小于名义值 95%：{yes('flow_nominal')}，功率不大于名义值 110%：{yes('power_nominal')}。",
            f"焓效率与名义值 90% 比较：{yes('total_nominal')}；温度效率与名义值 90% 的比较仅为示例，适用标准条件待核。净化能效依 JGJ/T 440-2018 第5.2.6条作单项示例，不能代替产品认证。",
        ]
    if case_id == "ex4-14":
        calc = (
            f"阻力增至初始值两倍时取临界积尘 {inputs['critical_dust_g']:g} g；每天运行 {inputs['daily_hours']:g} h，捕集效率取 {inputs['capture_efficiency']:g}，平均风量按初末风量的算术平均近似。"
            + "\n\n"
            + r"$$T=10^6M/(C_{PM10}\overline QEt),\quad \overline Q=(Q_0+Q_1)/2$$"
            + f"\n\n平均风量 {result['mean_flow_m3_s'] * 3600:.2f} m³/h。"
        )
        lines = [
            "| 气候区 | 代表城市 | 供暖季室外 PM10 均值（μg/m³） | 供暖季新风负荷增量 | 单次滤网使用周期 |",
            "|---|---|---:|---:|---:|",
        ]
        for city in result["literature_cities"]:
            lines.append(
                f"| {city['climate']} | {city['city']} | {city['pm10_ug_m3']} | {city['load_increase_percent']}% | {city['days']} 天 |"
            )
        lines.append("| 参考工况：年均 PM10 恒定 | — | 20 / 90 | — | 约 218 / 49 天 |")
        values = "、".join(f"{c} μg/m³：{v / 86400:.1f} 天" for c, v in result["period_s"].items())
        summary = (
            "\n".join(lines)
            + "\n\n三城市为论文2表5的供暖季逐时动态模拟，参考工况为论文2图9的端点，不能将两种模型混同。质量守恒简化计算五档："
            + values
            + "。"
        )
    if case_id == "ex5-07":
        threshold = next(iter(result["scenarios"].values()))["opening"]["threshold_pa"]
        calc = (
            f"采用多区稳态质量平衡；围护缝隙按幂律、室内门缝和自然补风口按孔口计算。油烟机及新风按理想定风量，{threshold:g} Pa 为示例提示阈值，不是燃气安全合格限值。\n\n"
            r"$$\sum_j \dot m_{ij}=0,\quad Q=C|\Delta p|^n,\quad C=(n_{50}V/3600)/50^n$$"
        )
        if inputs:
            volume = float(inputs["volume_m3"])
            coeffs = "、".join(
                f"n₅₀={n:g} h⁻¹ 时 {float(n) * volume / 3600 / 50**0.65:.7g}"
                for n in inputs["n50_per_h"]
            )
            calc += f"\n\n代入 V={volume:g} m³、n=0.65：总缝隙系数为 {coeffs} m³/(s·Pa⁰·⁶⁵)，按房间均分。"
        calc += "\n\n**敏感性说明：** 比较两档气密性及补风位置，其他条件保持不变。"
        ns = list(result["scenarios"])
        main = [
            "| 方案 | " + " | ".join(f"n₅₀={n} h⁻¹" for n in ns) + " |",
            "|---|" + "---:|" * len(ns),
        ]
        counter = [
            "| 反例 | " + " | ".join(f"n₅₀={n} h⁻¹" for n in ns) + " |",
            "|---|" + "---:|" * len(ns),
        ]
        labels = {
            "no_makeup": "无补风",
            "interlock": "新风联锁",
            "opening_kitchen": "厨房自然补风",
            "mechanical_kitchen": "厨房机械补风",
        }
        for key, label in labels.items():
            values = []
            for n in ns:
                val = result["scenarios"][n][key]
                values.append(f"{val['pressures_pa'][val['gas_zone']]:.3f} Pa")
            main.append("| " + label + " | " + " | ".join(values) + " |")
        if "minimum_makeup" in result:
            main.append(
                "| 所需最小机械补风量 | "
                + " | ".join(
                    f"{result['minimum_makeup'][n]['mechanical']['value'] * 3600:.2f} m³/h"
                    for n in ns
                )
                + " |"
            )
            main.append(
                "| 所需最小自然补风口面积 | "
                + " | ".join(
                    f"{result['minimum_makeup'][n]['opening']['value'] * 10000:.2f} cm²" for n in ns
                )
                + " |"
            )
        counter.append(
            "| 起居室自然补风口 | "
            + " | ".join(
                f"{result['scenarios'][n]['opening']['pressures_pa'][result['scenarios'][n]['opening']['gas_zone']]:.3f} Pa"
                for n in ns
            )
            + " |"
        )
        summary = (
            "主方案（厨房相对室外压力）：\n\n"
            + "\n".join(main)
            + "\n\n反例：补风口不在厨房（厨房相对室外压力）。\n\n"
            + "\n".join(counter)
            + f"\n\n提示阈值为 {threshold:g} Pa；反算压力容差 0.01 Pa，机械补风与自然开口分别单独计算，不叠加。厨房机械补风方案应核实实际设备能力，不能以计算替代现场安全验证。"
        )
    if "design" in result and "fan" in result and isinstance(result["design"], (int, float)):
        summary = f"全户设计风量 {result['design'] * 3600:.4g} m³/h，风机风量 {result['fan'] * 3600:.4g} m³/h。"
    # 结果段已呈现的完整文字不再重复放入计算段；公式保留。
    result_lines = {
        line.strip()
        for line in summary.splitlines()
        if len(line.strip()) >= 12 and not line.lstrip().startswith("|")
    }
    calc = "\n".join(
        line
        for line in calc.splitlines()
        if line.strip() not in result_lines or line.lstrip().startswith("$$")
    ).strip()
    rendered = (
        (
            "\n\n".join(
                [
                    "**已知条件**",
                    f"根据{title}给定条件计算，输入参数如下。",
                    table,
                    "**计算**",
                    calc or "按输入条件进行计算，详细过程见附录。",
                    "**结果**",
                    summary,
                    "**条文对照**",
                    "\n".join(clauses) if clauses else "本例不涉及条文对照。",
                    "完整演算见软件文档。",
                    f"本算例由 OpenResiVent v{__version__} 计算，算例文件 cases/book/{chapter}/{case_id}.yaml",
                ]
            )
            + "\n"
        )
        .replace("书稿原文", "本书")
        .replace("书稿", "本书")
    )
    # 书稿正文沿用全书 m²、m³、s² 单位体例；其他上下标使用数学排版。
    for original, replacement in (
        ("示例值，需作者确认", "示例设定"),
        ("假设，需作者确认", "示例设定"),
        ("示例值需作者确认", "示例设定"),
        ("均需作者确认", "均为示例设定"),
        ("CO₂", "CO$_2$"),
        ("n₅₀", "$n_{50}$"),
        ("⁻¹", "$^{-1}$"),
        ("⁰·⁶⁵", "$^{0.65}$"),
    ):
        rendered = rendered.replace(original, replacement)
    return _publication_sources(rendered, chapter, case_id)
