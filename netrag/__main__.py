"""Start the local NetRAG service without exporting environment variables."""

import argparse
from pathlib import Path

import uvicorn

from .app import create_app
from .providers import ENV_FILE


def main() -> None:
    parser = argparse.ArgumentParser(description="启动计算机网络问答服务")
    corpus = parser.add_mutually_exclusive_group()
    corpus.add_argument("--data-dir", type=Path, help="用指定目录或 JSONL 文件替代内置真题")
    corpus.add_argument("--demo", action="store_true", help="仅加载原创考点卡")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8000, type=int)
    args = parser.parse_args()
    uvicorn.run(create_app(data_dir=args.data_dir, demo=args.demo, env_file=ENV_FILE),
                host=args.host, port=args.port)


if __name__ == "__main__":
    main()
