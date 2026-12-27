"""深渊模型配置。密钥只在 Python 端解析，不读回到界面。"""
import json
import threading
from pathlib import Path

from .config import ACTIVE_PROVIDER, LOCAL_DIR, PROVIDERS
from .settings import write_json

STORE_PATH = LOCAL_DIR / "providers.json"


def discover_models(base_url: str, api_key: str = "", timeout: float = 15.0) -> list[str]:
    from openai import OpenAI
    with OpenAI(api_key=api_key or "EMPTY", base_url=base_url.strip(),
                timeout=timeout, max_retries=0) as client:
        return sorted(m.id for m in client.models.list())


class ModelStore:
    def __init__(self, path: Path = STORE_PATH):
        self.path = path
        self._lock = threading.RLock()
        self._active = ACTIVE_PROVIDER
        self._items = {}
        self.problem = ""
        if not path.exists():
            self._items = {name: {k: str(v) for k, v in cfg.items()}
                           for name, cfg in PROVIDERS.items()}
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            items = data["providers"]
            if not isinstance(data.get("active", ""), str) or not isinstance(items, dict) or not all(
                isinstance(c, dict) and isinstance(c.get("base_url"), str)
                and isinstance(c.get("model"), str)
                and all(isinstance(c.get(k), (str, type(None))) for k in ("api_key", "key_path"))
                for c in items.values()
            ):
                raise ValueError
            self._items = items
            self._active = data.get("active", "")
        except (ValueError, TypeError, KeyError, OSError):
            self.problem = "无法读取 providers.json，已保留原文件。请检查配置后重启。"

    def names(self):
        with self._lock:
            return sorted(self._items)

    def active(self):
        with self._lock:
            return self._active if self._active in self._items else next(iter(self._items), "")

    def get(self, name):
        with self._lock:
            if name not in self._items:
                raise ValueError("找不到该模型配置")
            return dict(self._items[name])

    def key(self, name, *, endpoint=None):
        cfg = self.get(name)
        if endpoint is not None and endpoint.rstrip("/") != cfg["base_url"].rstrip("/"):
            raise ValueError("更换服务地址后请重新填写密钥")
        key = cfg.get("api_key")
        if not key and cfg.get("key_path"):
            key = Path(cfg["key_path"]).read_text(encoding="utf-8-sig")
        if not key or not str(key).strip():
            raise ValueError("请先设置 API Key")
        return str(key).strip()

    def public(self):
        rows = []
        for name in self.names():
            cfg = self.get(name)
            key = cfg.get("key_path")
            try:
                ready = bool((cfg.get("api_key") or "").strip()) or bool(key and Path(key).is_file())
            except (ValueError, OSError):
                ready = False
            rows.append(dict(name=name, url=cfg["base_url"], model=cfg["model"],
                             active=name == self.active(), ready=ready))
        return rows

    def _commit(self, items, active):
        if self.problem:
            raise ValueError(self.problem)
        write_json(self.path, {"active": active, "providers": items})
        self._items, self._active = items, active

    def upsert(self, name: str, base_url: str, model: str, api_key: str = "", *, editing=False):
        name, base_url, model = name.strip(), base_url.strip(), model.strip()
        if not name or not model:
            raise ValueError("请填写名称和模型名")
        if not base_url.startswith(("http://", "https://")):
            raise ValueError("服务地址应以 http:// 或 https:// 开头")
        with self._lock:
            if name in self._items and not editing:
                raise ValueError("名称已使用，请换一个名称或编辑已有服务")
            entry = dict(base_url=base_url, model=model)
            if api_key.strip():
                entry["api_key"] = api_key.strip()
            elif editing:
                old = self.get(name)
                if base_url.rstrip("/") != old["base_url"].rstrip("/"):
                    raise ValueError("更换服务地址后请重新填写密钥")
                entry.update({k: old[k] for k in ("key_path", "api_key") if k in old})
            else:
                raise ValueError("请填写 API Key，本地免密服务可填写 EMPTY")
            self._commit({**self._items, name: entry}, self.active() or name)

    def remove(self, name):
        with self._lock:
            self.get(name)
            items = {k: v for k, v in self._items.items() if k != name}
            self._commit(items, self.active() if self.active() in items else next(iter(items), ""))

    def set_active(self, name):
        with self._lock:
            self.get(name)
            self._commit(self._items, name)


store = ModelStore()
