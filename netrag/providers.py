"""Server-only API presets. A shared key is scoped to one provider's own endpoints."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values


ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


@dataclass(frozen=True)
class Provider:
    name: str
    chat_base: str
    chat_model: str
    rerank_url: str
    rerank_model: str
    key: str = field(repr=False)


def load_env(path: Path = ENV_FILE) -> None:
    """Do not search parent directories or interpolate unrelated system secrets."""
    if not path.is_file():
        return
    for key, value in dotenv_values(path, encoding="utf-8-sig", interpolate=False).items():
        if key.startswith("NETRAG_") or key in {"SILICONFLOW_API_KEY", "DASHSCOPE_API_KEY"}:
            if value is not None:
                os.environ.setdefault(key, value.strip())


def cloud_provider() -> Provider | None:
    mode = os.getenv("NETRAG_PROVIDER", "auto").strip().lower() or "auto"
    if mode == "custom":
        return None
    keys = {
        "siliconflow": os.getenv("SILICONFLOW_API_KEY", "").strip(),
        "dashscope": os.getenv("DASHSCOPE_API_KEY", "").strip(),
    }
    if mode == "auto":
        enabled = [name for name, key in keys.items() if key]
        if not enabled:
            return None
        if len(enabled) > 1:
            raise ValueError("检测到两种服务的密钥，请将 NETRAG_PROVIDER 设为 siliconflow 或 dashscope。")
        mode = enabled[0]
    if mode not in keys:
        raise ValueError("NETRAG_PROVIDER 支持 auto、siliconflow、dashscope 或 custom。")
    key = keys[mode]
    if not key:
        raise ValueError(f"请配置 {mode.upper()}_API_KEY，或设为 NETRAG_PROVIDER=auto 离线运行。")
    if key.startswith("sk-sp-"):
        raise ValueError("百炼订阅套餐密钥不能用于应用后端。请使用百炼通用 API Key 或硅基流动密钥。")
    if not key.isascii() or not key.isprintable() or " " in key:
        raise ValueError("API 密钥格式有误，请检查 .env。")
    if mode == "siliconflow":
        return Provider(mode, "https://api.siliconflow.cn/v1", "Qwen/Qwen3-8B",
                        "https://api.siliconflow.cn/v1/rerank", "Qwen/Qwen3-Reranker-0.6B", key)
    return Provider(mode, "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus",
                    "https://dashscope.aliyuncs.com/compatible-api/v1/reranks", "qwen3-rerank", key)
