# NetRAG 408 v1.3 检索复测

2026 年 12 月 12 日。上版盲测的 18 条问题沿用原标签复测，Precision@3 从 **47/54（87.04%）提升到 54/54（100%）**。同一批问题换一种说法后，从 **49/54（90.74%）提升到 51/54（94.44%）**。两项都达到 92% 目标，18 条查询需至少命中 50 个位置。

本轮查看了上版盲测的错例，原盲测集现在属于回归集。改写组只检验相同意图下更换措辞的影响。两组的成绩都不能推断全新主题的检索精度。另有两组回归低于目标。

## 同配置对比

| 数据集 | v1.2 Precision@3 | v1.3 Precision@3 | v1.3 上下文精确率 | v1.3 P95 |
| --- | ---: | ---: | ---: | ---: |
| [上版盲测复测](../eval/results/v1.3/blind.json) | 47/54（87.04%） | 54/54（100%） | 100% | 1.79 s |
| [同义改写](../eval/results/v1.3/paraphrase.json) | 49/54（90.74%） | 51/54（94.44%） | 100% | 1.61 s |
| [原确认集](../eval/results/v1.3/confirmation.json) | 51/54（94.44%） | 51/54（94.44%） | 98.15% | 2.25 s |
| [原开发集](../eval/results/v1.3/holdout.json) | 96/99（96.97%） | 97/99（97.98%） | 99.49% | 1.94 s |
| [追加复测](../eval/results/v1.3/fresh.json) | 46/54（85.19%） | 46/54（85.19%） | 92.59% | 1.45 s |
| [真题回归](../eval/results/v1.3/exam.json) | 46/54（85.19%） | 47/54（87.04%） | 100% | 1.42 s |

对照版本为 `fe574ef`。五组原有数据沿用 [v1.2 逐题结果](../eval/results/v1.2/)。其中原盲测的 18 条查询又在本机复跑一次，前三条来源和顺序全部一致。运行中的 v1.3 工作台也通过 `POST /api/search` 重放了 18 个原问题，与新版评测脚本返回的来源及顺序全部一致，最慢 1.80 秒。改写组对两个版本都专门跑了一轮。六组逐题比较，未发现任何一题的相关命中数下降。

## 哪些查询得到改善

| 原盲测题目 | v1.2 → v1.3 | 改动 |
| --- | ---: | --- |
| 七层模型中的会话层与表示层 | 1 → 3 | 在 OSI 语境下识别省略“层”字的简称，并检索对应的功能。 |
| 无线终端互相听不到与信道预约 | 1 → 3 | 将隐藏站、RTS/CTS、网络分配向量与预约信道关联，区分普通帧间等待。 |
| RIP 的不可达通告 | 2 → 3 | 分开识别具体协议、距离向量算法和路由失效。一般带权网络题不会仅因标签含 RIP 就获得正文匹配分。 |
| 相邻网段合并 | 2 → 3 | 将转发表、子网、前缀搭配合并或汇总动作时的说法扩展为路由聚合。 |
| TCP 可用发送量 | 2 → 3 | 在 TCP 上下文中识别接收缓存压力和在途未确认数据，同时召回流量控制与拥塞控制。 |

系统继续使用 [v1.2 的重排与考点覆盖公式](retrieval-v1.2.md)。本轮修改的是查询与资料共用的术语识别规则，未按题号、评测 ID 或完整提问设置特例。改写后仍未全部命中的三个主题分别是分层设计、IPv4 分片和 TCP 握手确认号。

## 数据与复测方式

[原盲测集](../eval/samples/retrieval-blind.jsonl)的 SHA-256 为 `e8f24702363bb02299083198cdf8ecee48ad28e93747f1e55ca3016c9619a0f3`，与上版一致。另一代理只依据原问题编写 18 条[同义改写](../eval/samples/retrieval-paraphrase.jsonl)，未查看题库、排序实现、相关性标签或运行结果。改写问题在评分前冻结，随后程序按 ID 复制原标注。测试逐条核对除提问文本外的所有字段。

每题固定分母为 3，缺位计未命中。上下文精确率按相关来源所在位置的前缀精确率取平均。实验使用 162 道计网真题与 60 张原创考点卡、jieba、BM25F、BGE-small-zh-v1.5、FAISS 和 Qwen3-Reranker-0.6B Q8_0。每路召回 20 条，重排 8 条。六组 v1.3 运行均未发生重排回退。P95 统计服务端串行检索和本地答案组装，未启用生成模型。本次不评估大模型回答质量。

公开仓库中可直接复算来源编号对应的指标。安装开发依赖后运行

```sh
python -m pytest tests/test_retrieval_reports.py tests/test_contextual_retrieval.py -q
```

若要重新生成排序结果，按 [README](../README.md) 导入真题并启动本机模型，在仓库根目录另开 PowerShell 运行

```powershell
$env:OMP_NUM_THREADS = '4'
$env:MKL_NUM_THREADS = '4'
$env:HF_HUB_OFFLINE = '1'
$env:NETRAG_EMBEDDING_MODEL = '.models/bge-small-zh-v1.5'
$env:NETRAG_USE_FAISS = '1'
$env:NETRAG_USE_JIEBA = '1'
$env:NETRAG_RERANKER_URL = 'http://127.0.0.1:8092'
$env:NETRAG_RERANK_K = '8'
foreach ($name in 'retrieval-blind','retrieval-paraphrase','retrieval-confirmation','retrieval-holdout','retrieval-fresh','exam') {
    .\.venv\Scripts\python.exe -X utf8 -m netrag.evaluate "eval/samples/$name.jsonl" --data-dir local_data --strategy hybrid --output "eval_local/$name-v13.json"
}
```

真题回归组有 18 条排序题，另 4 条答案断言和 2 条拒答检查均通过，不计入 Precision@3。公开结果只保留题目 ID、检索来源 ID、得分与计时，含真题正文的运行文件留在本机。
