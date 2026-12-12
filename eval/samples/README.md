# NetRAG 408 测试样例

按[快速开始](../../README.md#快速开始)启动工作台。下面三个问题只用内置演示库就能验证。

## 手动试用

| 复制到工作台的问题 | 预期结果 |
| --- | --- |
| TCP 三次握手为什么需要第三次确认？ | 服务端确认自己的 SYN 已到达客户端。点击引用可查看「TCP 三次握手」考点卡。 |
| 192.168.10.77/26 的网络地址和广播地址是多少？ | 网络地址为 `192.168.10.64`，广播地址为 `192.168.10.127`。 |
| TCP 接收窗口 8 KB，拥塞窗口 6 KB，在途 2 KB，还能发送多少？ | 还能发送 `min(8, 6) − 2 = 4 KB`。 |

## 批量评测

在仓库根目录激活虚拟环境后运行下列命令。默认依次测试 BM25、向量检索和混合检索，无需下载模型。

```sh
python -m netrag.evaluate eval/samples/demo.jsonl --output eval_local/demo-result.json
```

下表列出全部 11 份 JSONL 文件，共 234 条记录。每行一个用例，`query` 是提问内容。标为「真题」的组需要先[导入本地真题](../../docs/setup.md#导入真题)，检索评测时加上 `--data-dir local_data`。

| 文件 | 条数 | 题库 | 测试内容 |
| --- | ---: | --- | --- |
| [demo.jsonl](demo.jsonl) | 29 | 演示 | 检索排序、计算与拒答 |
| [exam.jsonl](exam.jsonl) | 24 | 真题 | 检索排序、题号定位与拒答 |
| [retrieval-holdout.jsonl](retrieval-holdout.jsonl) | 33 | 真题 | 开发集回归 |
| [retrieval-confirmation.jsonl](retrieval-confirmation.jsonl) | 18 | 真题 | 原确认集复测 |
| [retrieval-fresh.jsonl](retrieval-fresh.jsonl) | 18 | 真题 | 追加问题复测 |
| [retrieval-blind.jsonl](retrieval-blind.jsonl) | 18 | 真题 | 原盲测集回归 |
| [retrieval-paraphrase.jsonl](retrieval-paraphrase.jsonl) | 18 | 真题 | 原盲测问题的同义改写 |
| [retrieval-robustness.jsonl](retrieval-robustness.jsonl) | 36 | 真题 | 真题回归与追加问题的改写 |
| [retrieval-probes.jsonl](retrieval-probes.jsonl) | 6 | 真题 | 易混考点的区分 |
| [generation.jsonl](generation.jsonl) | 28 | 演示 | 回答要点、证据引用与拒答 |
| [generation-exam.jsonl](generation-exam.jsonl) | 6 | 真题 | 按题号核对回答与证据 |

两份 `generation` 文件使用[生成评测流程](../../docs/generation-evaluation.md)，需要单独配置模型并逐题评审。七组固定检索集的复现步骤见 [v1.5 检索报告](../../docs/retrieval-v1.5.md)。[历史评测结果](../results/)单独存放。
