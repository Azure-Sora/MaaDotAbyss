# 13 · 控制面（GUI/CLI 联动）与真后台主路线：BepInEx 桥

> 2026-08-30 ｜ 用户发起讨论定稿：真后台主路线改选 BepInEx 桥（子会话分身降为兜底）；控制面（GUI/CLI 联动）先行实施 ｜ 状态：**控制面✅ + 桥真机验证全部通过✅ + 设备后端选择器合流✅**（遗留：daily_pack 剧本 s8 锚点、swipe 桥端映射）

## 0. 决策记录（2026-08-30 与用户确认）

1. **真后台主路线 = BepInEx 桥**；BGI 子会话桌面分身（doc 03）降为兜底。
   - 关键变量：**启动链 = DMM Game Player + 日本 IP**，用户手操启动都很麻烦 → 把整条启动链搬进子会话自动化，不确定性最大；而 BepInEx 桥对启动链零成本——手操照旧，游戏进程一起来桥就加载，工具 attach。
   - 技术上限也更高：输入 = 进程内直调 uGUI（不依赖坐标/焦点，find 可查对象树）；窗口可最小化（进程内截图可解除 doc 06 的"不可最小化"约束）。
   - 利好：游戏已装 BepInEx 6 + 汉化 Mod（宿主环境现成，汉化 Mod 即活例）；**用户实测 DMMGP 更新游戏不会清掉 BepInEx，更新后仍自动注入**（原顾虑的运维成本不存在）。
   - 环境确认：本机 Windows Pro + 原生 RDP 服务端在线（termsrv.dll，3389 监听中），子会话兜底无系统门槛（家庭版才需要 RDP Wrapper）。
2. **GUI/CLI 统一 = 控制面先行**（本期实施）：GUI 进程承载引擎 + 内嵌 localhost 控制接口；CLI 变 `ctl` 附着客户端操作同一引擎；GUI 未开时 CLI 保持独立直跑（无人值守场景不受影响）。
   - 顺带消除隐患：GUI/CLI 独立跑 = 两套引擎各建 MAA 控制器抢同一游戏窗（M0 铁律：一进程一控制器）。

## 1. 控制面设计

### 1.1 架构

```
GUI 进程（引擎宿主）                          CLI（附着客户端，一条命令一进程）
┌──────────────────────────────────┐        ┌────────────────────────────┐
│ RunState（信号/停止事件/共享设备）    │        │ ctl status / run / stop /   │
│ TaskPage / MonitorPage / TeachPage │        │    screenshot / logs / quit │
│ GuiCtlAdapter（命令表，HTTP 线程跑） │◄─HTTP──┤ 读 .local/ctl.json 发现端口  │
│ ControlServer（127.0.0.1 随机端口）  │  JSON  │ urllib POST + token 校验    │
└──────────────────────────────────┘        └────────────────────────────┘
```

- 服务端：stdlib `ThreadingHTTPServer`，零新依赖；端口自动挑选，发现信息 `{port, pid, token}` 写 `.local/ctl.json`，宿主退出时删除。
- 客户端：`ctl_request(cmd, params)` 读发现文件 → POST JSON；引擎未运行返回 `{"error": "no-engine"}`，由 CLI 决定回退策略（`ctl run` 回退独立直跑）。
- 线程约定：handler 在 HTTP 线程执行，**不碰 Qt**；涉及 GUI 控件的操作经 `RunSignals.ctl_call` marshal 到 GUI 线程并取回返回值（`call_in_gui`，超时 5s）。
- token：服务端每次启动随机生成，防发现文件过期后打到占端口的无关程序。

### 1.2 命令集 v1

| 命令 | 参数 | 行为 |
| --- | --- | --- |
| `run` | `task_ids[]` 或 `all:true`，`max_steps`、`time_budget`、`provider`、`update_knowledge` | 与 GUI"运行"按钮同路径启动 worker；忙时业务错误 |
| `stop` | — | 置 stop_event（对任务运行与教学会话均生效） |
| `status` | — | `running` / `mode`(task/teach) / `current_ids` / `game_bound` / 最近 results |
| `screenshot` | `out?` | 经共享设备截图存 `.local/ctl_shots/*.png`，返回路径；运行中亦可调（MAA job 队列内部串行，截图只是排队） |
| `logs` | `tail` | GUI 侧同步收集的日志环形缓冲（最近 800 行） |
| `tasks` | — | 任务清单（id/name/flow） |
| `quit` | — | 关闭 GUI（走 closeEvent 正常收尾） |

