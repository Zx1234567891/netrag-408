"""Always isolate tests from the developer's corpus, provider keys and model settings."""

import os

import pytest


@pytest.fixture(autouse=True)
def clean_netrag_environment(monkeypatch):
    # Use a copy so that variables loaded by dotenv inside a test cannot persist.
    monkeypatch.setattr(os, "environ", {
        k: v for k, v in os.environ.items()
        if not k.startswith("NETRAG_") and k not in {"SILICONFLOW_API_KEY", "DASHSCOPE_API_KEY"}
    })
