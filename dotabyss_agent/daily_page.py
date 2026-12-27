"""固定日常清单。与教学模式只共享本机设备和任务互斥状态。"""
import json
import threading
import time

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import (
    CaptionLabel, CardWidget, CheckBox, ComboBox, FluentIcon as FIF,
    PrimaryPushButton, ProgressBar, PushButton, StrongBodyLabel, TextEdit, TitleLabel,
)

from . import runner
from .abyss_battle import BattleStrategy
from .config import LOCAL_DIR

SETTINGS = LOCAL_DIR / "daily_settings.json"
STRATEGIES = (BattleStrategy.COLLAPSE, BattleStrategy.AUTO)


class DailyPage(QWidget):
    progress = Signal(dict)
    message = Signal(str)

    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.setObjectName("dailyPage")
        self.state = state
        self.checks = {}
        self.status = {}
        self.active = []
        self.completed = 0
        self.busy = False

        header = QHBoxLayout()
        title = QVBoxLayout()
        title.addWidget(TitleLabel("清日常"))
        title.addWidget(CaptionLabel("从游戏主页开始，按清单顺序执行。仅使用免费次数。"))
        header.addLayout(title)
        header.addStretch(1)
        self.btn_all = PrimaryPushButton(FIF.PLAY, "运行全部")
        self.btn_sel = PushButton("运行勾选")
        self.btn_stop = PushButton(FIF.PAUSE, "停止")
        for w in (self.btn_all, self.btn_sel, self.btn_stop):
            header.addWidget(w)

        tasks = CardWidget()
        rows = QVBoxLayout(tasks)
        rows.setContentsMargins(18, 14, 18, 14)
        rows.setSpacing(2)
        caption = QHBoxLayout()
        caption.addWidget(StrongBodyLabel("日常清单"))
        caption.addStretch(1)
        self.selection = CaptionLabel()
        caption.addWidget(self.selection)
        rows.addLayout(caption)
        rows.addSpacing(5)
        for task in runner.TASKS:
            line = QHBoxLayout()
            box = CheckBox(task.name)
            self.checks[task.id] = box
            line.addWidget(box)
            line.addStretch(1)
            state_label = CaptionLabel("待运行")
            self.status[task.id] = state_label
            line.addWidget(state_label)
            state_label.setTextColor("#626870", "#aeb5bd")
            note = CaptionLabel(task.note)
            note.setTextColor("#5a6571", "#b3bdc8")
            note.setContentsMargins(30, 0, 0, 0)
            rows.addStretch(1)
            rows.addLayout(line)
            rows.addWidget(note)
            rows.addStretch(1)
            box.stateChanged.connect(self._selection_changed)

        settings = CardWidget()
        style = QHBoxLayout(settings)
        style.setContentsMargins(16, 12, 16, 12)
        style.addWidget(StrongBodyLabel("迎击战策略"))
        style.addStretch(1)
        self.strategy = ComboBox()
        self.strategy.addItems([s.label for s in STRATEGIES])
        self.strategy.setMinimumWidth(130)
        self.strategy.setToolTip("崩坏连打会关闭游戏 AUTO，普通战斗会自动切回 AUTO")
        style.addWidget(self.strategy)
        self._restore()
        self.strategy.currentIndexChanged.connect(self._save)

        card = CardWidget()
        info = QVBoxLayout(card)
        info.setContentsMargins(16, 16, 16, 16)
        info.setSpacing(12)
        bar = QHBoxLayout()
        self.status_label = StrongBodyLabel("等待开始")
        self.count = CaptionLabel(f"0 / {len(runner.TASKS)}")
        bar.addWidget(self.status_label)
        bar.addStretch(1)
        bar.addWidget(self.count)
        info.addLayout(bar)
        self.bar = ProgressBar()
        self.bar.setRange(0, len(runner.TASKS))
        self.bar.setValue(0)
        info.addWidget(self.bar)
        self.log_box = TextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setPlaceholderText("这里会显示任务进度、战斗结果和领奖记录。")
        self.log_box.document().setMaximumBlockCount(1600)
        info.addWidget(self.log_box, 1)
        right = QVBoxLayout()
        right.setSpacing(12)
        right.addWidget(settings)
        right.addWidget(card, 1)
        body = QHBoxLayout()
        body.setSpacing(14)
        body.addWidget(tasks, 11)
        body.addLayout(right, 10)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(18)
        root.addLayout(header)
        root.addLayout(body, 1)

        self.btn_all.clicked.connect(lambda: self.start(list(self.checks)))
        self.btn_sel.clicked.connect(lambda: self.start(self.checked()))
        self.btn_stop.clicked.connect(self.stop)
        self.message.connect(self.log_box.append)
        self.progress.connect(self._progress)
        state.sig.running.connect(self._on_running)
        self._on_running(False)

    def _restore(self):
        try:
            data = json.loads(SETTINGS.read_text(encoding="utf-8"))
            for key, box in self.checks.items():
                box.setChecked(key in data.get("checked", []))
            self.strategy.setCurrentIndex(STRATEGIES.index(BattleStrategy(data["strategy"])))
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            self.strategy.setCurrentIndex(0)

    def _save(self):
        data = {"strategy": self.selected_strategy().value, "checked": self.checked()}
        try:
            SETTINGS.parent.mkdir(exist_ok=True)
            path = SETTINGS.with_suffix(".tmp")
            path.write_text(json.dumps(data), encoding="utf-8")
            path.replace(SETTINGS)
        except OSError as exc:
            self.message.emit(f"未能保存日常设置 · {exc}")

    def selected_strategy(self):
        return STRATEGIES[self.strategy.currentIndex()]

    def checked(self):
        return [key for key, box in self.checks.items() if box.isChecked()]

    def _selection_changed(self):
        self._update_selection()
        if hasattr(self, "log_box"):
            self._save()

    def _update_selection(self):
        n = len(self.checked())
        self.selection.setText(f"已勾选 {n} / {len(self.checks)}")
        self.btn_sel.setEnabled(not self.busy and n > 0)

    def _on_running(self, busy):
        self.busy = busy
        self.btn_all.setEnabled(not busy)
        self.btn_stop.setEnabled(busy and bool(self.active))
        self.strategy.setEnabled(not busy)
        for box in self.checks.values():
            box.setEnabled(not busy)
        self._update_selection()
        if not busy and self.active:
            for key in self.active:
                if self.status[key].text() in ("排队", "执行中"):
                    self.status[key].setText("未执行")
            if self.completed == len(self.active):
                self.status_label.setText("本轮已完成")
            elif self.state.stop_event.is_set():
                self.status_label.setText("已停止")
            else:
                self.status_label.setText("已停止，请检查游戏画面")
            self.active = []

    def start(self, ids, strategy=None):
        if not ids or self.busy or (self.state.worker and self.state.worker.is_alive()):
            return False
        tasks = runner.select(ids)
        strategy = self.selected_strategy() if strategy is None else BattleStrategy(strategy)
        self.active = [t.id for t in tasks]
        self.completed = 0
        self.log_box.clear()
        self.status_label.setText("正在连接游戏")
        self.bar.setRange(0, len(tasks))
        self.bar.setValue(0)
        self.count.setText(f"0 / {len(tasks)}")
        for key, label in self.status.items():
            label.setText("排队" if key in self.active else "—")
            label.setTextColor("#626870", "#aeb5bd")
            label.setToolTip("")
        self.state.stop_event.clear()
        self.state.mode = "daily"
        self.state.current_ids = self.active.copy()
        self.state.worker = threading.Thread(target=self._work, args=(self.active, strategy), daemon=True)
        self.state.sig.running.emit(True)
        self.state.worker.start()
        return True

    def stop(self):
        self.state.stop_event.set()
        self.btn_stop.setEnabled(False)
        self.status_label.setText("正在停止")

    def _progress(self, event):
        key = event["task"]
        label = self.status[key]
        if event["type"] == "start":
            self.status_label.setText(f"正在执行 · {self.checks[key].text()}")
            label.setText("执行中")
            label.setTextColor("#0067c0", "#76cfff")
            return
        label.setToolTip(event.get("detail", ""))
        if event["status"] == "done":
            label.setText("完成")
            label.setTextColor("#107c41", "#67d4a0")
            self.completed += 1
            self.bar.setValue(self.completed)
            self.count.setText(f"{self.completed} / {len(self.active)}")
        else:
            label.setText("已停止" if event["status"] == "incomplete" else "需检查")
            label.setTextColor("#a35609", "#efb464")

    def _work(self, ids, strategy):
        def report(event):
            self.progress.emit(event)
            if event["type"] == "result":
                self.state.sig.result.emit({**event, "mode": "daily"})

        def log(line):
            self.message.emit(time.strftime("%H:%M:%S  ") + line)
            self.state.sig.log.emit(line)

        try:
            runner.run_selected(ids, strategy=strategy, log=log, stop_event=self.state.stop_event,
                                event_cb=report, frame_cb=self.state.sig.frame.emit,
                                _device=self.state.get_bridge())
        except Exception as exc:
            log(f"连接或执行异常 · {exc}")
            report(dict(type="result", task=ids[0], status="error", detail=str(exc), steps=0))
        finally:
            self.state.clear_run()
            self.state.sig.running.emit(False)
