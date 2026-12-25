"""Launch the optional, fully local Windows/Vulkan stack from the repository root."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / ".models"
SERVER = MODELS / "llama-b8469" / "llama-server.exe"
EMBED = MODELS / "bge-small-zh-v1.5"
LLM = MODELS / "qwen3-4b-instruct-2507" / "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
RANKER = MODELS / "qwen3-reranker-0.6b" / "qwen3-reranker-0.6b-q8_0.gguf"
LLM_NAME = "qwen3-4b-instruct-2507-q4km"
RANKER_NAME = "qwen3-reranker-0.6b-q8"


def _stop(process: subprocess.Popen) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def _serve(stack: ExitStack, http: httpx.Client, port: int, model: Path, alias: str, *args: str) -> None:
    base = f"http://127.0.0.1:{port}"
    try:
        response = http.get(base + "/v1/models")
    except httpx.ConnectError:
        pass
    else:
        if response.is_success and any(m.get("id") == alias for m in response.json().get("data", [])):
            print(f"复用 {alias} · {port}", flush=True)
            return
        raise RuntimeError(f"端口 {port} 正被其他服务使用。")

    log_file = ROOT / "eval_local" / f"llama-{port}.log"
    log_file.parent.mkdir(exist_ok=True)
    log = stack.enter_context(log_file.open("ab"))
    process = subprocess.Popen(
        [str(SERVER), "--model", str(model), "--alias", alias, "--host", "127.0.0.1", "--port", str(port),
         "--device", "Vulkan0", "--gpu-layers", "99", "--ctx-size", "8192", *args],
        stdout=log, stderr=subprocess.STDOUT, cwd=ROOT,
        env={k: v for k, v in os.environ.items() if not k.upper().endswith("_API_KEY")},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    stack.callback(_stop, process)
    print(f"正在加载 {alias}…", flush=True)
    until = time.monotonic() + 120
    while process.poll() is None and time.monotonic() < until:
        try:
            if http.get(base + "/health").is_success:
                return
        except httpx.TransportError:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"{alias} 启动失败，详见 {log_file}")


def main() -> None:
    with ExitStack() as stack:
        http = stack.enter_context(httpx.Client(timeout=3, trust_env=False))
        try:
            web = http.get("http://127.0.0.1:8000/api/health")
        except httpx.ConnectError:
            pass
        else:
            if web.is_success and "exam_count" in web.json():
                raise RuntimeError("8000 端口已有 NetRAG 实例。请先停止该实例，再切换到本地模型。")
            raise RuntimeError("端口 8000 已被占用。")
        for path in (SERVER, EMBED / "config.json", LLM, RANKER):
            if not path.is_file():
                raise RuntimeError(f"缺少本地模型或程序 {path}。使用内置题库与 API 请运行 python -m netrag。")
        _serve(stack, http, 8090, LLM, LLM_NAME, "--parallel", "1", "--seed", "408")
        _serve(stack, http, 8092, RANKER, RANKER_NAME, "--parallel", "8", "--batch-size", "2048",
               "--ubatch-size", "2048", "--rerank", "--pooling", "rank")
        print("正在预热本地模型…", flush=True)
        http.post("http://127.0.0.1:8092/reranking", timeout=90, json={
            "query": "如何查找网络地址？",
            "documents": [("网络地址由 IP 地址与子网掩码按位与得到。" * 10) + str(i) for i in range(8)],
        }).raise_for_status()
        http.post("http://127.0.0.1:8090/v1/chat/completions", timeout=90, json={
            "model": LLM_NAME, "messages": [{"role": "user", "content": "你好"}], "max_tokens": 3,
        }).raise_for_status()

        for key in ("NETRAG_RERANKER_MODEL", "NETRAG_RERANKER_API_KEY", "NETRAG_RERANKER_API_MODEL",
                    "NETRAG_LLM_API_KEY", "NETRAG_DATA_DIR"):
            os.environ.pop(key, None)
        os.environ.update(
            NETRAG_PROVIDER="custom",
            HF_HUB_OFFLINE="1", OMP_NUM_THREADS="4", MKL_NUM_THREADS="4",
            NETRAG_EMBEDDING_MODEL=str(EMBED), NETRAG_RERANKER_URL="http://127.0.0.1:8092",
            NETRAG_RERANK_K="8", NETRAG_USE_FAISS="1", NETRAG_USE_JIEBA="1",
            NETRAG_LLM_BASE_URL="http://127.0.0.1:8090/v1", NETRAG_LLM_MODEL=LLM_NAME,
            NETRAG_LLM_JSON_MODE="1", NETRAG_LLM_TIMEOUT="4",
        )
        import uvicorn
        from .app import create_app

        data = ROOT / "local_data" / "documents.jsonl"
        uvicorn.run(create_app(data if data.exists() else None), host="127.0.0.1", port=8000)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, httpx.HTTPError, ValueError) as exc:
        sys.exit(str(exc))
