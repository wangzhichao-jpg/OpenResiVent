"""数值有限性合成回归：所有数值均为虚构，不代表实际测量。"""

import math
import sys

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


@pytest.mark.parametrize(
    ("function", "args", "expected"),
    [
        (teq, ({"a": 2e-9, "b": 3e-9}, {"a": 0.5, "b": 1.0}), 4e-9),
        (exposure_factor, (12, 180, 20, 20), 12 / 24 * 180 / 365),
        (exposure_factor, (12, 180, 20, 70), 12 / 24 * 180 / 365 * 20 / 70),
        (icr, (2e-9, 2e3, 0.5), 2e-9 * 2e3 * 0.5),
        (hazard_quotient, (2e-9, 4e-9, 0.5), 2e-9 * 0.5 / 4e-9),
        (chronic_daily_intake, (2e-9, 0.72 / 3600, 60, 0.5), 2e-9 * (0.72 / 3600) * 0.5 / 60),
        (dose_hazard_quotient, (1e-15, 1e-12), 1e-15 / 1e-12),
        (lifetime_cancer_risk, (1e-15, 3e4), 1e-15 * 3e4),
    ],
)
def test_synthetic_normal_finite_results(function, args, expected):
    value = function(*args)
    assert math.isfinite(value)
    assert value == pytest.approx(expected, rel=1e-12, abs=0)


@pytest.mark.parametrize(
    ("function", "args"),
    [
        # 单项乘积溢出与单项均有限、汇总溢出分开检查。
        (teq, ({"a": 1e308}, {"a": 2.0})),
        (teq, ({"a": 1e308, "b": 1e308}, {"a": 1.0, "b": 1.0})),
        (icr, (1e308, 2.0, 1.0)),
        # 中间乘积inf再乘0产生NaN，不能以因子为0掩盖。
        (icr, (1e308, 2.0, 0.0)),
        (hazard_quotient, (1e308, 1e-308, 1.0)),
        (chronic_daily_intake, (1e308, 2.0, 1.0, 1.0)),
        (chronic_daily_intake, (1e308, 1.0, 1e-308, 1.0)),
        (dose_hazard_quotient, (1e308, 1e-308)),
        (lifetime_cancer_risk, (1e308, 2.0)),
    ],
)
def test_synthetic_finite_inputs_nonfinite_results_are_rejected(function, args):
    with pytest.raises(ValueError, match="结果非有限"):
        function(*args)


def test_synthetic_bounded_exposure_and_float_resolution():
    assert exposure_factor(24, 365, 1e308, 1e308) == 1
    assert exposure_factor(0, 365, 1, 1) == 0
    assert exposure_factor(24, 365, 0, 1) == 0
    assert exposure_factor(24, 365, 1, 1) == 1
    # IEEE-754最小次正规数应保留，不可人为裁剪。
    smallest = math.ulp(0.0)
    assert teq({"a": smallest}, {"a": 1}) == smallest
    assert icr(smallest, 1, 1) == smallest
    assert dose_hazard_quotient(smallest, 1) == smallest
    assert teq({"a": sys.float_info.max}, {"a": 1}) == sys.float_info.max
    # 两个极小比例的乘积低于浮点分辨率，属于下溢而非人为截断。
    assert exposure_factor(1e-300, 1e-300, 1, 1) == 0


def test_synthetic_classification_limits():
    assert risk_category(math.nextafter(1e-6, 0)) == "可忽略"
    assert risk_category(1e-6) == "潜在风险"
    assert risk_category(1e-4) == "潜在风险"
    assert risk_category(math.nextafter(1e-4, math.inf)) == "不可接受"
