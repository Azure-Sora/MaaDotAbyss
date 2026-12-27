<p align="center">
  <img src="packaging/icon.png" width="140" alt="DotAbyss Agent">
</p>
<h1 align="center">MaaDotAbyss</h1>

<p align="center">
  ✨ ドットアビスX 小助手 ✨<br>
  大模型看屏幕做决策 · 程序负责执行 · 每日任务全自动
</p>


<p align="center">
  <img src="https://img.shields.io/badge/platform-Windows-blue" alt="Windows">
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/LLM-OpenAI%20%E5%85%BC%E5%AE%B9-orange" alt="OpenAI 兼容">
  <img src="https://img.shields.io/badge/license-AGPL--3.0-green" alt="AGPL-3.0">
</p>

> **⚡ 由 [MaaFramework](https://github.com/MaaXYZ/MaaFramework) 强力驱动！**

---

**玩家首次体验 DotAbyss Agent！被吓到眩晕瘫坐，那一刻就像看到原子弹爆炸**

<p align="center">
  <img src="packaging/dizzy.png" width="520" alt="眩晕瘫坐">
</p>

刚刚，玩家曝光了 DotAbyss Agent 的使用初体验。AI 把每日任务清完的效率让他瘫坐在椅子上，那一刻，“自己毫无用处”的想法，从未如此强烈。此外，他宣称要为每个玩家免费提供全自动的每日任务，另外还有个乌托邦设想——未来从日常里解放出来的 80 亿小时，会分给全部 80 亿地球人。

---

也许是首个服务于小黄油的MAA？

刷深渊、清日常、领奖励——把每天那套重复劳动交给多模态大模型盯着屏幕替你点。LLM 负责看画面做决策，纯 Python 程序负责精确执行，两条腿走路。个人自用项目，随缘维护，只在 Release 提供 Windows 版。

## ✨ 功能一览

- 🤖 **会自己变快的日常任务** —— 初次由 LLM 看图完成；重复成功的安全点击轨迹会蒸馏为 shadow 剧本，连续快跑验证后转 trusted，失败自动降级给 LLM 修复。稳定任务不再逐步调用模型
- 💬 **交互式新建任务** —— 在 GUI 里像聊天一样带着模型把新任务走一遍，自动沉淀成 **剧本 + 锚点 + 知识卡**，之后一键回放——不会写代码也能给助手加任务
- ⚔️ **程序连打** —— 势力任务 / 迎击战 / 探索任务这类重复战斗整体交给程序执行，LLM 只管导航与验证；没有现成流程的清剿、领取，可用通用扫荡编排现教
- 🗺️ **双深渊入口** —— 刷新版支持 30 层、同名代码升级和金色装备袋。旧版保留检查点和持码配额。两个入口独立保存配置，都能接手同版地图。
- 🌉 **双设备后端** —— 游戏装了 BepInEx 就用桥插件：进程内直调 UI、窗口可遮挡不抢焦点、截图更快；没装则自动回退 MAA 前台模式
- 🔌 **任意 OpenAI 兼容模型** —— GUI 里填 base_url + key 即用，模型名手动填或从 `/models` 自动发现；GLM、DeepSeek、本地 vLLM 随意切换（注意一定要支持多模态！！！）
- 🛰️ **控制面** —— GUI 内嵌本地 HTTP 接口，CLI 可附着同一引擎：`status` / `run` / `stop` / `screenshot`，方便脚本联动
- 📊 **大模型用量统计** —— 每次模型调用的输入/输出/缓存命中/推理 token 自动落盘（`.local/usage/`），GUI「用量」页按场景/模型/任务/时间多维度出图，CLI `ctl usage` 同样可查

## 📖 使用须知

> [!WARNING]
> 游戏必须**人工**经 DMM Game Player 启动（需日本 IP）。工具绝不自动启动或重启游戏；遇到 403 网络错误会立刻停下等你处理。游戏窗口分辨率需 1280×720。

## 🚀 快速开始

**Release 版**

1. 从 [Releases](../../releases) 下载 zip 解压
2. 双击 `DotAbyssAgent.exe`，进「模型」页配置 API：填 OpenAI 兼容的 base_url + key，点「发现模型」选一个
3. 把游戏安装路径写进 exe 旁的 `.local/game_dir.txt`（一行，如xxx\dotabyss_x_cl），或设环境变量 `DOTABYSS_GAME_DIR`
4. 任务页勾任务 → 运行全部 / 运行选中

**源码运行**

```bash
pip install -r requirements.txt
python run_gui.py          # 纯命令行用 python -m dotabyss_agent.cli
```

API key 等敏感文件一律放 `.local/`（已 gitignore），密钥永远不入仓库。

> [!TIP]
> **推荐搭配 [AbyssMod](https://github.com/anosu/AbyssMod) 使用**： Releases 里的
> `AbyssMod.7z` 自带完整 BepInEx 结构，解压到游戏根目录即完成安装——省去手动装 BepInEx 的功夫，
> 还附赠汉化。装好后把本项目的 `DotAbyssBridge.dll` 放进 `BepInEx/plugins/DotAbyssBridge/`，
> 桥后端即刻生效：翻译归翻译、自动化归自动化，互不冲突，配合使用效果更佳。

## 🗺️ 两个深渊入口

装好 DotAbyssBridge，游戏停在任一深渊主页。侧栏分别有「刷新版深渊」和「旧版深渊」。切换工具页面只查看参数，点击「开始探索」才会在游戏内核对并切换入口。已在地图时只能从对应版本接手，选错会停下。两个入口共用一个运行任务，同一时间只会启动一个。

两版都使用当前编队、取消跳过，并在入场和续行时检查 1 倍消耗。打完 Boss 后若继续探索，会按游戏的排列从左到右、从上到下将物品放进安全箱，填满或选完后寄送。没有物品时跳过。到达目标后可选「归还结算」或「停下接管」。房间上限限制本次最多推进的房间数，高层长跑时记得调大。

### 战斗策略

两个入口都可以在「停止」旁选择策略，分别保存。探索中也能切换，进入战斗后自动同步游戏里的 AUTO 开关，普通战斗、精英、Boss 和事件战斗都生效。

- **自动战斗**为默认选项，开启游戏的 AUTO。
- **崩坏连打**关闭 AUTO。请先给后排装备「崩坏」水晶。能量达到水晶标价、按钮可用且后排至少 3 人能参与时，点中间的水晶。填充、发光和异色图标都按每格 1 人计算。仅当满 10 点能量且连续 2 秒只有 2 人能参与、按钮可点时，允许两人保底。人数或能量变化、暂停和切换 AUTO 都会重置等待。预览里再次核对名称和人数，符合条件才点中央释放。技能动画结束后继续检查。
- **刷新版普通战斗的支援复活**仅在「崩坏连打」下使用。有人倒下时，若支援位装着消耗 6 点的「复活」水晶且有人能参与，就攒够 6 点，核对预览后复活一名队员。确认有人起身后才会再救下一名。若本场刚有人倒下，先继续输出 4 秒，期间再有减员则重新计时。精英、Boss、事件战和最后 10 秒不攒复活能量。支援预览不符会取消，本场继续放崩坏。
- **刷新版 Boss 的紫盾**会改变连打节奏。先正常释放一次，血条上还有紫盾标记时，留出一次崩坏的消耗。例如崩坏消耗 4 点，前期攒到 8 点就先放一次。观察到首个白点消失后，等紫盾出现或满 10 点再放，避免技能动画占掉破盾时间。识别到紫盾出现后立刻恢复连打，破盾后继续输出。标记消失或战斗只剩 10 秒时也不再预留。开盾不会放宽人数要求，仍遵守上述两人保底条件。
- 若预览人数不足，工具会取消这次释放。若后排水晶名称不符，工具会取消预览并提示，本场暂停连打，可切回自动战斗。切换策略只处理工具自己打开的预览。

### 刷新版深渊（禁踏领域）

新局使用难度 1，从第 1 层开始。

- **目标层**可选 10、20、30，默认在 20 层归还。每次入场和续行各用 1 张券，整局最多 3 张。到层后可改选「停下接管」，若第 30 层直接结算则结束。
- **路线**每层会沿实际道路规划到下一个 Boss。先选精英最少的路线，偏好普通战斗，少走事件。有钥匙时优先考虑宝箱，有 300 深渊币时优先考虑商店。日志会列出预计经过的各类战斗、事件和商店楼层。
- **回复房**能让倒下的队员复活。工具会记录战斗中倒下的人数，有人倒下时，在精英数量相同的路线中优先进入当前可选的回复房，选择回血。
- **商店**先买 300 币的金色装备袋。后面还有合适的店时，保留下一只金袋的预算，用余款补目标色代码。最后一个十层区间内，尽量在临近目标层时进店。若后面的店无法到达或要额外打精英，就在当前店按价格从高到低购买能负担的装备袋，再组合购买道具和可用代码，尽量少留余款。只剩归还层 Boss 时，最后才用余款补钥匙。每次确认前都核对类型、品名和扣款金额，售罄后重读余额。
- **侵蚀**每满 100 处理一次负面三选一，优先接受己方输出下降或敌人防御提升，避开己方生命、防御、治疗下降和敌方增伤。预计到下一位 Boss 前会跨过整百时，普通选码和商店会预留一格，已有代码仍能升级。
- **宝箱和事件**优先保血。规划时按现有钥匙数量计算开箱收益，尽量绕开没钥匙的宝箱。不得不开箱时，先用钥匙，其次接受侵蚀，最后才扣血。能看清到归还层的路线，且避开额外精英后没有宝箱可开时，事件给的钥匙不再加分。遇到失败会获得混沌代码的轮盘，若能免费离开，优先结束该事件。同等扣血时，优先避开直接赋予混沌代码的选项，即使另一个选项是特殊战斗。
- **装备容量**请在入场前留意。背包已满时，游戏可能按现有设置自动分解装备。工具会记录游戏报告的件数并关闭已完成的结果页，遇到需要确认分解的弹窗会停止。
- **总等级目标**按颜色累计。相同代码最多升至 3 级，只占 1 格。目标色达到配额后仍允许升级。账本分开显示格数、总等级和预计 Combo，黄红、蓝紫分别互相抵消。

### 旧版深渊

- 新局可选起点或已解锁的 10 至 100 层整十检查点。起点默认 20，目标默认 40，目标可填 1 至 200，达到目标的首个续行点执行到层动作。实际可用检查点以游戏为准。
- 侵蚀 100 会失败，优先在高侵蚀时净化。保留精英房优先、事件扣血预算和按持码数量补齐配额的策略。商店按配额买码，不预留金袋费用。

### 配置、加载和命令行

启动时分别记住两版的设置，保存在 `.local/abyss_refresh_params.json` 和 `.local/abyss_classic_params.json`。若尚未保存，原 `.local/abyss_params.json` 含 `start_floor` 时只由旧版读取，无此字段时只由刷新版读取。旧文件保留。

两版都等待转场和加载层消失、目标界面稳定后继续。事件房会等当前卡片全部显示、位置稳定且有可用选项后再操作，最多等待 30 秒。确认前会核对选中的卡片。入口不明、倍率不明、购买信息不符或等待超时会停下。战败弹出「ロストシグナル」保物确认时，工具会停下，使用或放弃都由你决定。没有模型时仍可运行本地规则。

```bash
python poc/abyss_run.py --mode refresh --target 20 --quota safe:6,rush:3 --battle-strategy collapse
python poc/abyss_run.py --mode classic --start-floor 90 --target 150 --max-rooms 99
```

省略 `--mode` 默认使用刷新版，`--battle-strategy` 可选 `auto`（默认）或 `collapse`。追加 `--takeover` 可在目标续行点接管。离线检查可运行 `python poc/abyss_modes_test.py`、`python poc/abyss_modes_gui_test.py`、`python poc/abyss_event_test.py`、`python poc/abyss_route_test.py`、`python poc/abyss_battle_test.py` 和 `python poc/abyss_send_test.py`。

## 🛠️ 构建

```bash
pip install -r requirements.txt pyinstaller
pyinstaller --onefile --windowed --noconfirm --name DotAbyssAgent ^
  --icon build/icon.ico --add-data "packaging/icon.png;." ^
  --collect-all qfluentwidgets --collect-all maa --exclude-module matplotlib ^
  run_gui.py
```

桥插件（仅改了 `bridge/` 下 C# 时需要重新构建）：`dotnet build bridge/DotAbyssBridge -c Release`，
GameDir 通过环境变量 `DOTABYSS_GAME_DIR` 或 `bridge/Directory.Build.props` 指向游戏目录。
构建产物覆盖 `bridge/dist/DotAbyssBridge.dll`。

## 💡 注意事项

- 深渊探索会消耗入场券、局内深渊币和宝箱钥匙。日常任务的付费补充确认仍会拒绝。
- `.local/` 是运行时数据目录（密钥、截图、运行记录、providers 配置），更新版本时保留它即可
- `.local/evolution.json` 保存各任务 observing/shadow/trusted/degraded 的演进证据；候选程序位于 `tasks/flows/`，可以直接审阅和版本管理
- 桥 DLL 找不到游戏窗口时确认游戏确实由 DMM Player 启动；桥不在线时普通任务可回退到 MAA，两版深渊都需要桥在线

## ⚠️ 免责声明

> [!CAUTION]
>
> - 本项目是第三方模拟交互工具，不修改任何游戏数据，仅供个人学习与日常自动化使用
> - 使用自动化工具存在账号被封禁的风险，请自行评估、后果自负
> - 与游戏官方无关，请勿用于商业用途

## 🧾 开源许可

本项目以 [AGPL-3.0](LICENSE) 协议开源——与 MAA 生态保持一致：发布的 exe 打包了 AGPL-3.0 的
MaaFramework 与 GPL-3.0 的 PyQt-Fluent-Widgets，按协议要求整体以 AGPL-3.0 发布。

## ❤️ 鸣谢

- [MaaFramework](https://github.com/MaaXYZ/MaaFramework) — 设备层（Win32 控制器与截图）
- [BepInEx](https://github.com/BepInEx/BepInEx) — 桥后端宿主
- [AbyssMod](https://github.com/anosu/AbyssMod) — 优秀的社区整合 Mod，推荐与本项目搭配使用
- [PyQt-Fluent-Widgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets) — GUI 界面
- [openai-python](https://github.com/openai/openai-python) — LLM 客户端
