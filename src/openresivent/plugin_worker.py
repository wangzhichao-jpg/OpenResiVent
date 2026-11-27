"""插件注册采集子进程；不接收核心对象。"""

import contextlib
import io
import json
from importlib.metadata import entry_points


def main():
    registry = {"devices": [], "reports": [], "rules": []}
    for entry in entry_points(group="openresivent.plugins"):
        with contextlib.redirect_stdout(io.StringIO()):
            registration = entry.load()()
        if not isinstance(registration, dict) or set(registration) - set(registry):
            raise ValueError("插件返回值无效")
        for key, target in registry.items():
            rows = registration.get(key, [])
            if not isinstance(rows, list):
                raise TypeError("插件注册项须为列表")
            target.extend(rows)
    print(json.dumps(registry, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