教学模式（ask_user 交互）暂不接入 ctl——CLI 已有独立 `teach`；后续需要时加 reply 通道。

### 1.3 共享设备与 M0 约束

- `RunState` 持共享 `GameDevice`（懒创建），TaskPage / TeachPage / ctl screenshot 复用同一实例 → **GUI 进程内始终一个控制器**，优于现状（每次 run 新建）。
- screenshot 失败（窗口没了）且引擎空闲时 drop 缓存、下次重建；**运行中绝不重建**（避免并发双控制器 segfault，M0 实测约束）。

### 1.4 测试

- `poc/ctl_loop_test.py`：无 Qt 假引擎回环（服务端/客户端全命令、busy、403、清理发现文件）。
- 真机：GUI 开 → ctl 全命令；游戏未开时 screenshot 应优雅报错而非崩溃。

## 2. BepInEx 桥方案（待 spike）

### 2.1 attach 语义（回答"游戏启动后能把进程转移给后台吗"）

Windows 进程创建即绑死会话，**没有跨会话/跨宿主迁移机制**；但也不需要迁移——BepInEx 装在游戏目录，**无论谁启动游戏（用户手操 / DMMGP / 任何会话）都会随进程加载**。桥插件在游戏进程内开 IPC 服务端，工具 attach 为客户端。"转移进程"的正确姿势是"进程内开后门"。

- 注意：裸进程无法事后注入 IL2CPP（无成熟工具链）；但"装一次 BepInEx，之后每次启动自带"已完全满足需求（汉化 Mod 就是这么工作的）。
- 403 约束不变：游戏报 403 仍只能人工重开（doc 06），桥不解决网络层问题。

### 2.2 桥能带来什么

| 能力 | 现状（MAA 前台 Seize） | 桥之后 |
| --- | --- | --- |
| 输入 | 模板匹配算坐标 → Seize 点击 | 找到按钮对象直接 `onClick.Invoke()`；find 可查对象树，坐标匹配降为兜底 |
| 截图 | FramePool（可遮挡、不可最小化） | 现状保留；可升级进程内 RenderTexture 读回（最小化也解除） |
| 焦点 | 点击需前台 | 零焦点依赖 |
| 确定性 | 依赖识图 | 游戏内状态/对象直读 |

与双速架构（doc 09）的关系：剧本四要素不变，`act` 层多一种"invoke"实现；锚点模板匹配降级为兜底手段。

### 2.3 spike 步骤（全程不碰 DMMGP 启动链）

1. **侦察**：确认 Unity/IL2CPP 版本；Il2CppDumper/Cpp2IL dump 类结构，定位主页按钮类名；参考现有汉化 Mod 的工程结构（绑定写法现成）。
2. **最小插件**：只做两个 RPC——截图回传（RenderTexture 读回）+ 列出当前 UI 层级；IPC 选用游戏内 `HttpListener`（localhost HTTP，与控制面同构，最省事）。
3. 用户手操启动游戏一次，验证桥加载与 RPC 通。
4. **输入通路**：uGUI `Button.onClick.Invoke()` 验证；确认有无必须走 Input 状态的场景。
5. **合流**：桥作为 `GameDevice` 的第二种后端实现（screenshot/click 换实现），上层 agent/flow/剧本零改动。

### 2.4 风险

- IL2CPP interop 门槛（BepInEx 6 IL2CPP + Il2CppInterop），spike 才见真章；游戏大更新改 UI 结构 → 现有"剧本失配降级 LLM"机制兜底。
- DMMGP 更新清 BepInEx 的顾虑已由用户实测排除（§0）。

### 2.5 侦察与实现记录（2026-08-30，未开游戏完成的部分）

**环境**：Unity **6000.3.8f1**（Unity 6.3）；BepInEx 6 IL2CPP（经典 interop 命名：`Il2Cppmscorlib`/`Il2CppSystem` + `UnityEngine.*`）；interop 已生成 199 个程序集；机器有 dotnet SDK 9/10 + net6 目标包 6.0.36（离线可编译）。

