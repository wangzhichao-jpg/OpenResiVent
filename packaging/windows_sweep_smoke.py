"""Windows 冻结程序扫描冒烟；由私有工作流执行，不构建或发布。"""

import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "build/desktop-dist"
EXE = DIST / "resivent-desktop/resivent-desktop.exe"


def main():
    """分别验证 CLI 的 spawn 双进程和本地 HTTP 扫描。"""
    base = yaml.safe_load((ROOT / "cases/book/ch02/ex2-01.yaml").read_text(encoding="utf8"))
    spec = {
        "method": "factorial",
        "factors": {"occupants": {"values": [1, 2]}},
        "metrics": {"flow": "flow_m3_s"},
    }
    directory = DIST / "sweep-smoke-input"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "base.yaml").write_text(yaml.safe_dump(base, allow_unicode=True), encoding="utf8")
    (directory / "sweep.yaml").write_text(
        yaml.safe_dump({**spec, "base_case": "base.yaml"}, allow_unicode=True), encoding="utf8"
    )
    result = subprocess.run(
        [
            str(EXE),
            "sweep",
            str(directory / "sweep.yaml"),
            "--out",
            str(DIST / "sweep-smoke-cli"),
            "--workers",
            "2",
        ],
        capture_output=True,
        text=True,
        encoding="utf8",
        timeout=180,
        check=True,
    )
    cli = json.loads(result.stdout)
    assert cli["completed"] == cli["total"] == 2
    assert (DIST / "sweep-smoke-cli/results.xlsx").is_file()
    env = dict(os.environ, ORV_SWEEP_DIR=str(DIST / "sweep-smoke-http"))
    process = subprocess.Popen(
        [str(EXE), "serve", "--host", "127.0.0.1", "--port", "18766"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env,
    )
    try:
        url = "http://127.0.0.1:18766"
        for _ in range(120):
            if process.poll() is not None:
                raise RuntimeError("扫描服务提前退出")
            try:
                with urllib.request.urlopen(url + "/", timeout=2):
                    break
            except (OSError, urllib.error.URLError):
                time.sleep(1)
        else:
            raise RuntimeError("扫描服务启动超时")
        payload = json.dumps({"case": base, "spec": spec, "out": "job", "workers": 2}).encode()
        request = urllib.request.Request(
            url + "/sweep",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            job = json.load(response)["job_id"]
        for _ in range(180):
            with urllib.request.urlopen(url + "/sweep/" + job, timeout=10) as response:
                state = json.load(response)
            if state["status"] != "running":
                break
            time.sleep(1)
        assert state["status"] == "completed", state
        assert state["completed"] == state["total"] == 2
        assert state["job_id"] == job
        polled_job = state["job_id"]
        for filename in ("samples.csv", "results.xlsx", "summary.docx"):
            with urllib.request.urlopen(
                url + "/sweep/" + polled_job + "/files/" + filename, timeout=10
            ) as response:
                content = response.read()
            assert content, filename
            if filename.endswith((".xlsx", ".docx")):
                assert content.startswith(b"PK"), filename
            print(f"frozen sweep HTTP download: {filename} OK")
        with urllib.request.urlopen(
            url + "/sweep/" + polled_job + "/results", timeout=10
        ) as response:
            assert "flow" in json.load(response)["metrics"]
        print("frozen sweep: CLI workers=2 and HTTP workers=2 completed, 2/2")
    finally:
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)


if __name__ == "__main__":
    main()
