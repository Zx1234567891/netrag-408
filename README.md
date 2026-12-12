# NetRAG 408 · 计算机网络复习工作台

面向考研 408 的计算机网络问答系统。可以按年份和题号查真题，用自然语言查考点，也可以输入 IPv4 子网或 TCP 窗口的数值题，查看公式、计算过程和证据来源。

- **公开演示**：内置 60 张原创考点卡，覆盖计算机网络六章。无需模型或 API 密钥即可运行。
- **本地真题**：从数据层交付包导入 2009–2026 年的 162 道计网真题，与考点卡组成 222 条可检索记录。近五年频次只统计真题，原创资料在界面中单独标明。
- **检索与生成**：查询改写、BM25 与余弦向量检索、RRF 融合、Top-3 证据和可选 BGE 重排。生成支持本地资料回答、确定性计算和 OpenAI 兼容接口。

![公开演示界面](docs/demo.webp)

## 工作台

- **智能问答**支持按题号、考点和自然语言提问。可切换混合、BM25、向量三种策略，开启「仅检索」查看原始证据及各路排名。
- **题库浏览**可按章节、年份、来源和考点筛选。打开选择题可以先作答再核对解析，支持表格与公式。缺图、资料不足和勘误会在原题处提示。
- **考点分析**展示近五年频次与历年分布。点击考点即可查看对应真题。
- **我的收藏**保存题号与考点卡编号。最近 20 次提问和筛选条件保存在当前浏览器，答复只保留在页面内存中。支持深浅色模式、键盘和窄屏设备。

**v1.5 混合检索**在本地真题库上复测，36 条改写问题的 Precision@3 从 92/108（85.19%）提升到 **104/108（96.30%）**。分开计算，真题回归改写命中 50/54，追加复测改写命中 54/54。七组固定问题均达到 92% 目标。

改写问题已用于分析失分。所有成绩按原始标签、每题固定 3 个位置计算，反映这些问题上的回归表现。详见 [v1.5 复测结果与复现命令](docs/retrieval-v1.5.md)。

## 快速运行

需要 Python 3.11 或更高版本。在仓库根目录运行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m netrag
```

macOS / Linux：

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m netrag
```

