<p align="center">
  <img src="packaging/icon.png" width="140" alt="MaaDotAbyss">
</p>
<h1 align="center">MaaDotAbyss</h1>

<p align="center">
  ✨ ドットアビスX 小助手 ✨<br>
  清日常 · 刷深渊 · 自定义战斗策略
</p>

<p align="center">
  <img src="https://img.shields.io/badge/platform-Windows-blue" alt="Windows">
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/MaaFramework-5.12.3-orange" alt="MaaFramework 5.12.3">
  <img src="https://img.shields.io/badge/license-AGPL--3.0-green" alt="AGPL-3.0">
</p>

> **⚡ 由 [MaaFramework](https://github.com/MaaXYZ/MaaFramework) 强力驱动！**

---

**玩家首次体验 MaaDotAbyss！被吓到眩晕瘫坐，那一刻就像看到原子弹爆炸**

<p align="center">
  <img src="packaging/dizzy.png" width="520" alt="眩晕瘫坐">
</p>

---

也许是首个服务于小黄油的MAA？

刷深渊、清日常、领奖励——把每天那套重复劳动交给 MaaDotAbyss，自己该干嘛干嘛去。

兜兜转转，MAA 又回来了！这回由 MaaFramework 负责日常领奖和深渊代码图标识别，Python 负责选路、逛商店、打架，DotAbyssBridge 负责跟游戏打交道。**不配大模型也能把日常和两版深渊跑完。**

个人自用项目，随缘维护，只在 [Releases](https://github.com/Azure-Sora/MaaDotAbyss/releases) 提供 Windows 版。

## ✨ 功能一览

- 📅 **[一键清日常](docs/daily.md)** —— 挂机奖励 / 礼物箱 / 势力任务 / 迎击战 / 探索队 / 每日免费礼包 / 酒馆营业 / 任务奖励。想跑哪项勾哪项，跑到一半关了助手，回来还能「只选未完成」
- 🍻 **酒馆营业** —— 平日免费打一局，活动第二局免费跳过，沿用首局成绩。优先拿全体 5% 的牌，靠提案凑齐九个房间的料理、饮品和接待，凑齐了就奔着高分去。至于发什么牌，建议找发牌员
- 🗺️ **[双深渊全自动](docs/abyss.md)** —— 刷新版可选难度 1 或 2，从 1 层出发，目标 10 / 20 / 30 层任选；旧版可以从已解锁的检查点起跑。选路、开箱、买装备袋、选代码、寄送、归还一条龙，两版各存各的配置
- 🧭 **[自定义选路](docs/abyss.md#自定义选路)** —— 刷新版可选稳健通关、均衡探索或精英优先。按难度和每十层分开配，支持临时切换、减员避险和逐层回看
- ⚔️ **崩坏连打** —— 后排放崩坏，前排免费就蹭一下。刷新版碰上紫盾 Boss 会攒能量等开盾，血线告急就先打出去，普通战斗还能看情况用支援位的复活捞人
- 🧠 **[自定义战斗策略](docs/strategies.md)** —— 「平时刚力接两次崩坏，开紫盾插个崩坏，队友残血先奶一口」——优先规则、组合条件、固定轮换随你搭。写完先点「试算」，满意了再给日常战斗和两版深渊用
- 📊 **[本局收获和收益统计](docs/abyss.md#收获和收益统计)** —— 看每个装备袋从哪一层掉落、是否寄送，按方案对比通关率和每小时获得的袋数
- 📦 **检查更新** —— 启动时检查 GitHub 正式版，连接失败时自动尝试 gh-proxy.com 镜像。发现新版可以看更新日志、一键更新，也可以在「设置」里关闭自动检查
- 🤖 **[可选大模型](docs/settings.md)** —— 深渊默认本地识别。需要时从「设置」右下角进入「模型设置」，添加支持图片的 OpenAI 兼容服务或查看用量
- 🛰️ **命令行控制** —— GUI 内嵌本地 HTTP 接口，CLI 可附着同一引擎，支持 `status` / `run` / `stop` / `screenshot`，方便脚本联动
- 💃 **[会动的看板娘](docs/ui/mascot.gif)** —— 摸鱼和干活各有四套动作，点一下就换一个。你可以一直戳她，不耽误她干活

![清日常](docs/ui/daily.png)

<details>
<summary>👀 展开看看深渊探索和战斗策略</summary>

在「探索配置」选好策略、看好用券量，开跑后在「运行监控」里看路线、战况和本局收获。绿色是走过的路，金色虚线是接下来打算走的路。

![深渊探索](docs/ui/route.png)

左边选策略，右边配水晶、排出招顺序。图里这套的第一条规则就是「开紫盾时后排凑够 3 人就放崩坏，队友血量掉到 40% 时有 2 人也放」。

![战斗策略](docs/ui/strategies.png)

以上截图使用示例数据和离线回放。

</details>

## 📖 使用须知

> [!WARNING]
> 游戏需要**手动经 DMM Game Player 启动**，窗口分辨率请设为 **1280×720**。助手不会替你启动或重启游戏。
>
> 现在必须安装 **BepInEx 6 + DotAbyssBridge**。游戏窗口可以被遮挡，不抢鼠标，没装桥也不会再回退到前台点击。

## 🚀 快速开始

**Release 版**

1. 从 [Releases](https://github.com/Azure-Sora/MaaDotAbyss/releases) 下载 `MaaDotAbyss-版本号-win64.zip`，完整解压
2. 退出游戏，安装 [BepInEx 6](https://github.com/BepInEx/BepInEx)（**[👉 点这里直接下载 Windows 64 位版](https://builds.bepinex.dev/projects/bepinex_be/785/BepInEx-Unity.IL2CPP-win-x64-6.0.0-be.785%2B6abdba4.zip)**，Unity IL2CPP，build 785）
   - 已经装好 BepInEx 6 且能正常加载插件的，直接跳到第 3 步，无需安装汉化 Mod
   - 打开游戏安装目录，找到 `ドットアビスX.exe`。把 BepInEx 压缩包里的**全部文件和文件夹**解压到这里
   - 看一眼 `BepInEx`、`dotnet`、`winhttp.dll` 和游戏 exe 是否在同一层。多套了一层压缩包同名文件夹的话，把里面的东西移出来
   - 用 DMM Game Player 启动一次游戏，首次加载会慢一些。进到标题画面后退出，确认生成了 `BepInEx/LogOutput.log`。[官方安装说明](https://docs.bepinex.dev/master/articles/user_guide/installation/unity_il2cpp.html)
3. 把助手压缩包里的 `DotAbyssBridge.dll` 放进游戏目录下的 `BepInEx/plugins/DotAbyssBridge/`，没有文件夹就新建
4. 重新启动游戏，双击 `MaaDotAbyss.exe`，确认左下角显示「游戏已连接」。如未连接，见下方「故障排查」
5. **清日常**：回到游戏主页，关掉公告 → 勾选任务 →「开始执行」
6. **刷深渊**：打开任一深渊主页 → 选版本、难度和选路方案（刷新版）、目标层和战斗策略 → 看好预计用券量 →「开始探索」。已经在地图里的，选对应版本就能接着跑

> [!TIP]
> **老用户看这里！** 退出旧助手，备份并保留 exe 旁的 `.local/`，换上新程序。别忘了把游戏里的桥也换成随包的 **0.5.0**，重启游戏后才能按队员血量调整出招。
>
> MaaFramework 和识图素材都打包好了，无需另装。旧版的教学、自定义任务和外置剧本已经退役，还想用的话记得单独留一份旧版。

**更新助手**

进入「设置 → 软件更新」可手动检查更新。Windows 版点击「立即更新」后，助手会在 `.local` 中下载更新包，核对文件大小和 GitHub 公布的 SHA-256，测试新版能否启动，然后自动替换主程序、重启并清理临时文件。更新前请保存正在编辑的内容，等任务结束后再操作。

更新保留本地配置、运行记录和游戏目录中的桥插件。如果发布说明要求升级游戏桥，请按说明单独更新。源码运行时只下载 ZIP 到 `.local/downloads/`。

**源码运行**

```bash
python -m pip install -r requirements.txt
python run_gui.py          # 纯命令行用 python -m dotabyss_agent.cli
```

## 🛠️ 构建

Windows 下用 64 位 Python 3.10+，在仓库根目录执行：

```bash
python -m pip install -r packaging/requirements-build.txt
python -B tests/run.py
python packaging/build.py --version local
```

打包脚本会做一次离线启动检查，完成后去 `dist/` 里拿 `MaaDotAbyss.exe` 和 `MaaDotAbyss-local-win64.zip`。

只改 Python 和 QML 的话，直接用仓库里的预构建桥就行。改了 C# 再看[桥插件构建说明](bridge/dist/README.md)。想知道 MAA 具体接在哪儿，可以翻翻[开发文档](docs/development.md)。

## 🔧 故障排查

**左下角显示「游戏未连接」怎么办？**

1. 确认游戏已启动，点击助手左下角的连接状态，进入「设置」点「重新检测」。
2. 如果仍未连接，查看游戏目录下的 `BepInEx/bridge.json`。如果文件不存在，检查 `DotAbyssBridge.dll` 的安装位置和 `BepInEx/LogOutput.log` 中的插件加载记录。
3. 查看 `bridge.json` 里的 `port`。默认端口是 `27124`，**无需配置游戏路径**。如果使用了其他端口，任选以下一种方式配置游戏安装目录，保存后重启助手。
   - 在 `MaaDotAbyss.exe` 旁的 `.local` 文件夹里新建 `game_dir.txt`（没有文件夹就新建），只写一行游戏安装目录，例如 `D:\Games\dotabyss_x_cl`。
   - 将环境变量 `DOTABYSS_GAME_DIR` 设为游戏安装目录。环境变量优先于文件。

## 💡 注意事项

- 日常默认全选。「只选未完成」看的是本机最近 30 次运行记录，自己手打的部分记得取消勾选
- 势力任务、迎击战和探索队共用日常战斗策略，默认「崩坏连打」，深渊默认「自动战斗」。**水晶请自己在游戏里装好**，助手只负责放。想打酒馆也得先把九个房间配好
- 深渊入场和每次续行各消耗 1 张券，途中会用钥匙、花深渊币。挂机领奖和深渊都可能触发游戏自动分解，开跑前先检查背包和分解设置
- 遇到「ロストシグナル」保物确认会停下来等你决定。点「停止运行」也撤不回游戏已经收到的操作
- `.local/` 里有配置、运行记录、控制凭证，还可能有明文 API key，**别整个打包发给别人**。启用模型识别会向所选服务发送游戏截图，可能产生费用

## ⚠️ 免责声明

> [!CAUTION]
>
> - 本项目是第三方游戏助手，仅供个人学习与日常自动化使用
> - 使用自动化工具存在账号被封禁的风险，请自行评估、后果自负
> - 与游戏官方无关，请勿用于商业用途

## 🧾 开源许可

本项目以 [AGPL-3.0](LICENSE) 协议开源。发布包附带 [MaaFramework 5.12.3](https://github.com/MaaXYZ/MaaFramework/tree/v5.12.3) 原生运行库及其 LGPL-3.0 许可证。

## ❤️ 鸣谢

- [MaaFramework](https://github.com/MaaXYZ/MaaFramework) — 日常领奖流程、深渊代码图标识别
- [BepInEx](https://github.com/BepInEx/BepInEx) — 游戏桥插件宿主
- AbyssMod — 社区整合 Mod 与汉化
- [Qt for Python](https://doc.qt.io/qtforpython-6/) — PySide6 和 Qt Quick 桌面界面
- [PyQt-Fluent-Widgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets) — 早期版本的 GUI 界面
- [OpenCV](https://github.com/opencv/opencv) — 图像处理
- [openai-python](https://github.com/openai/openai-python) — 可选大模型客户端
- [GameKee 像素深渊装备图鉴](https://www.gamekee.com/dotabyss/second/220000) — 战斗策略页的 11 枚水晶图标，游戏美术素材版权归原权利人所有
