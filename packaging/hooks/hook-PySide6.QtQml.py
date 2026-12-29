"""在 PyInstaller 扫描插件的 DLL 依赖前，只收集本项目导入的 QML 模块。"""
from pathlib import Path

from PyInstaller.utils.hooks.qt import add_qt6_dependencies, pyside6_library_info

# 除直接 import，还需要 QtQuick/Controls 隐式加载的 Basic 样式及其实现。
# 使用精确模块名，不能递归收整个 QtQuick 目录。
MODULES = {
    "QtQml", "QtQml/Models", "QtQml/WorkerScript",
    "QtQuick", "QtQuick/Window", "QtQuick/Layouts", "QtQuick/Shapes", "QtQuick/Templates",
    "QtQuick/Controls", "QtQuick/Controls/impl",
    "QtQuick/Controls/Basic", "QtQuick/Controls/Basic/impl",
}


def selected(items):
    root = Path(pyside6_library_info.qt_rel_dir) / "qml"
    for source, destination in items:
        module = Path(destination).relative_to(root).as_posix()
        if module in MODULES and Path(source).suffix not in {".qmltypes", ".lib", ".prl"}:
            yield source, destination


hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
plugins, resources = pyside6_library_info.collect_qtqml_files()
binaries.extend(selected(plugins))
datas.extend(selected(resources))