**游戏代码地图**（来自 interop 元数据 + Project.dll 字符串堆，全量在 `.local/project_ui_strings.txt`）：
- 游戏主程序集 = `interop/Project.dll`（50MB，Assembly-CSharp 重命名）；`Absl.*` = Noa 客户端框架（DMM SDK 血统：`dmm.games.sdk.*`、`PHPCompat`、`NoaMaster`、`CryptedPrefsIO`）。
- UI 生态：uGUI + TextMeshPro + **Arbor**（节点 FSM）+ UniRx/DOTween/EnhancedScroller/spine/Live2D。
- 架构命名：场景 = `AppSceneBase`/`TopScene`/`SubScene` + `SubSceneManager`；每功能 `View`/`ViewController`/`ViewModel` 三件套；弹窗 = `PopupBase`（OpenAsync/CloseAsync）。
- 功能前缀：主城 = `Project.Home.*`（`TopViewController`/`ButtonViewController`/`BuildingController`/`HomeCamera`）；深渊 = `Project.Nether.*`/`NetherTop.*`；酒馆 = `Tavern`；**抽卡 = `Gacha`（禁区，见 NSFW 约束）**。

**桥插件** `bridge/DotAbyssBridge/`（已编译并部署到 `BepInEx/plugins/DotAbyssBridge/DotAbyssBridge.dll`）：
- HTTP 用 **TcpListener 手写**（绕开 HttpListener 的 URLACL 权限坑）；所有 Unity API 经主线程任务队列执行（HTTP 线程只做 IO）。
- 截图 = `ScreenCapture.CaptureScreenshotAsTexture()` + 等 2 帧回读 + 翻 Y + `EncodeToPNG`。
- 注册类注入 API = `ClassInjector.RegisterTypeInIl2Cpp<T>()`（这版 Il2CppInterop 没有 `DerivedFromTypeIl2Cpp`）；**注入类的 Awake/Update/OnDestroy 按方法名挂钩，写普通私有方法，不写 override**。
- csproj 引用闭包：除用到的模块外还需 `Il2Cppmscorlib.dll`/`Il2CppSystem.dll`/`SharedInternalsModule`（Roslyn 解析签名用），全部 `Private=false`。

**接口**：`GET /ping`；`POST /screenshot`（→ image/png）、`/ui`（Canvas 树：节点名/坐标/尺寸/TMP 文本/Button.interactable/路径）、`/click {path}`（路径精确或按钮名包含）、`/click_at {x,y}`（点下面积最小的可交互 Button → `onClick.Invoke()`）、`/click_ui {x,y}`（v0.2.0：射线找 IPointerClickHandler）、`/drag {x1,y1,x2,y2,steps}`（v0.3.0：射线找起点下的 IBeginDragHandler/IDragHandler/IEndDragHandler，逐帧 ExecuteEvents 推进——ScrollRect/EnhancedScroller 手势，零焦点）。发现文件 `BepInEx/bridge.json {port,pid,unity,plugin}`；端口配置 `BepInEx/config/DotAbyssBridge.cfg`（默认 **27124**）。

**Python 侧** `dotabyss_agent/device_bridge.py`：`bridge_info()`（发现文件→默认端口 ping）、`BridgeDevice`（screenshot/click/click_by_path/click_ui/ui_tree/**swipe→`/drag`**/wait_settled/wait_until_stable/diff_ratio；`is_foreground()` 恒真、`bring_to_front()` 空操作）。`swipe` 与 MAA 后端同语义（截图系 1280×720 坐标、duration_ms 折算步骤），拖拽全程游戏内事件注入、不抢焦点。`poc/bridge_mock_test.py` 假服务回环（含 swipe→drag）ALL PASS。

### 2.6 真机验证结果（2026-08-30，三轮游戏会话全部通过）

| 项 | 结果 | 备注 |
| --- | --- | --- |
| 桥随游戏加载 | ✅ | LogOutput: `DotAbyssBridge 0.1.0 loaded` + `bridge listening 127.0.0.1:27124`；`BepInEx/bridge.json` 落盘 |
| ping / 零焦点 | ✅ | 游戏全程后台（`focused:false`），桥照常响应——真后台前提成立 |
| /screenshot | ✅ | 1280×720、与 MAA WGC 逐像素对照一致（静态区 diff≈0）；**0.42s 比 MAA FramePool(0.68s) 快** |
| /ui | ✅ | scene/6 Canvas/110 按钮；`children` 数组、`pos/size`、`screen` 包围盒齐全 |
| /click 路径点击 | ✅ | `Button_Menu` 开菜单 → `Popup_Close` 关闭，全程零焦点 |
| /click_at 坐标点击 | ✅ | 用树里 `Button_Menu` 的 `screen` 包围盒中心反点，精确命中并返回路径 |
| wait_settled/wait_until_stable | ✅ | 同帧 diff=0；常动主城 diff=0.17 判不稳；语义与 GameDevice 一致 |
| 端到端剧本 | ✅(6/7) | `daily_pack` fast path 整条跑在桥上：6 步点击全过，零焦点 |