打开 [问答页面](http://127.0.0.1:8000/) 或 [API 调试页面](http://127.0.0.1:8000/docs)。可以试问：

- `TCP 三次握手为什么需要第三次确认？`
- `192.168.10.77/26 的网络地址、广播地址、可用主机数分别是多少？`
- `TCP 接收窗口 8 KB，拥塞窗口 6 KB，在途 2 KB，还能发送多少？`

## 导入真题

使用你本地的原始数据层 RAR，或者使用其解压目录、`data/structured/questions.jsonl`。RAR 读取需要 Windows 自带的 `tar` 或支持 RAR 的 `bsdtar`；如果本机工具不支持，使用已解压的目录即可。

```powershell
.\.venv\Scripts\python.exe -m netrag.import_data "C:\path\to\data-layer.rar" --output local_data
.\.venv\Scripts\python.exe -m netrag --data-dir local_data
```

追加交付包时，在同一条导入命令中依次指定原包和补充包。导入器校验所有文件后整体替换索引输入，遇到重复题号会停止并保留旧库。

```powershell
.\.venv\Scripts\python.exe -m netrag.import_data "original.rar" "extra/questions.jsonl" --output local_data
```

输入 `2026_37` 或 `2024 年第 38 题` 可直接查看单题。也可在网页选择真题年份后按考点检索。导入器只取网络科目结构化记录，重新构建索引和频次，不执行压缩包中的代码，也不读取其中的 pickle。原始资料、私有题库、数据报告、密钥和本地评测输出由 `.gitignore` 排除。公开演示仅使用原创考点，未从第三方来源转发真题全文。

交付包的 656 条记录包含其他科目；其中 162 条是计算机网络真题，跨 18 年。组合语料超过 200 条，但真题数量仍是 162 道。源数据缺少的解析、题图信息或勘误将在对应记录中保留或提示。

## 启用模型和双索引

默认使用 CJK BM25F、TF-IDF 与考点特征余弦检索，再按章节和考点覆盖加权融合。BM25F 分别对题干与考点、正确答案与解析、干扰选项三组字段计分。安装可选依赖可启用语义向量和交叉编码器。[BGE 中文向量模型](https://huggingface.co/BAAI/bge-small-zh-v1.5) · [BGE 重排模型](https://huggingface.co/BAAI/bge-reranker-base)

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-models.txt
$env:NETRAG_EMBEDDING_MODEL = "BAAI/bge-small-zh-v1.5"
$env:NETRAG_RERANKER_MODEL = "BAAI/bge-reranker-base"
$env:NETRAG_USE_JIEBA = "1"
$env:NETRAG_USE_FAISS = "1"
.\.venv\Scripts\python.exe -m netrag --data-dir local_data
```

首次启动会下载模型并构建归一化 FAISS 内积索引；环境变量也接受本地模型目录。`NETRAG_CANDIDATE_K` 可调整候选数，默认 20；`NETRAG_BM25_WEIGHT` 和 `NETRAG_DENSE_WEIGHT` 可调整 RRF 权重，默认均为 1。启用模型时可在 `/api/health` 核实当前索引、分词和重排后端。

也可使用 [Qwen3 重排模型](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B)。通过 llama.cpp 运行时，用 `NETRAG_RERANKER_URL` 代替 `NETRAG_RERANKER_MODEL`。该服务会接收查询及候选文本，须选择有权处理题库内容的地址。默认重排 8 条候选，可用 `NETRAG_RERANK_K` 调整。

若需生成式回答，设置 `NETRAG_LLM_BASE_URL`（例如 `http://127.0.0.1:11434/v1`）、`NETRAG_LLM_MODEL` 和服务要求的 `NETRAG_LLM_API_KEY`。支持 JSON 输出模式的服务可启用 `NETRAG_LLM_JSON_MODE=1`。系统向该地址的 `/chat/completions` 发送问题及检索证据。使用本地真题库时，应选择有权接收这些内容的服务。模型明确判断资料不足时，界面提示补充条件。模型未配置、响应失败或引用校验失败时，应用使用本地证据回答。数值题可由确定性计算器直接求解。

## Windows 本地模型启动

已备好模型和 `requirements-models.txt` 依赖的 Windows / Vulkan 机器可以直接运行

```powershell
.\.venv\Scripts\python.exe -X utf8 -m netrag.local
```

启动器使用本机的 8090 端口生成答案、8092 端口重排候选，预热后在 8000 端口启动工作台。它会复用同名模型服务。关闭时仅停止本次启动的子进程。检测到 `local_data/documents.jsonl` 时加载真题，否则使用演示库。所需文件相对仓库根目录放置，模型及二进制程序需在本地另备。

```text
.models/llama-b8469/llama-server.exe    （含配套 Vulkan 运行库）
.models/bge-small-zh-v1.5/             （完整模型目录）
.models/qwen3-reranker-0.6b/qwen3-reranker-0.6b-q8_0.gguf
.models/qwen3-4b-instruct-2507/Qwen3-4B-Instruct-2507-Q4_K_M.gguf
```

## 验证与部署

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m netrag.evaluate eval/demo.jsonl --output eval_local/demo-result.json
```

前端回归测试使用 Node.js 和 Playwright。在已安装 Playwright 与 Chromium 的环境中启动工作台后，执行 `node tests/ui-smoke.cjs`。可设置 `BROWSER_CHANNEL=chrome` 或用 `NETRAG_TEST_URL` 指定其他本机地址。该测试会发送问答请求，请使用本地模型或无模型模式。

[设计与验收说明](docs/design.md) · [v1.5 检索实测](docs/retrieval-v1.5.md) · [v1.4 检索实测](docs/retrieval-v1.4.md) · [v1.3 检索实测](docs/retrieval-v1.3.md) · [v1.2 检索实测](docs/retrieval-v1.2.md) · [v1.1 系统验收记录](docs/acceptance-v1.1.md) · [历史检索评测](docs/evaluation.md) · [历史生成评测](docs/generation-evaluation.md)

也可运行 `docker build -t netrag-408 .` 后用 `docker run --rm -p 127.0.0.1:8000:8000 netrag-408` 启动公开演示。容器的真题模式需要另行以只读卷挂载本地数据，并设置 `NETRAG_DATA_DIR`。
