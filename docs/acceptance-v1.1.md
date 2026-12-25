# NetRAG 408 v1.1 验收记录

2026 年 12 月 12 日，在同一台 Windows 电脑上使用本地模型顺序测试。公开仓库提供[逐项结果](../eval/results/v1.1/)，保留全部测试用例和原有相关性标签。当次测试使用原始导入库。新版[内置真题库](../netrag/data/)已补充解析。

## 验收结论

| 项目 | 目标 | 实测 | 判断 |
| --- | --- | --- | --- |
| 计算机网络真题 | 至少 5 年、200 道 | 2009–2026 年共 162 道，另有 60 张原创考点卡 | 年份达标，真题还差 38 道 |
| 混合检索 Precision@3 | ≥ 92% | 开发集 96.97%，确认集 85.19% | 确认集未达标 |
| 上下文精确率 | ≥ 90% | 开发集 99.49%，确认集 98.15% | 两组达标 |
| 系统答案准确率 | ≥ 88% | 常规负载 89.29%，高负载 85.71% | 高负载未达标 |
| 系统幻觉率 | ≤ 5% | 两轮均为 3.57% | 本次样本达标 |
| 仅模型生成的答案 | 正确率 ≥ 88%，幻觉率 ≤ 5% | 常规负载 78.57% 和 7.14% | 未达标，只有 14 条模型正文 |
| 单条解析耗时 | ≤ 5 秒 | 公开组常规最慢 1.603 秒，高负载最慢 4.632 秒 | 本次串行测试达标，存在模型超时回退 |

## 从界面复查

1. 在「智能问答」中提交 `2024 年第 38 题怎么解？`，可以点击引用核对原题。将年份改为 2025 年再提交，系统提示年份冲突。
2. 输入 `192.168.10.77/26 的网络地址和广播地址是多少？`，页面给出掩码、按位与、广播地址和可用地址范围。展开「查看检索过程」可对照召回排名、重排分和耗时。
3. 打开「考点分析」，选择对应考点进入题库。首页按 2022–2026 年统计，同一道题的同一考点只算一次。原创卡不计入真题频次。
4. 在「题库浏览」按年份和章节找题。选择答案后核对解析，收藏后刷新浏览器，再到「我的收藏」查看。

[本地库检查](../eval/results/v1.1/catalog-check.json)覆盖 162 个题号。每题分别输入原始 ID、中文年份题号、指定年份后单独输入题号，共 486 次均定位到目标来源。161 道有可显示的答案或解析，`2011_47` 的解析与题干不符，系统排除该解析并提示资料不足。162 道题均有章节、考点和 OSI、TCP/IP 层次字段。只有 65 道包含独立解析字段，另有 16 道带题图标记，需要对照原图。定位成功不能证明内容全部正确。

## 检索

使用 jieba 与字符切分、BM25F、BGE-small-zh-v1.5、FAISS 和 Qwen3-Reranker-0.6B Q8_0。每路最多召回 20 条，混合模式对融合后前 8 条重排。按每条查询固定三个位置计算 Precision@3，空缺计未命中。上下文精确率按每个命中位置的前缀精确率取平均，无命中记零。Hit@3 只要求前三条至少一条命中。

| 数据集与策略 | Precision@3 | 上下文精确率 | Hit@3 | P95 |
| --- | ---: | ---: | ---: | ---: |
| 开发集 · BM25 | 84/99（84.85%） | 94.70% | 96.97% | 0.95 ms |
| 开发集 · 向量 | 84/99（84.85%） | 96.46% | 100% | 15.64 ms |
| 开发集 · 混合 | 96/99（96.97%） | 99.49% | 100% | 808.02 ms |
| 确认集 · BM25 | 37/54（68.52%） | 87.04% | 88.89% | 1.31 ms |
| 确认集 · 向量 | 39/54（72.22%） | 87.96% | 94.44% | 24.32 ms |
| 确认集 · 混合 | 46/54（85.19%） | 98.15% | 100% | 818.56 ms |

[开发集](../eval/results/v1.1/normal-retrieval-holdout.json)的 33 个请求参与过方案选择。[确认集](../eval/results/v1.1/normal-retrieval-confirmation.json)是此前保留的 18 个请求，沿用原标签复测。每个请求都找到了相关资料，但仍有 8 个位置未命中。达到目标需要命中至少 50 个位置。与[上版](retrieval-holdout.md)相比，开发集较 93/99 增加 3 个命中，确认集仍为 46/54。该组已经重复测量，正式验收还需新增独立样本。

高负载时两组共发生 4 次重排回退。[开发集](../eval/results/v1.1/busy-retrieval-holdout.json)仍为 96/99，[确认集](../eval/results/v1.1/busy-retrieval-confirmation.json)为 45/54。检索表中的耗时由 `netrag.evaluate` 记录，含本地答案组装，无生成模型调用。

