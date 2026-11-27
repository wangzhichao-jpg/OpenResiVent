"""PyInstaller 命令入口。"""

if __name__ == "__main__":
    import multiprocessing
    import sys

    multiprocessing.freeze_support()
    from openresivent.cli import app
    from openresivent.core.console import configure_console

    configure_console()
    if len(sys.argv) == 1:
        from openresivent.desktop import desktop

        desktop()
    else:
        app()
