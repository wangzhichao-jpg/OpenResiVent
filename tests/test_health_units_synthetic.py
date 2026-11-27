"""健康风险单位和边界的合成测试；所有数值均为虚构。"""

import math

import pytest

from openresivent.health.risk import (
    chronic_daily_intake,
    dose_hazard_quotient,
    exposure_factor,
    hazard_quotient,
    icr,
    lifetime_cancer_risk,
    risk_category,
    teq,
)


def test_synthetic_independent_units_and_seven_functions():
    # 合成浓度：1 µg/m³ = 1e-9 kg/m³；1 mg/m³ = 1e-6 kg/m³。
    c1, c2 = 2 * 1e-9, 3 * 1e-9
    expected_teq = 2e-9 * 0.5 + 3e-9 * 1.0
    assert teq(
        {"synthetic_a": c1, "synthetic_b": c2}, {"synthetic_a": 0.5, "synthetic_b": 1}
    ) == pytest.approx(expected_teq, rel=1e-12, abs=0)
    # 合成暴露时长：720 min/d = 12 h/d；365 d/year，20 y。
    resident_expected = (720 / 60) / 24 * (180 / 365) * (20 / 20)
    lifetime_expected = (720 / 60) / 24 * (180 / 365) * (20 / 70)
    resident = exposure_factor(12, 180, 20, 20)
    lifetime = exposure_factor(12, 180, 20, 70)
    assert resident == pytest.approx(resident_expected, rel=1e-12)
    assert lifetime == pytest.approx(lifetime_expected, rel=1e-12)
    assert lifetime != pytest.approx(resident)
    # 合成 IUR: (µg/m³)^-1 数值转 (kg/m³)^-1 须乘1e9。
    synthetic_iur_si = 2e-6 * 1e9
    assert icr(c1, synthetic_iur_si, lifetime) == pytest.approx(
        2e-9 * 2e3 * lifetime_expected, rel=1e-12, abs=0
    )
    ref = 0.004 * 1e-6  # mg/m³ → kg/m³
    assert hazard_quotient(c1, ref, resident) == pytest.approx(
        (2e-9 / (0.004e-6)) * resident_expected, rel=1e-12
    )
    rate = 0.72 / 3600  # m³/h → m³/s
    expected_cdi = 2e-9 * (0.72 / 3600) / 60 * resident_expected
    cdi = chronic_daily_intake(c1, rate, 60, resident)
    assert cdi == pytest.approx(expected_cdi, rel=1e-12, abs=0)
    # 参考剂量从每一天转为每秒；斜率因子做相反换算。
    ref_dose_si = 1e-8 / 86400
    slope_si = 3e4 * 86400
    assert dose_hazard_quotient(cdi, ref_dose_si) == pytest.approx(
        expected_cdi / (1e-8 / 86400), rel=1e-12
    )
    assert lifetime_cancer_risk(cdi, slope_si) == pytest.approx(
        expected_cdi * (3e4 * 86400), rel=1e-12, abs=0
    )


@pytest.mark.parametrize(
    ("function", "args", "exception"),
    [
        (teq, ({"x": -1}, {"x": 1}), ValueError),
        (teq, ({"x": 1}, {"x": -1}), ValueError),
        (teq, ({"x": 1}, {}), KeyError),
        (exposure_factor, (-1, 1, 1, 1), ValueError),
        (exposure_factor, (25, 1, 1, 1), ValueError),
        (exposure_factor, (1, 366, 1, 1), ValueError),
        (exposure_factor, (1, 1, 2, 1), ValueError),
        (exposure_factor, (1, 1, 0, 0), ValueError),
        (icr, (-1, 1, 1), ValueError),
        (icr, (1, -1, 1), ValueError),
        (icr, (1, 1, 1.01), ValueError),
        (hazard_quotient, (1, 0), ValueError),
        (hazard_quotient, (1, 1, -0.1), ValueError),
        (chronic_daily_intake, (1, 1, 0, 1), ValueError),
        (chronic_daily_intake, (1, -1, 1, 1), ValueError),
        (dose_hazard_quotient, (1, 0), ValueError),
        (lifetime_cancer_risk, (1, -1), ValueError),
        (risk_category, (-1,), ValueError),
    ],
)
def test_synthetic_rejected_outside_valid_range(function, args, exception):
    with pytest.raises(exception):
        function(*args)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
@pytest.mark.parametrize(
    ("function", "args", "index"),
    [(exposure_factor, (1, 1, 1, 1), i) for i in range(4)]
    + [(icr, (1, 1, 0.5), i) for i in range(3)]
    + [(hazard_quotient, (1, 1, 0.5), i) for i in range(3)]
    + [(chronic_daily_intake, (1, 1, 1, 0.5), i) for i in range(4)]
    + [(dose_hazard_quotient, (1, 1), i) for i in range(2)]
    + [(lifetime_cancer_risk, (1, 1), i) for i in range(2)]
    + [(risk_category, (1,), 0)],
)
def test_synthetic_nonfinite_scalar_rejected(function, args, index, bad):
    values = list(args)
    values[index] = bad
    with pytest.raises(ValueError):
        function(*values)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
@pytest.mark.parametrize("field", ["concentration", "factor"])
def test_synthetic_nonfinite_component_rejected(bad, field):
    concentrations = {"x": 1.0}
    factors = {"x": 1.0}
    (concentrations if field == "concentration" else factors)["x"] = bad
    with pytest.raises(ValueError):
        teq(concentrations, factors)


def test_synthetic_upstream_completeness_and_units_remain_caller_responsibility():
    # 通用TEQ允许任意组分数；论文特定的完整组分清单须在上游独立验证。
    expected = {"synthetic_a", "synthetic_b", "synthetic_c"}
    observed = {"synthetic_a": 1e-9, "synthetic_b": 2e-9}
    assert set(observed) != expected
    assert teq(observed, {"synthetic_a": 1, "synthetic_b": 1}) == pytest.approx(
        3e-9, rel=1e-12, abs=0
    )
    # 内核仅接受SI数值，不携带单位；未知单位不能靠数值猜，应在上游拒绝。
    with pytest.raises(TypeError):
        icr("2 µg/m³", 1, 0.5)
