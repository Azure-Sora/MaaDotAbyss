# 实机采样工具

这里的脚本连接正在运行的游戏，离线回归在 [tests](../tests/) 下。请从仓库根目录运行。操作游戏时先停下其他任务。现场图片和界面树可能含有个人信息，默认导出到本机的 `.local/debug/`，请勿直接提交。

| 命令 | 行为 |
| --- | --- |
| `python tools/probe_daily_ui.py` | 读取当前按钮与文字。加 `--shot .local/debug/screen.png` 保存画面。只有传入 `--click 路径` 才会点击 |
| `python tools/abyss_ui_read.py` | 读取地图，保存原始树和正式解析器给出的房间、道路 |
| `python tools/abyss_shop_probe.py dump` | 读取当前商店 |
| `python tools/abyss_treasure_probe.py` | 默认采样宝箱。加 `--pick N` 或 `--close` 会选择或关闭 |
| `python tools/abyss_code_probe.py` | 进入持码页，采样后关闭 |
| `python tools/abyss_code_icons.py` | 在代码图鉴切换标签，从画面更新项目内的四个图标。更新后需重新打包 |
| `python tools/abyss_event_probe.py probe --mode refresh` | 实际探索至事件房，会花券。确认目标事件后才使用 `continue --title 选项标题` |
| `python tools/dump_interop_types.py` | 使用可选依赖 `dnfile` 离线枚举所配置游戏目录下的 interop 类型。也可以使用 `interop_enum/` 中的 .NET 工具 |

正式的独立深渊命令仍是 `python poc/abyss_run.py`，详见[运行说明](../README.md)。旧版脚本使用的工作目录、命令和截图识别流程请参见 Git 历史。