**验证中发现并修复的插件 bug（均已编译部署）**：
1. 截图上下颠倒：`CaptureScreenshotAsTexture` 的像素行本就自顶向下，初版多翻了一次——用静态 UI 区域四向变换逐像素对照 MAA 钉死（vflip 后 diff≈0），改为直接编码；
2. Canvas 层 `children` 被包成对象非数组；
3. **interop 代理对象上 `is/as RectTransform` 不成立**（`Transform.GetChild` 返回基类代理）→ `pos/size` 缺失、`click_at` 永不命中；改 `TryCast<RectTransform>()`；
4. `click_at` 需 `RectTransformUtility.WorldToScreenPoint(canvas.worldCamera, …)` 换算（Noa 框架的 `Engine/View/Canvas` 是相机空间画布）+ 图像 y 轴（向下）→ Unity 屏幕 y（向上）翻转；
5. `/ui` 节点补 `screen:[x0,y0,x1,y1]`（截图像素系）——模板匹配命中坐标 ↔ 按钮路径映射的基础设施。

**遗留**：
- [ ] `daily_pack` 剧本第 7 步（s8 锚点"OK领取奖励"）与实际弹窗链不符（确认弹窗后应先点其 OK）——等下次可领状态时 re-record 或修 yaml；
- [x] ~~swipe 桥端映射~~（v0.3.0 已补 `/drag`，见 §2.8）
- [x] ~~非主城页面 `/ui` 树样本~~（2026-08-30 深渊全流程采集完成，见下）

### 2.8 v0.3.0 拖拽端点（2026-10-28）

起因：深渊入场「探索地点選択」的检查点列表是 EnhancedScroller，**只给视口内的格子建节点**——
80F 打开页面时根本不在 UI 树里，必须把列表往下滑才能看见（doc 12 §14.13）。而 uGUI 的
ScrollRect/EnhancedScroller 手势**没有按钮可点**，`/click*` 全都无能为力；同类需求还有深渊地图
横向卷动。此前该能力标注为「降级：候选可按路径直点屏外房间」，但列表项不适用（格子连节点都没有，
且所有格子共用同一条 Button 路径，路径点击只能命中第一个）。

**`POST /drag {x1,y1,x2,y2,steps}`**（v0.3.0，已编译，部署后随游戏重启生效）：
- 起点 `EventSystem.RaycastAll` 取最上层对象，沿层级 `GetEventHandler<T>` 找
  `IBeginDragHandler`/`IDragHandler`/`IEndDragHandler`；
- 用 `ExecuteEvents` 依次触发 beginDrag → 每帧一步 drag（`position`/`delta` 都填，兼容按绝对
  位置与按增量两种实现）→ endDrag，`steps` 默认 12（Python 侧按 `duration_ms/16` 折算并夹紧）；
- **逐帧推进**而非一帧瞬移：滚动器按帧算速度/惯性，一帧打完会被判成极高速度而飞出去；
- 全程进程内事件注入，**零焦点、不碰 Win32 输入**，游戏可以留在后台（这是放弃「操作系统级
  拖拽注入」方案的原因：那需要把游戏窗口前置，破坏桥的后台前提）；
- 返回起点命中的 UI 路径；起点无命中/无拖拽处理器/上一次拖拽未结束 → 404 + 错误信息。
- Python 侧 `BridgeDevice.swipe` 直接映射到该端点，与 MAA 后端同语义。

### 2.7 v0.2.0 与深渊 UI 直读验证（2026-08-30）

**插件升级**（v0.2.0，已部署）：
- `/ui` 参数化：`{"canvas": "MapCanvas", "max_nodes": 30000}`——原来 4000 全局上限被全局菜单画布吃光，深渊地图画布（3298 节点）导不出；
- 新端点 `click_ui {x,y}`：**射线式真实点击**（RaycastAll 最上层 → IPointerClickHandler）。起因是实测踩坑：深渊弹窗（ゲットキー消費等）的按钮**不是 Button 组件**，`click_at` 只认 Button 会穿透弹窗误点下层（实战误开了装备选择页）。`ExecuteEvents` 泛型在 interop 下编译通过，运行时若 AOT 缺实例化会优雅报错（Button 路径点击仍可兜底）。

