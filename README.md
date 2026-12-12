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

NetRAG 408 内置 **60 张原创考点卡**，覆盖考研计算机网络六章。公开演示无需模型或密钥。使用 Python 3.11 及以上版本，在仓库根目录启动。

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

容器默认使用演示库。使用本地真题时，将导入后的数据目录以只读卷挂载到容器，并把 `NETRAG_DATA_DIR` 设为容器内的挂载路径。

</details>

打开 [本地工作台](http://127.0.0.1:8000/)，试问 **「TCP 三次握手为什么需要第三次确认？」**。点击回答里的 **「[1] 原创考点」**，就能对照三个报文的序号和确认号。

想练计算题，可以从[演示首页](docs/demo.webp)选题，或在[测试样例](eval/samples/)中复制问题、核对结果。

## 检索过程

BM25 找关键词，向量检索找相近的表述。系统用倒数排名融合（RRF）合并两路结果，再结合章节和考点匹配程度选出最多三条资料。这次演示中，两路都把「TCP 三次握手」排在第一，回答引用了这张卡。

<p align="center">
  <img src="./assets/readme/workflow.gif" width="100%" alt="TCP 提问经过 BM25 和向量两路检索，融合后依次得到 TCP 三次握手、UDP、HTTP 持久连接。答案引用第一张卡。">
</p>

打开「仅检索」，展开「查看检索过程」，即可对比两路排名、考点覆盖和排序分。 [查看静态图](assets/readme/workflow.svg)

- **题库浏览**支持按章节、年份和考点筛选。导入真题后，可直接输入 `2024 年第 38 题`，选择题支持先作答再查看解析。
- **考点分析**展示历年分布。近五年频次从导入库最新年份往前数，只统计真题。点击考点可回到对应题目。
- **我的收藏**保存题号和考点卡编号。收藏、最近 20 次提问和筛选条件保存在当前浏览器中，完整回答只留在页面内存中。

## 实测结果

v1.5 在本地题库上复测，七组固定问题的 **Precision@3 为 94.44% 至 100%**。下表对比两版的相关命中数，最后一列是新版的精度。每道题都计 3 个位置，少返回的部分按未命中计算。

| 问题集 | v1.4 | v1.5 | P@3 |
| --- | ---: | ---: | ---: |
| 问法改写 | 92/108 | **104/108** | **96.30%** |
| 真题回归 | 50/54 | 51/54 | 94.44% |
| 追加复测 | 51/54 | 53/54 | 98.15% |

36 条改写问题沿用原相关性标注。复测使用 2009–2026 年的 162 道计网真题和 60 张原创卡，启用 BGE、FAISS 与 Qwen3 重排。问题已用于错例分析，结果反映固定集合上的检索表现。公开仓库仅内置原创卡，大模型回答质量另见[生成评测](docs/generation-evaluation.md)。

[七组实测与复现命令](docs/retrieval-v1.5.md) · [逐题候选和来源](eval/results/v1.5/) · [系统设计](docs/design.md)

## 本地配置

默认模式使用 BM25F 和基于 TF-IDF、考点特征的向量检索。可按需启用以下功能。

- [导入真题](docs/setup.md#导入真题)　从 RAR、解压目录或 `questions.jsonl` 建立本地题库。
- [向量检索与重排](docs/setup.md#向量检索与重排)　启用 BGE、FAISS 和 jieba，选择本地交叉编码器或 Qwen3 重排服务。
- [生成式回答](docs/setup.md#生成式回答)　接入兼容 OpenAI 接口的服务。发送问题与证据前，请确认服务有权处理这些资料。
- [Windows 本地模型](docs/setup.md#windows-本地模型)　准备好模型和 Vulkan 环境后，一条命令启动生成、重排与问答服务。

## 测试与文档

[测试样例](eval/samples/)包含检索、计算、拒答和生成评测用例。激活项目虚拟环境后，运行基础测试和演示库评测。

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m netrag.evaluate eval/samples/demo.jsonl --output eval_local/demo-result.json
```

<details>
<summary><strong>前端回归测试与历史记录</strong></summary>

安装 Node.js、Playwright 和 Chromium，在本地启动无模型或本地模型工作台后，执行 `node tests/ui-smoke.cjs`。可设置 `BROWSER_CHANNEL=chrome` 或用 `NETRAG_TEST_URL` 指定测试地址。测试会发送问答请求。

[初始检索评测](docs/evaluation.md) · [v1.1 系统验收](docs/acceptance-v1.1.md) · [v1.2](docs/retrieval-v1.2.md) · [v1.3](docs/retrieval-v1.3.md) · [v1.4](docs/retrieval-v1.4.md)

</details>

[打开本地工作台](http://127.0.0.1:8000/) · [调试 API](http://127.0.0.1:8000/docs) · [查看当前服务状态](http://127.0.0.1:8000/api/health)
