"""Windows 云构建配置的本地结构检查，不模拟云执行。"""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_windows_workflow_structure():
    path = ROOT / ".github/workflows/windows-desktop.yml"
    if not path.is_file():
        pytest.skip("公开快照不包含私有构建工作流")
    source = path.read_text(encoding="utf8")
    workflow = yaml.load(source, Loader=yaml.BaseLoader)
    assert "workflow_dispatch" in workflow["on"]
    assert workflow["on"]["push"]["tags"] == ["desktop-v*"]
    assert workflow["permissions"]["contents"] == "read"
    assert set(workflow["jobs"]) == {"package", "release"}
    job = workflow["jobs"]["package"]
    release = workflow["jobs"]["release"]
    assert job["permissions"] == {"contents": "read"}
    assert release["permissions"] == {"contents": "write"}
    assert release["needs"] == "package"
    assert job["runs-on"] == "windows-latest"
    assert job["env"]["PYTHONUTF8"] == "1"
    assert job["env"]["PYTHONIOENCODING"] == "utf-8"
    checkout = next(
        step for step in job["steps"] if step.get("uses", "").startswith("actions/checkout@")
    )
    assert checkout["with"]["persist-credentials"] == "false"
    uses = [step["uses"] for step in job["steps"] if "uses" in step]
    assert len(uses) == 4
    assert all(
        re.fullmatch(
            r"actions/(checkout|setup-python|setup-node|upload-artifact)@[0-9a-f]{40}", item
        )
        for item in uses
    )
    assert "retention-days: 30" in source
    assert (
        "npm ci --prefix web --registry=https://registry.npmjs.org --replace-registry-host=always"
        in source
    )
    assert "$attempt -le 3" in source and "Start-Sleep -Seconds 30" in source
    publish = next(step for step in release["steps"] if "gh release create" in step.get("run", ""))
    download = next(
        step
        for step in release["steps"]
        if step.get("uses", "").startswith("actions/download-artifact@")
    )
    assert download["uses"] == "actions/download-artifact@d3f86a106a0bac45b974a628896c90dbdf5c8093"
    assert download["with"]["name"] == "windows-desktop-candidate"
    assert release["steps"].index(download) < release["steps"].index(publish)
    condition = release["if"]
    assert condition == (
        "${{ github.event_name == 'push' && github.ref_type == 'tag' "
        "&& startsWith(github.ref_name, 'desktop-v') "
        "&& github.event.repository.private == true }}"
    )
    assert "github.event_name == 'push'" in condition
    assert "github.ref_type == 'tag'" in condition
    assert "startsWith(github.ref_name, 'desktop-v')" in condition
    assert "github.event.repository.private == true" in condition
    assert publish["env"]["GH_TOKEN"] == "${{ github.token }}"
    for token in (
        "gh release create",
        "--repo",
        "--prerelease",
        "--verify-tag",
        "SHA256SUMS.txt",
        "smoke.log",
        "SmartScreen",
        "未签名",
        "仅供内部测试",
        "sha256sum -c SHA256SUMS.txt",
    ):
        assert token in publish["run"]
    assert any(step.get("uses", "").startswith("actions/upload-artifact@") for step in job["steps"])
    assert all("gh release create" not in step.get("run", "") for step in job["steps"])
    smoke = next(step["run"] for step in job["steps"] if step.get("name") == "本机冒烟验证")
    digest = next(step["run"] for step in job["steps"] if step.get("name") == "打包并计算摘要")
    assert smoke.index("::notice title=冒烟结果::") > smoke.index("check values mismatch")
    assert all(
        token in smoke[smoke.index("::notice title=冒烟结果::") :]
        for token in ("$design", "$first", "$second", "HTTP 200", "CSP")
    )
    assert digest.index("::notice title=SHA256::") > digest.index("Get-FileHash")
    assert (
        "$hash" in digest[digest.index("::notice title=SHA256::") :]
        and "$($files[0].Name)" in digest
    )
    for token in (
        "npm ci",
        "'.[dev,bundle,desktop]'",
        "packaging/build_desktop.py",
        "18765",
        "Content-Security-Policy",
        "194.0",
        "175.6",
        "211.7",
        "SHA256SUMS.txt",
        "smoke.log",
    ):
        assert token in source


def test_ci_actions_pinned():
    path = ROOT / ".github/workflows/ci.yml"
    if not path.is_file():
        pytest.skip("公开快照不包含私有构建工作流")
    source = path.read_text(encoding="utf8")
    workflow = yaml.load(source, Loader=yaml.BaseLoader)
    steps = workflow["jobs"]["test"]["steps"]
    uses = [step["uses"] for step in steps if "uses" in step]
    assert len(uses) == 3
    assert all(
        re.fullmatch(r"actions/(checkout|setup-python|setup-node)@[0-9a-f]{40}", item)
        for item in uses
    )
    assert steps[0]["with"]["persist-credentials"] == "false"
    assert "# v4.2.2" in source and "# v5.6.0" in source
    assert "ruff check . && ruff format --check ." in source
    assert "pip install -e '.[dev]'" in source
    assert (
        "npm ci --prefix web --registry=https://registry.npmjs.org --replace-registry-host=always"
        in source
    )
    assert "for attempt in 1 2 3" in source and "sleep 30" in source
