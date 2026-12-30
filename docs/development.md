# 开发和打包

[返回 MaaDotAbyss 首页](../README.md)

## MaaFramework 接入范围

- [日常任务图](../dotabyss_agent/daily/resource/pipeline/rewards.json) 管理挂机宝箱、两页礼物箱和任务领奖。通过 `next` 选择分支，`[JumpBack]` 处理限时礼包、升级与装备提示后返回原流程。[默认参数](../dotabyss_agent/daily/resource/default_pipeline.json) 控制轮询间隔、超时和节点次数上限。
- [日常会话](../dotabyss_agent/daily/ui.py) 的 `read()` 只读界面。任务入口用 `task_screen()`，后续等待用 `wait()`。两者都只在顶层为 `Popup_Recommend` 时处理限时礼包，点击 `Anim/ButtonSet/Button_Close` 后重新读取界面。
- [自定义识别与动作](../dotabyss_agent/daily/maa_pipeline.py) 每轮共用一棵游戏 UI 树，点击前重读并核对顶层按钮。游戏桥负责输入，Maa 控制器禁用鼠标和键盘。没有取得领取结果或库存未下降时不会重复领同一批礼物。
- [深渊图标识别](../dotabyss_agent/abyss_vision.py) 对已有截图使用 Maa 的 ColorMatch 和 TemplateMatch。优先读图标左半的高饱和像素，必要时做多尺度模板匹配。选码、路线和战斗策略由 Python 决定。PNG 由 Qt 读写，运行时只保留 Maa 附带的一套 OpenCV。

## 本地构建

在 Windows 的 PowerShell 中，使用 64 位 Python 3.10 或更高版本。以下命令从仓库根目录执行。只运行程序可把依赖文件换成根目录的 `requirements.txt`。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r packaging/requirements-build.txt
.\.venv\Scripts\python.exe -B tests/run.py
.\.venv\Scripts\python.exe run_gui.py
.\.venv\Scripts\python.exe packaging/build.py --version local
.\.venv\Scripts\python.exe packaging/build.py --inspect dist/MaaDotAbyss.exe
```

- `dotabyss_agent/qml/` 存放页面、组件和主题。`desktop.py` 向界面提供快照、设置和预览，`engine.py` 管理单次运行、停止和记录。命令行控制服务直接使用引擎。
- `tests/run.py` 逐一隔离执行离线测试，不需要游戏或真实模型。可传文件名中的关键词筛选，例如 `python -B tests/run.py qml engine`。界面交互测试使用离屏 Qt 窗口与模拟设备。
- [实机工具](../tools/README.md) 位于 `tools/`，其中部分会实际点击或消耗资源，不属于离线测试。公开的独立深渊命令仍在 `poc/abyss_run.py`。
- 打包脚本在 `dist/` 中生成单文件程序，离线检查各页面、两种深渊模式、Maa 空宝箱流程、颜色与模板识别及可选模型客户端后，再把程序、预构建桥、说明和许可证装入 ZIP。发布工作流先执行回归，再运行同一构建脚本。只在修改桥的 C# 源码时需要[重建桥插件](../bridge/dist/README.md)。
- `--inspect` 可同时传入多个已有 EXE，按归档内压缩长度统计，不启动程序。Qt 只打包 Basic 样式及用到的模块。增加 QML 导入、插件或升级 Maa 时同步检查 [Qt 收集规则](../packaging/hooks/hook-PySide6.QtQml.py) 和 [原生库清单](../packaging/windows.spec)，再运行打包自检。
- [历史调研](research/README.md) 记录早期尝试。当前安装和运行方式请参阅[首页](../README.md)。
