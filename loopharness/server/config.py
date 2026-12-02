"""配置持久化与原生模型工厂。"""
import json

from ..llm.mock_model import MockChatModel
from ..llm.openai_model import OpenAiChatModel
from ..sessions import data_dir

CONFIG_PATH = data_dir() / "config.json"


def load_config() -> dict:
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_config(cfg: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def build_model(cfg: dict):
    """有 api-key 就用真模型，否则自动降级 Mock —— 开箱即跑。"""
    base = (cfg.get("baseUrl") or "").strip()
    key = (cfg.get("apiKey") or "").strip()
    name = (cfg.get("model") or "").strip()
    if base and key and name:
        return OpenAiChatModel(base, key, name, cfg.get("endpoint") or "/chat/completions")
    return MockChatModel()