**深渊地图 = uGUI，可整树直读**（场景 `Nether`，画布 `MapCanvas`，`Stage/Front` 容器）：
- 房间节点名自带类型：`MapFloor_{Single|Double|Triple}_{Battle|BattleMiniBoss|BattleBoss|Recovery|Event|Shop|Treasure}(Clone)`，共 27 房（20F→30F Boss 全图一次可得，含屏外）；
- **候选房间 = 房间节点内 `Button.interactable`**——箭头/光圈的游戏态本体。实测下层 4 候选有 2 个在视口外（x=-72/1352），模板匹配+横向拖拽扫读整体被替代；
- 标签/战力即子节点 TMP 文本：`NetherStageInfo/StageTitle`（強敵）、`TextPower`（69,066）；
- 道路：`MapRoad_{Light|Fire|Water|Artifact}(Clone)`（87 条，带元素属性）；
- 起点/续行弹窗链实测：出撃 → ゲットキー消費（默认 1 倍）→ 編成確認（挑む）→ 进图；入场也要过倍率弹窗（doc 12 只记了 boss 后有，已修正认知）。

落地：`abyss_ui.py`（read_map/read_candidates）→ `abyss.read_candidates` 桥优先、模板兜底；规划器全链路真机验证（27 房间→4 候选→选 elite）。

**实战事件（入档经验）**：`daily_pack` 第 6 步点"確認購買"后出现 `購入內容確認` 弹窗，DMM 服务器往返期间弹窗变**僵尸**（视觉残留、`activeInHierarchy=false`、底层 scene 已切走）——树里节点仍在但按路径点击报"未找到"，用户手点几下自行消散。处置约定：**桥点击报"未找到/无可交互按钮"且截图画面仍有弹窗 = 疑似僵尸弹窗/服务器往返，等待 + 用户手点，勿重启**（与 M0 卡 loading 处置同族）。

**部署方式**：`bridge/DotAbyssBridge/bin/Release/net6.0/DotAbyssBridge.dll` → 游戏目录 `BepInEx/plugins/DotAbyssBridge/`；游戏运行中 DLL 锁定，需关游戏后覆盖（可用哨兵脚本监听进程退出自动 cp，本次两次均用此法）。

## 3. 子会话兜底（挂起）

触发条件：桥 interop 失败，或未来要"连 DMMGP 启动都无人值守"。届时需攻克：DMMGP 在分身内的登录态、日本 IP 网络环境（系统代理/TUN）在 RDP 子会话的表现、DMMGP 经计划任务发射（`TASK_RUN_USE_SESSION_ID`，doc 03 §3）。机制本身已源码级拆解完毕，环境门槛已确认无。

## 4. 实施状态

- [x] 决策定稿（本文档）
- [x] `control.py`：ControlServer（服务端）+ ctl_request（客户端）
- [x] GUI 集成：GuiCtlAdapter、共享设备、ctl_call marshal、quit
- [x] CLI `ctl` 子命令（无 GUI 时 run 回退独立直跑）
- [x] poc 回环测试 + GUI 真机验证
- [x] 桥 spike·侦察（§2.5：Unity/BepInEx/interop/游戏代码地图）
- [x] 桥 spike·插件编写+编译+部署（`bridge/DotAbyssBridge` → `BepInEx/plugins/DotAbyssBridge/`）
- [x] 桥 spike·Python 侧 `device_bridge.py` + 假服务回环（mock ALL PASS）
- [x] **桥真机验证**（§2.6，三轮游戏会话，全部通过；含 click_at/UI 树/端到端剧本）
- [x] 设备后端选择器合流（`device_select.get_device`：bridge 优先 / MAA 回退）接入 runner 与 GUI 共享设备，ctl status 暴露 `backend` 字段
- [x] 桥拖拽端点 `/drag`（v0.3.0，§2.8）：ExecuteEvents 逐帧推进、零焦点；`BridgeDevice.swipe` 接入
- [ ] 遗留两小项（§2.6：daily_pack s8 锚点、非主城页面 UI 树样本）
