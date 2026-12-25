# NetRAG 408 配置指南

[返回项目首页](../README.md) · [系统设计](design.md) · [检索评测环境](retrieval-v1.5.md)

以下命令在仓库根目录的 PowerShell 中执行。请先按[快速开始](../README.md#快速开始)创建虚拟环境并安装基础依赖。在 macOS 或 Linux 上，虚拟环境的解释器路径为 `.venv/bin/python`。

默认加载[内置的 162 道真题和 60 张考点卡](../netrag/data/)，启动时在内存中建立索引。未配置服务时，使用 BM25F 和基于 TF-IDF、考点特征的余弦相似度，离线提供检索、题号直答和公式计算。`python -m netrag --demo` 可切换为仅考点模式。

## 云端重排与生成

1. 在仓库根目录将 [`.env.example`](../.env.example) 复制为 `.env`。已存在时直接编辑，保留原有配置。
2. 按下表任选一种服务，只填对应的一行。密钥仅保存在服务端。请勿提交 `.env` 或把密钥写进前端代码。
3. 在原终端按 `Ctrl+C` 停止旧服务，再运行 `python -m netrag`。Docker 运行时加 `--env-file .env`。

| 服务商 | 本机填写的变量 | 默认重排模型 | 默认生成模型 |
| --- | --- | --- | --- |
| [硅基流动中国站](https://cloud.siliconflow.cn/account/ak) | `SILICONFLOW_API_KEY` | `Qwen/Qwen3-Reranker-0.6B` | `Qwen/Qwen3-8B` |
| [阿里云百炼北京](https://bailian.console.aliyun.com/cn-beijing/model/settings/api-key) | `DASHSCOPE_API_KEY` | `qwen3-rerank` | `qwen-plus` |

百炼请使用[通用 API Key](https://help.aliyun.com/zh/model-studio/get-api-key)。以 `sk-sp-` 开头的[订阅套餐密钥限交互式工具使用](https://help.aliyun.com/zh/model-studio/more-tools)，应用后端会在本地拒绝这类配置。两种服务的密钥都存在时，用 `NETRAG_PROVIDER=siliconflow` 或 `NETRAG_PROVIDER=dashscope` 指定其一。系统环境变量优先于 `.env`。可用 `NETRAG_RERANKER_API_MODEL` 和 `NETRAG_LLM_MODEL` 指定同一服务商的其他兼容模型。

**验证调用**　点击左下角「知识库与服务」，或打开[服务状态](http://127.0.0.1:8000/api/health)。检查 `knowledge_base=bundled`、`exam_count=162`、`concept_count=60`，以及 `rerank_provider`、`llm_provider`。这些字段只说明加载的配置。选「混合检索」并提问「TCP 三次握手为什么需要第三次确认？」，在「本次查询」查看重排和生成结果。接口响应中的 `query_info.rerank_status` 和 `generation_status` 取值如下。

| 值 | 含义 |
| --- | --- |
| `applied` | 已采用模型结果。重排可能命中缓存 |
| `skipped` | 本次没有使用模型，例如按题号直接查答案 |
| `fallback` | 超时、鉴权失败、返回异常或引用校验未通过，改用本地结果 |

**数据与费用**　已配置的重排服务会接收问题和候选片段，生成服务会接收问题及选中的证据。调用可能产生费用。仅检索也可能触发重排。精确题号查询直接读取题库，公式计算由本地完成。云端重排默认超时 4 秒，生成默认 20 秒，可用 `NETRAG_RERANKER_TIMEOUT`、`NETRAG_LLM_TIMEOUT` 调整。调用耗时包含网络和模型处理时间。

硅基流动使用[重排接口](https://docs.siliconflow.cn/docs/api/rerank-post)与[对话接口](https://docs.siliconflow.cn/docs/api/chat-completions-post)。百炼使用[兼容模式重排接口](https://help.aliyun.com/zh/model-studio/text-rerank-api)与[结构化对话](https://help.aliyun.com/zh/model-studio/qwen-structured-output)。如需自定义服务，设 `NETRAG_PROVIDER=custom`，再按下文分别配置。自定义地址只使用对应的独立密钥。

### 百炼联调记录

v1.6 在内置库中逐题测试 `2024_38` 形式的 ID、中文年份题号、选定年份后仅输入题号三种写法，162 × 3 次均返回指定题目与解析。

另用「TCP 三次握手为什么需要第三次确认？」发起一次混合问答。检索先在本地进行，百炼北京地域的 `qwen3-rerank` 返回 8 条评分结果，前三条依次是 `concept-tcp-handshake`、`2019_39`、`2026_47`。`qwen-plus` 的回答说明服务端借第三步确认客户端收到了自己的 SYN+ACK，引用了第一张卡。两次请求均为 HTTP 200，重排和生成的状态均为 `applied`。

服务端单次耗时 2944.98 ms，不含模型加载和浏览器渲染。该样例只验证接口、引用和回退状态。尚无云模型的整组 Precision@3、答案准确率或幻觉率结论。硅基流动接口通过模拟响应测试。

## 导入真题

仅在替换内置真题或复现历史导入库时需要这一步。导入器接受数据层交付包 RAR、解压后的目录或 `data/structured/questions.jsonl`。将示例文件名替换为本地路径。读取 RAR 需要支持该格式的 `tar` 或 `bsdtar`，也可先自行解压。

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

自定义重排服务可设置 `NETRAG_RERANKER_URL`（完整接口地址）、`NETRAG_RERANKER_API_KEY` 和 `NETRAG_RERANKER_API_MODEL`。本地交叉编码器和 HTTP 重排只启用一个。下例使用内置题库和本地模型。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-models.txt
$env:NETRAG_EMBEDDING_MODEL = "BAAI/bge-small-zh-v1.5"
$env:NETRAG_RERANKER_MODEL = "BAAI/bge-reranker-base"
$env:NETRAG_USE_JIEBA = "1"
$env:NETRAG_USE_FAISS = "1"
.\.venv\Scripts\python.exe -m netrag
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

启动器使用 8090 端口生成答案、8092 端口重排候选，预热后在 8000 端口启动工作台。它会复用同名模型服务，关闭时仅停止本次启动的子进程。检测到 `local_data/documents.jsonl` 时加载自定义题库，否则使用内置真题。此启动方式不读取云端配置。

[回到快速开始](../README.md#快速开始) · [检查本地服务](http://127.0.0.1:8000/api/health)
