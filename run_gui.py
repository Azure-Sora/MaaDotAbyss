"""GUI 启动器：`python run_gui.py`；同时是 PyInstaller 打包入口（见 .github/workflows/release.yml）。"""
import sys

if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--update-helper":
        from dotabyss_agent.installer import helper
        raise SystemExit(helper(*sys.argv[2:]))
    from dotabyss_agent.gui import main
    raise SystemExit(main())
