"""只在已知页面间导航。任何覆盖层都交给打开它的具体流程处理。"""
from .ui import DailyError, Session, find

HOME = "Footer/BgS1/Button_Home"
BACK = "SubHeader/Default/Button_Back"
ADVENTURE = "Footer/BgS2/Button_QuestSelect"
EXPEDITION = "Footer/BgS2/Exploration/Button_Exploration"


def home(ctx: Session):
    s = ctx.wait(lambda v: v.home or v.popup or v.btn(HOME) or v.btn(BACK), "主页导航")
    if s.home:
        return s
    if s.popup:
        raise DailyError(f"请先关闭当前弹窗 {s.describe()}")
    if s.scene not in ("Home", "Shop", "Tavern", "QuestSelect", "IdleExploration",
                        "UnionRequest", "DisasterTop"):
        raise DailyError(f"请返回主页后运行日常，当前 {s.describe()}")
    if not s.btn(HOME) and s.scene in ("IdleExploration", "UnionRequest", "DisasterTop"):
        ctx.click(s, BACK, "返回上一级")
        s = ctx.wait(lambda v: v.home or v.btn(HOME), "底部导航")
    if not s.home:
        ctx.click(s, HOME, "返回主页")
    return ctx.wait(lambda v: v.home and v.btn(ADVENTURE), "主页", stable=.2)


def adventure(ctx):
    s = ctx.task_screen()
    if s.scene == "UnionRequest" and not s.popup:
        ctx.click(s, BACK, "返回冒险")
    elif s.scene != "QuestSelect":
        ctx.click(home(ctx), ADVENTURE, "进入冒险")
    return ctx.wait(lambda v: v.scene == "QuestSelect" and not v.popup and
                    find(v.ui, "RootUI/UIGroup/Scene_QuestTop/ButtonGroup"), "冒险入口")