## 回答质量与耗时

[公开问题集](../eval/samples/generation.jsonl)含 24 条可回答问题、4 条应拒答问题。Codex 的另一代理按参考要点与证据逐题审查，遗漏必要结论判错，编造或错误因果另计幻觉。使用 SHA-256 将每条判定绑定到实际输出。该审查未经教师人工复核。样本有限，模型正文中一条错误即可使幻觉率超过 5%。

| 样本 | 正确 | 幻觉 | P95 |
| --- | ---: | ---: | ---: |
| [常规负载全系统](../eval/results/v1.1/normal-demo-summary.json) | 25/28（89.29%） | 1/28（3.57%） | 1.579 s |
| 常规负载可回答问题 | 21/24（87.50%） | 1/24（4.17%） | — |
| 常规负载模型正文 | 11/14（78.57%） | 1/14（7.14%） | — |
| [高负载全系统](../eval/results/v1.1/busy-demo-summary.json) | 24/28（85.71%） | 1/28（3.57%） | 4.621 s |
| 高负载模型正文 | 4/6（66.67%） | 1/6（16.67%） | — |
| [本地真题按题号直答](../eval/results/v1.1/normal-exam-summary.json) | 6/6 | 0/6 | < 1 ms |

常规负载下，系统给出 14 条模型正文、9 条公式推导、1 条资料直答和 4 条拒答，其中 1 次拒答来自模型。模型未完整回答固定时隙分配和递归 DNS 两问，对 TCP TIME_WAIT 的解释混淆了两个机制。详见[答复原文](../eval/results/v1.1/normal-demo-run.json)和[逐条判据](../eval/results/v1.1/normal-demo-judgments.jsonl)。真题组未调用生成模型，单独计分。

[高负载答复](../eval/results/v1.1/busy-demo-run.json)中 15 次模型调用有 8 次没有收到完整输出，系统退回资料摘录。摘录可能没有代入问题中的具体数字，详见[高负载判据](../eval/results/v1.1/busy-demo-judgments.jsonl)。两轮使用同一台机器，负载随其他程序运行而变化，未控制显卡占用率。生成使用 Qwen3-4B-Instruct-2507 Q4_K_M、温度 0、输出上限 320 tokens。模型请求最长等待 4 秒，与检索共用约 4.6 秒预算。耗时从检索开始计至服务端完成回答，不含模型启动、浏览器渲染和网络传输。单轮实测不能保证任意并发量下都在 5 秒内完成。

## 复测

按照 [README](../README.md) 导入本地数据并启动本机模型后，在仓库根目录另开 PowerShell。仅复核公开回答评分时，直接执行最后一条命令即可，无需本地模型。已有云端配置时，先将 `$env:NETRAG_PROVIDER` 设为 `'custom'`，避免调用云服务。

```powershell
$env:OMP_NUM_THREADS = '4'
$env:MKL_NUM_THREADS = '4'
$env:HF_HUB_OFFLINE = '1'
$env:NETRAG_EMBEDDING_MODEL = '.models/bge-small-zh-v1.5'
$env:NETRAG_USE_FAISS = '1'
$env:NETRAG_USE_JIEBA = '1'
$env:NETRAG_RERANKER_URL = 'http://127.0.0.1:8092'
$env:NETRAG_RERANK_K = '8'
$env:NETRAG_LLM_BASE_URL = 'http://127.0.0.1:8090/v1'
$env:NETRAG_LLM_MODEL = 'qwen3-4b-instruct-2507-q4km'
$env:NETRAG_LLM_JSON_MODE = '1'
$env:NETRAG_LLM_TIMEOUT = '4'
.\.venv\Scripts\python.exe -X utf8 -m netrag.evaluate eval/samples/retrieval-confirmation.jsonl --data-dir local_data --output eval_local/confirmation.json
.\.venv\Scripts\python.exe -X utf8 -m netrag.evaluate eval/samples/retrieval-holdout.jsonl --data-dir local_data --output eval_local/holdout.json
.\.venv\Scripts\python.exe -X utf8 -m netrag.generation_benchmark run eval/samples/generation.jsonl --demo --output eval_local/demo-run.json
.\.venv\Scripts\python.exe -X utf8 -m netrag.generation_benchmark run eval/samples/generation-exam.jsonl --data-dir local_data --output eval_local/exam-run.json
.\.venv\Scripts\python.exe -X utf8 -m netrag.generation_benchmark score eval/results/v1.1/normal-demo-run.json eval/results/v1.1/normal-demo-judgments.jsonl
```

新的回答如有变动，需要逐条复核并重新绑定摘要。浏览器回归步骤见 [前端测试](../tests/ui-smoke.cjs)，涵盖演示与真题两种模式，检查 320、375、768、844、1024、1440 像素六种宽度。
