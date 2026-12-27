"""深渊地点选择页检查点下滑单测：不碰设备、不碰游戏。

背景（2026-10-28 实战）：检查点列表是 EnhancedScroller，只给视口内（+少量缓冲）
的格子建节点——打开页面时只有 10F..70F，80F 根本不在 UI 树里，旧实现直接按文本
找「80F」必然报 RuntimeError「地点选择页未找到检查点 80F」。修复=找格子 → 被裁/
不存在就在 ScrollerV 里往上拖一屏 → 重读，目标格中心进视口再射线点击，最后用
卡片副标题「{N}Fからゲームを開始する」核验确实选中。

本测试用假页面复刻实测树形（CheckPoint/.../NetherStage/ScrollerV/Container/
CellView(Clone)/List_StageSelect + 卡片副标题），覆盖：深层下滑、直接可见、
未解锁报错、点击未生效重试、已选中幂等、非检查点 ScrollerV 干扰。

python tests/abyss_checkpoint_scroll_test.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotabyss_agent.abyss import (_checkpoint_picked, _select_checkpoint,
                                  _stage_cells, _stage_scroller)

VIEWPORT = [733, 223, 953, 438]      # 实测 ScrollerV 屏幕矩形
ROW = 34                             # 实测行高（10F 230..262）
TOP_PAD = 7
DRAG_GAIN = 0.55                     # 实测：120px 拖动 → 约 66px 内容位移


def _node(name, screen=None, text=None, button=None, active=True, children=None):
    n = {"name": name, "active": active, "children": children or []}
    if screen is not None:
        n["screen"] = list(screen)
    if text is not None:
        n["text"] = text
    if button is not None:
        n["button"] = button
    return n


class FakeSelectPage:
    """地点选择页的树形 + 滚动/点击行为（EnhancedScroller 语义）。"""

    def __init__(self, floors, picked=10, pick_on_click=True, gain=DRAG_GAIN):
        self.floors = list(floors)
        self.picked = picked
        self.pick_on_click = pick_on_click
        self.gain = gain
        self.offset = 0
        self.swipes: list[tuple] = []
        self.clicks: list[tuple] = []

    @property
    def max_offset(self) -> int:
        return max(0, len(self.floors) * ROW - (VIEWPORT[3] - VIEWPORT[1]))

    def _cell_boxes(self):
        for i, floor in enumerate(self.floors):
            top = VIEWPORT[1] + TOP_PAD + i * ROW - self.offset
            yield floor, top, top + ROW

    def ui_tree(self, canvas=None, max_nodes=4000):
        cells = []
        for floor, top, bottom in self._cell_boxes():
            # 视口外不建/不复用可见格（实测缓冲格 active=False 且位置在视口外）
            active = bottom > VIEWPORT[1] and top < VIEWPORT[3]
            cells.append(_node(
                "CellView(Clone)", (746, top, 954, bottom), active=active, children=[
                    _node("List_StageSelect", (746, top, 948, bottom), active=active,
                          button={"interactable": True,
                                  "path": "/PartyNether/UICanvas/RootUI/UIGroup/PartyNether/"
                                          "Box/Layout/CheckPoint/Button/RootUI/NetherStage/"
                                          "ScrollerV/Container/CellView(Clone)/List_StageSelect"},
                          children=[_node("Text", (753, top, 948, bottom),
                                          text=f"{floor}F")])]))
        scroller = _node("ScrollerV", VIEWPORT, children=[
            _node("Scrollbar", (936, 230, 947, 431)),
            _node("Container", (733, 158, 953, 505), children=cells),
        ])
        checkpoint = _node("CheckPoint", (686, 113, 1000, 606), children=[
            _node("Button", (686, 113, 1000, 606),
                  button={"interactable": True,
                          "path": "/PartyNether/UICanvas/RootUI/UIGroup/PartyNether/Box/"
                                  "Layout/CheckPoint/Button"},
                  children=[_node("RootUI", children=[
                      _node("NetherStage", children=[scroller])])])])
        caption = _node("Text", (696, 473, 990, 578),
                        text=f"{self.picked}Fからゲームを<br>開始する")
        # 干扰项：队伍名下拉的 ScrollerV（同样有 List_StageSelect 的旧版树）且整枝 inactive
        decoy = _node("ScrollerV", (911, 119, 1242, 496), active=False, children=[
            _node("List_StageSelect", (915, 125, 1227, 159), active=False,
                  text="10F")])
        return {"scene": "PartyNether", "canvases": [
            _node("UICanvas", children=[_node("UIGroup", children=[
                _node("PartyNether", children=[_node("Box", children=[
                    _node("Layout", children=[checkpoint]),
                    caption])])])]),
            _node("Front", children=[_node("GlobalMenu", children=[
                _node("RootUI", children=[decoy])])]),
        ]}

    # ---- 设备语义 -----------------------------------------------------

    def swipe(self, x1, y1, x2, y2, duration_ms=400):
        self.swipes.append((x1, y1, x2, y2))
        moved = round((y1 - y2) * self.gain)
        self.offset = max(0, min(self.max_offset, self.offset + moved))

    def click_ui(self, x, y):
        for floor, top, bottom in self._cell_boxes():
            if top <= y <= bottom and 746 <= x <= 948:
                self.clicks.append((floor, x, y))
                if self.pick_on_click:
                    self.picked = floor
                return ("/PartyNether/UICanvas/RootUI/UIGroup/PartyNether/Box/Layout/"
                        "CheckPoint/Button/RootUI/NetherStage/ScrollerV/Container/"
                        "CellView(Clone)/List_StageSelect/Ray")
        raise RuntimeError(f"({x},{y}) 无 UI 命中")


def test_deep_floor_scrolls_then_picks():
    page = FakeSelectPage(range(10, 90, 10))
    assert _stage_scroller(page.ui_tree())["screen"] == VIEWPORT
    _select_checkpoint(page, 80, log=lambda *a: None)
    assert page.picked == 80 and page.clicks, "80F 应被选中"
    assert page.swipes, "80F 初始不在视口内，必须先下滑"
    assert _checkpoint_picked(page.ui_tree(), 80)


def test_visible_floor_clicks_without_scroll():
    page = FakeSelectPage(range(10, 90, 10))
    _select_checkpoint(page, 20, log=lambda *a: None)
    assert page.picked == 20 and page.swipes == [], "20F 可见，不应拖动"


def test_already_picked_is_idempotent():
    page = FakeSelectPage(range(10, 90, 10), picked=80)
    _select_checkpoint(page, 80, log=lambda *a: None)
    assert page.picked == 80 and page.clicks == [] and page.swipes == []


def test_locked_floor_reports_visible_list():
    page = FakeSelectPage(range(10, 70, 10))     # 只开到 60F
    try:
        _select_checkpoint(page, 80, log=lambda *a: None)
    except RuntimeError as e:
        msg = str(e)
        assert "未找到检查点 80F" in msg, msg
        assert "60F" in msg and "10F" in msg, f"报错应列出可见层: {msg}"
    else:
        raise AssertionError("80F 未解锁时必须报错")


def test_click_without_effect_retries_then_fails():
    page = FakeSelectPage(range(10, 90, 10), picked=10, pick_on_click=False)
    try:
        _select_checkpoint(page, 80, log=lambda *a: None)
    except RuntimeError as e:
        assert "点击后未生效" in str(e), str(e)
        assert len(page.clicks) == 3, f"应重试到上限后报错: {page.clicks}"
    else:
        raise AssertionError("点击不生效时必须报错，不能假装成功")


def test_inactive_scroller_is_ignored():
    page = FakeSelectPage(range(10, 90, 10))
    tree = page.ui_tree()
    assert _stage_scroller(tree)["screen"] == VIEWPORT, "只认 CheckPoint 下的 ScrollerV"
    cells = _stage_cells(tree)
    assert cells and all(c[1]["screen"][0] == 746 for c in cells), cells


def test_scrolled_to_bottom_rolls_back_up():
    """列表已在底部（如上次滑过/游戏记住位置）→ 选浅层要往上滚，而不是一路下滑报错。"""
    page = FakeSelectPage(range(10, 90, 10))
    page.offset = page.max_offset
    _select_checkpoint(page, 20, log=lambda *a: None)
    assert page.picked == 20, "已在底部时应向上回滚找到 20F"
    assert any(s[1] < s[3] for s in page.swipes), f"应出现上滑手势: {page.swipes}"


for fn in (test_deep_floor_scrolls_then_picks, test_visible_floor_clicks_without_scroll,
           test_already_picked_is_idempotent, test_locked_floor_reports_visible_list,
           test_click_without_effect_retries_then_fails, test_inactive_scroller_is_ignored,
           test_scrolled_to_bottom_rolls_back_up):
    fn()
print("abyss_checkpoint_scroll_test: all ok")
