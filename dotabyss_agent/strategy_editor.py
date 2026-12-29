"""策略编辑器的数据源与离线试算。试算使用独立的单场进度，不连接游戏。"""
from dataclasses import asdict

from .battle_plans import (CONDITIONS, CRYSTALS, MAX_CONDITIONS, MAX_RULES, SCOPES, SLOTS,
                           Condition, Plan, PlanState, Rule, Situation, SlotState)


def editor_specs():
    def choices(table):
        return [{"id": k, "name": v} for k, v in table.items()]

    priority = Plan("", "条件优先", ("revive", "collapse", "gale"),
                    (Rule("assist", scope="battle", groups=((Condition("fallen", 1, "ge"),),),
                          reserve=True, cooldown=8),
                     Rule("front", groups=((Condition("discount"),),)),
                     Rule("back", 3), Rule("back", 2, 10)), ())
    single = Plan("", "单招起步", ("heal", "void", "gale"), (Rule("back"),), ())
    return dict(slots=choices(SLOTS), scopes=choices(SCOPES),
                conditions=[dict(id=k, **asdict(c)) for k, c in CONDITIONS.items()],
                conditionLimit=MAX_CONDITIONS, limit=MAX_RULES, order=list(CRYSTALS),
                crystals={k: dict(id=k, slot=c.slot, name=c.name, cost=c.cost, members=c.members,
                                  effect=c.effect) for k, c in CRYSTALS.items()},
                templates=[
                    dict(priority.export(), description="优先处理普通房复活和前排降费，满足人数时释放崩坏。"),
                    dict(single.export(), description="从一条后排虚空规则开始，可更换水晶和添加轮换。"),
                ])


def simulate(state: PlanState, data, commit=False):
    plan = state.plan
    slots = {s: SlotState(data["costs"][s], data["members"][s], True) for s in SLOTS}
    clock = data["elapsed"]
    situation = Situation(data["mana"], slots, room=data["room"], lowest=data["lowest"],
                          average=data["average"], fallen=data["fallen"], remaining=data["remaining"],
                          shield=data["phase"] == "shield", before=data["phase"] == "before")
    action = state.choose(situation, clock)
    if not action:
        return dict(ready=False, title="等待", detail=state.waiting or "当前没有满足条件的优先规则",
                    cursor=state.cursor)
    slot = action.rule.slot
    gem = plan.crystal(slot)
    detail = f"{action.name}  ·  {action.price} 费  ·  释放后剩余 {situation.mana - action.price} 点"
    if commit:
        state.confirm(action, clock, members=slots[slot].members, mana=situation.mana)
    return dict(ready=True, title=f"{SLOTS[slot]} · {gem.name}", slot=slot, price=action.price,
                detail=detail, cursor=state.cursor)
