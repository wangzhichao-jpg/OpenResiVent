"""覆盖率路径合并同时识别类 Unix 和 Windows 的安装目录。"""

import tomllib
from pathlib import Path

from coverage.files import PathAliases

ROOT = Path(__file__).resolve().parents[1]


def test_site_packages_path_mapping():
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))
    paths = config["tool"]["coverage"]["paths"]["source"]
    assert paths[0] == "src/openresivent"
    aliases = PathAliases()
    target = str(ROOT / paths[0])
    for pattern in paths[1:]:
        aliases.add(pattern, target)
    for path in (
        "/opt/venv/lib/python3.12/site-packages/openresivent/core/case.py",
        r"C:\work\venv\Lib\site-packages\openresivent\core\case.py",
    ):
        assert (
            aliases.map(path, exists=lambda _: True)
            .replace("\\", "/")
            .endswith("/src/openresivent/core/case.py")
        )
