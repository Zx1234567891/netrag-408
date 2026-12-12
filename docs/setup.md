# NetRAG 408 配置指南

[返回项目首页](../README.md) · [系统设计](design.md) · [检索评测环境](retrieval-v1.5.md)

以下命令在仓库根目录的 PowerShell 中执行。请先按[快速开始](../README.md#快速开始)创建虚拟环境并安装基础依赖。在 macOS 或 Linux 上，虚拟环境的解释器路径为 `.venv/bin/python`。

默认检索使用 BM25F 和基于 TF-IDF、考点特征的余弦相似度。可以只导入题库，也可以单独启用向量模型、重排或生成服务。切换启动方式前，先在原终端按 `Ctrl+C` 停止占用 8000 端口的工作台。

## 导入真题

导入器接受数据层交付包 RAR、解压后的目录或 `data/structured/questions.jsonl`。将示例文件名替换为本地路径。读取 RAR 需要支持该格式的 `tar` 或 `bsdtar`，也可先自行解压。

```powershell
.\.venv\Scripts\python.exe -m netrag.import_data "data-layer.rar" --output local_data
.\.venv\Scripts\python.exe -m netrag --data-dir local_data
```

追加资料时，将原包和补充包一起传入。导入器会校验全部输入，再整体替换索引数据。重复题号会中止导入并保留旧库。

```powershell
.\.venv\Scripts\python.exe -m netrag.import_data "original.rar" "extra/questions.jsonl" --output local_data
```

导入器只读取结构化记录，筛选计算机网络科目并重建索引和频次。界面会提示缺图、缺解析或勘误。原始资料、私有题库、模型、密钥和本地评测输出均由 `.gitignore` 排除。

## 向量检索与重排

下例使用已导入的 `local_data`。使用演示库时，去掉最后一行的 `--data-dir local_data`。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-models.txt
$env:NETRAG_EMBEDDING_MODEL = "BAAI/bge-small-zh-v1.5"
$env:NETRAG_RERANKER_MODEL = "BAAI/bge-reranker-base"
$env:NETRAG_USE_JIEBA = "1"
$env:NETRAG_USE_FAISS = "1"
.\.venv\Scripts\python.exe -m netrag --data-dir local_data
```

首次启动会下载 [BGE 中文向量模型](https://huggingface.co/BAAI/bge-small-zh-v1.5) 和 [BGE 重排模型](https://huggingface.co/BAAI/bge-reranker-base)，也可直接提供本地模型目录。启动后在 [服务状态](http://127.0.0.1:8000/api/health) 检查实际后端。

使用 llama.cpp 托管 [Qwen3 重排模型](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B) 时，改设 `NETRAG_RERANKER_URL` 并取消 `NETRAG_RERANKER_MODEL`。重排服务会收到问题与候选文本。

| 参数 | 默认值 | 用途 |
| --- | ---: | --- |
| `NETRAG_CANDIDATE_K` | 20 | 召回候选数 |
| `NETRAG_RERANK_K` | 8 | 重排候选数 |
| `NETRAG_BM25_WEIGHT` | 1 | 关键词通道权重 |
| `NETRAG_DENSE_WEIGHT` | 1 | 向量通道权重 |

## 生成式回答

启动前设置 `NETRAG_LLM_BASE_URL`（例如 `http://127.0.0.1:11434/v1`）和 `NETRAG_LLM_MODEL`。服务需要鉴权时设置 `NETRAG_LLM_API_KEY`，支持 JSON 输出时可启用 `NETRAG_LLM_JSON_MODE=1`。

系统向该地址的 `/chat/completions` 发送问题及检索证据。使用本地真题库时，重排和生成都应选用有权接收资料的服务。生成服务未配置、请求失败或引用校验失败时，系统使用本地证据回答。资料不足时会提示补充条件。部分数值题由内置计算器直接求解。

## Windows 本地模型

需要 Vulkan 环境、`requirements-models.txt` 中的依赖，以及下列本地文件。模型和二进制程序需自行准备。

```text
.models/llama-b8469/llama-server.exe    （含配套 Vulkan 运行库）
.models/bge-small-zh-v1.5/             （完整模型目录）
.models/qwen3-reranker-0.6b/qwen3-reranker-0.6b-q8_0.gguf
.models/qwen3-4b-instruct-2507/Qwen3-4B-Instruct-2507-Q4_K_M.gguf
```

```powershell
.\.venv\Scripts\python.exe -X utf8 -m netrag.local
```

启动器使用 8090 端口生成答案、8092 端口重排候选，预热后在 8000 端口启动工作台。它会复用同名模型服务，关闭时仅停止本次启动的子进程。检测到 `local_data/documents.jsonl` 时加载真题，否则使用演示库。

[回到快速开始](../README.md#快速开始) · [检查本地服务](http://127.0.0.1:8000/api/health)
