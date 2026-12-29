"""深渊可选的图像复核和卡房辅助。固定日常无需模型。"""
import base64
import json
import re
import time

import numpy as np
from openai import OpenAI

from .config import MAX_COMPLETION_TOKENS
from .images import encode_png
from .modelstore import store
from . import usage


class BrainError(RuntimeError):
    pass


class Brain:
    def __init__(self, provider: str | None = None, *, allow_rescue: bool = False):
        self.allow_rescue = allow_rescue
        name = provider or store.active()
        cfg = store.get(name)
        self.client = OpenAI(api_key=store.key(name, endpoint=cfg["base_url"]), base_url=cfg["base_url"],
                             timeout=20.0, max_retries=0)
        self.model = cfg["model"]
        self.provider = name
        self.task_ctx: str | None = None    # 用量统计的任务归属，各运行入口赋值

    # ---- 基础调用 -----------------------------------------------------

    @staticmethod
    def _detail_num(detail, key: str):
        """usage.xxx_details 里的子计数（各端点兼容度不一，缺省即 None）。"""
        v = getattr(detail, key, None) if detail is not None else None
        return v if isinstance(v, (int, float)) else None

    def _chat(self, content: list, system: str = "只返回一个 JSON 对象。", scene: str = "misc") -> str:
        """全项目唯一 chat 出口；每次调用（无论成败）落一条用量记录。"""
        started = time.monotonic()
        try:
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": content},
                ],
                max_completion_tokens=MAX_COMPLETION_TOKENS,
            )
        except Exception as e:
            usage.record(scene=scene, provider=self.provider, model=self.model,
                         task=self.task_ctx, ok=False,
                         latency_s=time.monotonic() - started,
                         err=type(e).__name__)
            raise
        u = resp.usage
        completion = getattr(u, "completion_tokens", None)
        usage.record(scene=scene, provider=self.provider, model=self.model,
                     task=self.task_ctx, ok=True,
                     prompt_tokens=getattr(u, "prompt_tokens", None),
                     completion_tokens=completion,
                     cached_tokens=self._detail_num(
                         getattr(u, "prompt_tokens_details", None), "cached_tokens"),
                     reasoning_tokens=self._detail_num(
                         getattr(u, "completion_tokens_details", None), "reasoning_tokens"),
                     total_tokens=getattr(u, "total_tokens", None),
                     latency_s=time.monotonic() - started)
        return resp.choices[0].message.content or ""

    @staticmethod
    def _image_part(frame_bgr: np.ndarray) -> dict:
        try:
            png = encode_png(frame_bgr)
        except (ValueError, RuntimeError) as exc:
            raise BrainError("画面编码失败") from exc
        b64 = base64.b64encode(png).decode("ascii")
        return {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}

    @staticmethod
    def _parse_json(text: str) -> dict:
        text = text.strip()
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if not m:
            raise BrainError(f"模型未返回 JSON: {text[:200]}")
        return json.loads(m.group(0))

    def read_json_from_image(self, frame_bgr: np.ndarray, instruction: str,
                             scene: str = "vision_read") -> dict:
        """识别代码图标或复核事件选项，输入为当次画面。"""
        text = self._chat(
            [{"type": "text", "text": instruction}, self._image_part(frame_bgr)],
            system="你是画面识读助手，只输出一个 JSON 对象，禁止输出其他文字。",
            scene=scene,
        )
        return self._parse_json(text)

    def ask_json(self, instruction: str, text: str, scene: str = "misc") -> dict:
        """纯文本→JSON 问答（程序化逻辑失败时的 LLM 兜底决策用）。

        instruction 定角色与输出约束，text 是现场描述；要求两者都让模型只输出 JSON。
        """
        resp = self._chat(
            [{"type": "text", "text": text}],
            system=instruction,
            scene=scene,
        )
        return self._parse_json(resp)
