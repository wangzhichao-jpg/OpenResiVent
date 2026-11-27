"""本机命令入口的输出流编码设置。"""

import io
import sys


def configure_console() -> None:
    """标准输出和标准错误改为 UTF-8；无重配置能力的捕获流保持不变。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (io.UnsupportedOperation, OSError, ValueError):
                # 某些嵌入环境或测试替身不支持重新配置，不能遮蔽主命令。
                continue
