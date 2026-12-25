<p align="center">
  <img src="./assets/readme/hero.webp" width="100%" alt="NetRAG 408 · 计算机网络复习工作台。TCP 三次握手依次发送 SYN、SYN + ACK、ACK。">
</p>

<p align="center">
  <strong>查网络考点，分步解题，点开引用核对出处。</strong>
</p>

<p align="center">
  <a href="#快速开始">快速开始</a> · <a href="eval/samples/">测试样例</a> · <a href="#检索过程">检索过程</a> · <a href="#实测结果">实测结果</a> · <a href="#本地配置">本地配置</a>
</p>

<p align="center">
  <a href="./assets/readme/answer.webp"><img src="./assets/readme/answer.webp" width="100%" alt="公开演示库回答 TCP 三次握手问题。第三次确认让服务端知道自己的 SYN 已到达客户端，答案中的编号指向原始考点卡。"></a>
</p>

## 快速开始

克隆仓库即可使用 [**2009–2026 年的 162 道计网真题和 60 张原创考点卡**](netrag/data/)。题库、考点频次和基础问答可离线使用。使用 Python 3.11 及以上版本，在仓库根目录启动。

如需云端重排和生成，将 [`.env.example`](.env.example) 复制为 `.env`，填写 `SILICONFLOW_API_KEY` 或 `DASHSCOPE_API_KEY`，再启动服务。[查看模型与密钥配置](docs/setup.md#云端重排与生成)

**Windows · PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m netrag
```

<details>
<summary><strong>macOS 与 Linux</strong></summary>

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m netrag
```

</details>

<details>
<summary><strong>Docker</strong></summary>

```sh
docker build -t netrag-408 .
docker run --rm -p 127.0.0.1:8000:8000 netrag-408
```

镜像内置完整文字题库。启用云端接口时，在 `docker run` 的镜像名前加 `--env-file .env`。密钥文件不打包进镜像。

</details>

打开 [本地工作台](http://127.0.0.1:8000/)，输入 **「2024 年第 38 题」** 核对题干和 60.04 秒的计算过程。再问 **「TCP 三次握手为什么需要第三次确认？」**，点击回答中的引用查看依据。

想练计算题，可以从[演示首页](docs/demo.webp)选题，或在[测试样例](eval/samples/)中复制问题、核对结果。

## 检索过程

BM25 找关键词，向量检索找相近的表述。系统用倒数排名融合（RRF）合并两路结果，结合章节、考点与可选的 API 重排选出最多三条资料。上方截图和下方动画使用 `--demo` 仅考点模式，全库检索还会匹配历年真题。

<p align="center">
  <img src="./assets/readme/workflow.gif" width="100%" alt="TCP 提问经过 BM25 和向量两路检索，融合后依次得到 TCP 三次握手、UDP、HTTP 持久连接。答案引用第一张卡。">
</p>

打开「仅检索」，展开「查看检索过程」，即可对比两路排名、考点覆盖和排序分。 [查看静态图](assets/readme/workflow.svg)

- **题库浏览**支持按章节、年份和考点筛选。可直接输入 `2024_38`，选择题支持先作答再查看解析。
- **考点分析**展示历年分布。近五年频次从导入库最新年份往前数，只统计真题。点击考点可回到对应题目。
- **我的收藏**保存题号和考点卡编号。收藏、最近 20 次提问和筛选条件保存在当前浏览器中，完整回答只留在页面内存中。

## 实测结果

v1.6 内置题库通过 486 次题号定位检查。一次百炼联调中，`qwen3-rerank` 重排了 8 条候选，`qwen-plus` 生成了带引用的回答，服务端总耗时约 2.95 秒。[查看联调过程与限制](docs/setup.md#百炼联调记录)

v1.5 在本地题库上复测，七组固定问题的 **Precision@3 为 94.44% 至 100%**。下表对比两版的相关命中数，最后一列是新版的精度。每道题都计 3 个位置，少返回的部分按未命中计算。

| 问题集 | v1.4 | v1.5 | P@3 |
| --- | ---: | ---: | ---: |
| 问法改写 | 92/108 | **104/108** | **96.30%** |
| 真题回归 | 50/54 | 51/54 | 94.44% |
| 追加复测 | 51/54 | 53/54 | 98.15% |

以上是 v1.5 使用原始导入库、BGE、FAISS 与本机 Qwen3 重排的历史结果。问题已用于错例分析。当前内置库补充了解析，离线模式和云 API 的表现需按配置分别复测。[生成评测](docs/generation-evaluation.md)单独统计回答质量。

[七组实测与复现命令](docs/retrieval-v1.5.md) · [逐题候选和来源](eval/results/v1.5/) · [系统设计](docs/design.md)

## 本地配置

默认模式使用 BM25F 和基于 TF-IDF、考点特征的向量检索。可按需启用以下功能。

- [云端重排与生成](docs/setup.md#云端重排与生成)　硅基流动或阿里云百炼通用 API 共用一个服务商密钥。
- [替换真题库](docs/setup.md#导入真题)　从 RAR、解压目录或 `questions.jsonl` 建立自定义题库。
- [向量检索与重排](docs/setup.md#向量检索与重排)　启用 BGE、FAISS 和 jieba，选择本地交叉编码器或 Qwen3 重排服务。
- [自定义生成接口](docs/setup.md#生成式回答)　接入兼容 OpenAI 接口的服务。
- [Windows 本地模型](docs/setup.md#windows-本地模型)　准备好模型和 Vulkan 环境后，一条命令启动生成、重排与问答服务。

## 测试与文档

[测试样例](eval/samples/)包含检索、计算、拒答和生成评测用例。激活项目虚拟环境后，运行基础测试、内置题库评测和仅考点评测。

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m netrag.evaluate eval/samples/exam.jsonl --output eval_local/exam.json
python -m netrag.evaluate eval/samples/demo.jsonl --demo --output eval_local/demo-result.json
```

<details>
<summary><strong>前端回归测试与历史记录</strong></summary>

安装 Node.js、Playwright 和 Chromium，在本地启动无模型或本地模型工作台后，执行 `node tests/ui-smoke.cjs`。可设置 `BROWSER_CHANNEL=chrome` 或用 `NETRAG_TEST_URL` 指定测试地址。测试会发送问答请求。

[初始检索评测](docs/evaluation.md) · [v1.1 系统验收](docs/acceptance-v1.1.md) · [v1.2](docs/retrieval-v1.2.md) · [v1.3](docs/retrieval-v1.3.md) · [v1.4](docs/retrieval-v1.4.md)

</details>

[打开本地工作台](http://127.0.0.1:8000/) · [调试 API](http://127.0.0.1:8000/docs) · [查看当前服务状态](http://127.0.0.1:8000/api/health)
