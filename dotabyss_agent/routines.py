"""教学任务的通用扫荡 DSL 和用户保存的编排。"""
from .execution import ExecutionResult, ExecutionStatus, Routine
from .macros import TransitionTimeout
from .sweep_dsl import generic_sweep, load_saved_routines, save_program

_BUILTIN_ROUTINES: dict[str, Routine] = {
    "generic_sweep": generic_sweep,
}
ROUTINES: dict[str, Routine] = dict(_BUILTIN_ROUTINES)


def reload_saved() -> None:
    """把 tasks/routines/*.json 的已存编排并入注册表（新存盘后调用）。"""
    saved = load_saved_routines()
    ROUTINES.clear()
    ROUTINES.update(_BUILTIN_ROUTINES)
    ROUTINES.update(saved)


def available_routines() -> tuple[str, ...]:
    return tuple(sorted(ROUTINES))


def run_routine(name: str, device, params: dict | None = None, *, log=print,
                stop_event=None, frame_cb=None) -> ExecutionResult:
    """统一 routine 查找、调用与异常语义。"""
    fn = ROUTINES.get(str(name))
    if fn is None:
        return ExecutionResult(
            ExecutionStatus.PARTIAL,
            detail=f"未知 routine: {name}（可用: {', '.join(available_routines())}）",
        )
    try:
        raw = fn(device, params or {}, log=log, stop_event=stop_event,
                 frame_cb=frame_cb)
    except TransitionTimeout as exc:
        return ExecutionResult(ExecutionStatus.BLOCKED, detail=str(exc))
    except Exception as exc:
        return ExecutionResult(
            ExecutionStatus.PARTIAL,
            detail=f"{exc.__class__.__name__}: {exc}",
        )
    if isinstance(raw, ExecutionResult):
        return raw
    return ExecutionResult.from_mapping(raw)


def save_and_register(name: str, params: dict) -> str:
    """存盘编排并即刻注册；返回文件路径字符串。名称/参数不合法抛 ValueError。"""
    f = save_program(name, params)
    reload_saved()
    return str(f)


reload_saved()   # 进程启动即加载已存编排（LLM 可按名直调）
