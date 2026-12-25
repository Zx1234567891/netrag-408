"""Query rewriting, BM25 and cosine retrieval, RRF, and optional neural reranking."""

from __future__ import annotations

import logging
import math
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Mapping, Set
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import httpx


BGE_EMBEDDING = "BAAI/bge-small-zh-v1.5"
BGE_RERANKER = "BAAI/bge-reranker-base"
_BGE_QUERY_PROMPT = "为这个句子生成表示以用于检索相关文章："
_RERANK_SHORTLIST = 8
_RERANK_QUERY_BYTES = 256
_RERANK_PAIR_BYTES = 900
_LOG = logging.getLogger(__name__)

# The first phrase is the preferred name. Chapter numbers follow the course taxonomy.
_TERMS = (
    (1, "OSI七层模型", "七层模型", "7层模型", "七层体系", "OSI参考模型", "开放系统互连", "osi", "表示层", "会话层"),
    (1, "会话层", "会话管理", "对话管理", "session layer"),
    (1, "表示层", "数据格式转换", "数据表示转换", "表示语法", "presentation layer"),
    (1, "TCP/IP体系结构", "四层模型", "五层模型", "TCP/IP模型", "协议栈", "tcp/ip"),
    (1, "协议与服务", "协议与接口", "服务访问点", "网络协议"),
    (1, "吞吐量与链路瓶颈", "吞吐量", "链路瓶颈", "瓶颈带宽", "路径带宽", "最慢链路", "最低链路速率"),
    (1, "时延带宽积", "时延和带宽的乘积", "带宽时延积", "带宽延迟积", "bdp"),
    (1, "封装与解封装", "数据封装", "协议封装", "逐层封装", "解封装", "协议数据单元", "pdu"),
    (1, "端到端时延", "发送时延", "传播时延", "传输时延", "排队时延", "处理时延", "端到端延迟", "传播延时", "发送延迟"),
    (1, "往返时间", "往返时延", "往返延迟", "往返传播时间", "rtt"),
    (2, "物理层接口特性", "物理接口", "物理层接口", "接口规程", "机械特性", "电气特性", "功能特性", "规程特性", "过程特性"),
    (2, "传输介质", "传输媒体", "导向介质", "双绞线", "光纤", "光缆", "同轴电缆"),
    (2, "奈奎斯特定理", "奈氏准则", "奈氏定理", "奈奎斯特", "nyquist", "无噪声", "没有噪声", "无码间串扰"),
    (2, "香农定理", "香农公式", "香农极限", "香农容量", "香农信道容量", "shannon", "信噪比", "信号与噪声功率", "信号和噪声功率", "噪声功率比", "s/n", "snr"),
    (2, "码元与比特速率", "码元", "符号速率", "比特率", "波特", "多电平", "多相位", "调制",
     "幅移键控", "频移键控", "相移键控", "正交振幅调制", "qam", "ask", "fsk", "psk"),
    (2, "曼彻斯特编码", "曼彻斯特", "manchester"),
    (2, "信道复用", "频分复用", "时分复用", "波分复用", "码分复用", "多路复用", "频分多址", "时分多址", "码分多址",
     "码片", "正交码", "fdm", "tdm", "wdm", "cdm", "cdma", "tdma", "fdma"),
    (2, "交换方式", "电路交换", "分组交换", "报文交换"),
    (2, "存储转发", "存储-转发", "收齐整个分组", "完整接收后转发", "接收完整分组"),
    (3, "介质访问控制", "媒体访问控制", "介质访问", "竞争接入", "随机接入", "随机访问", "随机争用", "多路访问协议"),
    (3, "以太网帧", "以太帧", "mac帧", "ethernet ii", "ethernet 2", "ethernet帧", "ethertype", "帧类型字段"),
    (3, "MAC地址", "mac地址表", "物理地址", "源mac", "目的mac", "目标mac", "网卡地址"),
    (3, "CSMA/CD", "csma-cd", "csma cd", "csmacd", "以太网碰撞", "冲突检测", "碰撞检测", "最短帧", "最小帧", "帧最短", "帧最小", "二进制指数退避"),
    (3, "CSMA/CA", "csma-ca", "csma ca", "csmaca", "碰撞避免", "冲突避免", "wifi退避", "隐藏站", "隐蔽站", "rts/cts", "rts", "cts", "802.11", "difs", "sifs"),
    (3, "信道预约", "预约信道", "信道预留", "预留信道", "隐藏站", "隐蔽站", "隐藏终端", "隐蔽终端",
     "虚拟载波侦听", "网络分配向量", "网络分配矢量", "nav", "rts", "cts"),
    (3, "CRC循环冗余校验", "循环冗余检验", "循环冗余校验", "生成多项式", "crc", "fcs", "帧校验序列", "帧检验序列"),
    (3, "海明距离", "海明码", "汉明码", "汉明距离", "最小码距", "hamming"),
    (3, "组帧与透明传输", "透明传输", "字节填充", "比特填充", "零比特填充"),
    (3, "停止等待协议", "停等", "停止等待", "停止-等待", "stop-and-wait", "stop and wait"),
    (3, "数据链路层滑动窗口", "后退n帧", "回退n帧", "回退n", "选择重传", "选择性重传", "gbn", "go-back-n", "go back n", "selective repeat", "sr"),
    (3, "以太网交换机", "交换机自学习", "mac地址表", "mac表", "交换机转发表", "二层交换机", "未知单播", "未知目的地址", "泛洪"),
    (3, "虚拟局域网", "vlan", "802.1q"),
    (4, "子网划分与CIDR", "子网掩码", "子网划分", "划分子网", "无类域间路由", "无分类域间路由", "地址块", "网络号", "网络地址", "网段起始地址", "主机位", "主机数", "点分十进制掩码", "cidr", "vlsm"),
    (4, "路由聚合", "路由汇总", "超网", "前缀聚合", "前缀汇总", "合并网段", "合并前缀", "合并路由", "地址聚合", "路由摘要"),
    (4, "最长前缀匹配", "最长匹配", "最长网络前缀", "最长匹配原则"),
    (4, "IP数据报与分片", "ip分片", "ipv4分片", "数据报分片", "数据包分片", "数据包太大", "最大传输单元", "片偏移", "mtu"),
    (4, "片偏移", "分片偏移", "fragment offset"),
    (4, "IPv4地址与分类", "ipv4地址", "地址分类", "a类地址", "b类地址", "c类地址", "ipv4"),
    (4, "IPv6协议", "ipv6"),
    (4, "生存时间", "ttl", "hop limit", "hop-limit", "hoplimit", "跳数限制", "跳限", "跳数上限字段"),
    (4, "ARP地址解析", "找mac地址", "知道ip找mac", "ip转mac", "ip查mac", "地址解析协议", "arp"),
    (4, "ICMP控制报文", "网际控制报文", "icmp", "traceroute", "ping"),
    (4, "NAT网络地址转换", "地址转换", "端口映射", "nat", "napt"),
    # The algorithm family also covers arbitrary weighted networks. Only
    # explicit protocol evidence should receive credit for RIP itself.
    (4, "RIP距离向量路由", "路由信息协议", "routing information protocol", "rip", "ripv1", "ripv2"),
    (4, "距离向量路由", "距离向量", "距离矢量", "distance vector", "distance-vector"),
    (4, "OSPF链路状态路由", "链路状态", "开放最短路径优先", "ospf"),
    (4, "BGP边界网关协议", "自治系统间路由", "路径向量", "bgp"),
    (5, "TCP流量控制", "接收窗口", "接收方窗口", "通告窗口", "接收方限速", "接收缓冲", "接收缓存", "接收方缓存", "零窗口", "rwnd", "rcwnd", "win"),
    (5, "TCP拥塞控制", "拥塞窗口", "慢开始", "慢启动", "拥塞避免", "网络太堵", "快恢复", "快速恢复", "cwnd", "ssthresh"),
    (5, "TCP可靠传输", "累计确认", "累积确认", "超时重传", "重传超时", "快重传", "快速重传", "重复确认", "确认号", "序号确认", "丢包重发", "未确认量", "未确认数据"),
    (5, "TCP连接建立", "tcp连接管理", "三次握手", "三次交互", "建立tcp连接", "建立连接", "tcp建连", "握手", "syn"),
    (5, "TCP连接释放", "四次挥手", "关闭tcp连接", "关闭tcp", "断开连接", "连接终止", "主动关闭", "释放连接", "关闭连接", "关连接", "连接关闭", "挥手", "time_wait", "time-wait", "time wait", "timewait", "fin", "msl"),
    (5, "UDP用户数据报协议", "用户数据报协议", "udp"),
    (6, "DNS域名解析", "域名解析", "域名查询", "域名服务器", "域名查ip", "网址怎么变成ip", "递归查询", "迭代查询", "dns"),
    (6, "DHCP动态主机配置", "自动分配ip", "自动获取ip", "动态分配地址", "dhcp"),
    (6, "HTTP超文本传输协议", "http", "https"),
    (6, "WWW与万维网", "万维网", "浏览器", "网页", "网站", "web页", "web服务器", "www"),
    (6, "HTTP连接复用", "持久连接", "非持久", "http持久", "keep-alive"),
    (6, "HTTP缓存", "协商缓存", "条件请求", "etag", "if-none-match", "if-modified-since", "last-modified"),
    (6, "电子邮件协议", "邮件协议", "电子邮件", "邮件用户代理", "邮件服务器", "收邮件", "发邮件", "收取邮件", "发送邮件", "smtp", "pop3", "imap"),
    (6, "FTP文件传输协议", "ftp", "文件传输协议"),
)

_CJK = r"\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
_PARTS = re.compile(rf"[{_CJK}]+|[a-z][a-z0-9]*(?:[._/-][a-z0-9]+)*|\d+(?:\.\d+)*(?:/\d+)?")
_CJK_CHAR = re.compile(rf"[{_CJK}]")
_STOP = frozenset("什么 如何 怎样 怎么 哪些 是否 为什么 多少 下面 下列 关于 计算 说明 以下 有关 分别 试问 答案 解析 考研 真题 请问 参考 第几 这一 一个 两个 这个 那个 可以 能否 该题 408 what how why which a an the of to in for and or is be".split())
_EXAM_ID = re.compile(
    r"(?<!\d)((?:19|20)\d{2})\s*(?:[_-]\s*([1-9]\d?)(?![0-9a-z]|-\d)"
    r"|年?\s*(?:(?:考研|408|真题|计算机网络|计网)\s*){0,5}(?:第\s*)?([1-9]\d?)\s*(?:题|问))"
)
_QUESTION_NUMBER = re.compile(r"(?:第\s*)?([1-9]\d?)\s*题[?。!]?|#?\s*([1-9]\d?)")
_CHAPTERS = {
    1: ("计算机网络体系结构", "计算机网络概述", "网络体系结构", "网络概述"),
    2: ("物理层",),
    3: ("数据链路层", "链路层"),
    4: ("网络层", "网际层"),
    5: ("传输层", "运输层"),
    6: ("应用层",),
}


def _normalize(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    normalized = normalized.replace("–", "-").replace("—", "-")
    normalized = re.sub(r"\s*/\s*", "/", normalized)
    # Normalize spaces at Chinese word boundaries and around Latin terms inside Chinese.
    normalized = re.sub(rf"(?<=[{_CJK}])[ \t]+(?=[{_CJK}a-z0-9])|(?<=[a-z0-9])[ \t]+(?=[{_CJK}])", "", normalized)
    return " ".join(normalized.split())


def _term_pattern(term: str) -> str:
    term = _normalize(term)
    before = r"(?<![a-z0-9])" if term[0].isascii() and term[0].isalnum() else ""
    after = r"(?![a-z0-9])" if term[-1].isascii() and term[-1].isalnum() else ""
    return before + re.escape(term) + after


_LEXICON = tuple(
    (chapter, terms[0], re.compile("|".join(_term_pattern(term) for term in terms)))
    for chapter, *terms in _TERMS
)
_WINDOW_CONTEXT = (
    (3, "数据链路层滑动窗口", re.compile(r"数据链路层|帧|(?<![a-z0-9])(?:gbn|sr)(?![a-z0-9])")),
    (5, "TCP流量控制", re.compile(r"接收方|拥塞窗口|(?<![a-z0-9])(?:tcp|cwnd)(?![a-z0-9/])")),
)
_OSI_CONTEXT = re.compile(r"(?<![a-z0-9])osi(?![a-z0-9])|(?:七|(?<!\d)7)层(?!楼)|会话层|表示层")
_WIRELESS_CONTEXT = re.compile(r"无线|接入点|基站|wi-?fi|802\.11|(?<![a-z0-9])ap(?![a-z0-9])")
_HIDDEN_NODE = re.compile(r"(?:互相|相互|彼此).{0,8}(?:听不[到见]|感知不到|无法侦听)|互不(?:可见|可闻)")
_RECEIVER_LIMIT = re.compile(
    r"(?:缓存|缓冲区).{0,6}(?:满|剩余|剩下|可用)|(?:已发|发出|在途).{0,10}(?:未|没|尚未)(?:被|收到)?确认"
)
_ROUTE_LOSS = re.compile(r"不可达|无法到达|路由(?:失效|中毒|毒化)|毒性逆转|(?:链路|线路|路径)(?:中断|故障|失效|断开|断掉)")
_DECOMPOSE_DELAY = re.compile(r"哪些|几项|组成|包含|包括|构成|加起来|累加")
_DELAY_PARTS = ("发送时延", "传播时延", "排队时延", "处理时延")
_TOPIC_PATTERNS = (
    (1, "吞吐量与链路瓶颈", re.compile(r"链路.{0,15}带宽.{0,5}(?:瓶颈|最[小低慢])|最[小低慢].{0,10}链路.{0,6}(?:速率|带宽)")),
    (1, "端到端时延", re.compile(r"(?:多段|多跳|逐跳|逐段|端到端).{0,45}(?:时延|延迟|等待时间|传输时间|总时间|总耗时|总用时)")),
    (2, "存储转发", re.compile(
        r"(?:收完|完整接收|收齐|收全|收到.{0,6}完整的?(?:包|分组|报文|帧)).{0,18}"
        r"(?:转发|下一段|下一跳|往下[发转]|再发出)")),
    (3, "CRC循环冗余校验", re.compile(r"帧.{0,30}(?:尾部校验|帧尾校验|查错|检错)")),
    (3, "MAC地址", re.compile(r"(?:以太网|以太帧|ethernet|交换机|帧头).{0,30}(?:源|目的|目标)地址")),
    (4, "路由聚合", re.compile(
        r"(?:路由表|路由项|路由条目|转发表|网段|子网|地址块|前缀).{0,35}"
        r"(?:合[成为并]|并成|聚合|汇总|更短.{0,8}前缀|前缀更短|缩短前缀)")),
    (4, "子网划分与CIDR", re.compile(r"(?:划分|等分|分成).{0,12}子网")),
    (4, "子网划分与CIDR", re.compile(r"(?:网段|子网)的?(?:第一个|首个|起始|首|第1个)地址")),
    (4, "IP数据报与分片", re.compile(
        r"(?:(?<![a-z0-9])ip(?:v4)?(?![a-z0-9])|数据报|路由器).{0,45}"
        r"(?:分片|每片|片偏移|(?<![a-z])mf(?![a-z]))")),
)


def _tokens(text: str) -> list[str]:
    tokens = []
    for part in _PARTS.findall(text):
        if _CJK_CHAR.fullmatch(part[0]):
            # Chinese bigrams make exact terms searchable without an external dictionary.
            for i in range(len(part) - 1):
                pair = part[i:i + 2]
                if pair in _STOP:
                    continue
                tokens.append(pair)
                if i + 2 < len(part) and part[i + 1:i + 3] not in _STOP:
                    tokens.append(part[i:i + 3])
        elif part not in _STOP:
            tokens.append(part)
            if any(separator in part for separator in "._/-"):
                tokens.extend(piece for piece in re.split(r"[._/-]", part) if len(piece) > 1)
    return tokens


def _concepts(text: str) -> list[tuple[int, str]]:
    concepts = [(chapter, term) for chapter, term, pattern in _LEXICON if pattern.search(text)]
    # Students often omit 层 when listing OSI layers. Session and
    # representation are ordinary words outside this context, e.g. HTTP.
    if _OSI_CONTEXT.search(text) and "会话" in text and "表示" in text:
        for term in ("OSI七层模型", "会话层", "表示层"):
            item = (1, term)
            if item not in concepts:
                concepts.append(item)
    if _WIRELESS_CONTEXT.search(text) and _HIDDEN_NODE.search(text) and (3, "信道预约") not in concepts:
        concepts.append((3, "信道预约"))
    if _ROUTE_LOSS.search(text) and ((4, "RIP距离向量路由") in concepts or (4, "距离向量路由") in concepts):
        concepts.append((4, "路由不可达"))
    # A DNS record's TTL controls caching. It is not a hop count.
    if (4, "生存时间") in concepts and re.search(r"dns|缓存|域名|资源记录", text) and not re.search(
            r"数据报|路由器|逐跳|转发|跳数|hop[- ]?limit|traceroute|icmp", text):
        concepts.remove((4, "生存时间"))
        if (6, "DNS域名解析") not in concepts and re.search(r"dns|域名|资源记录", text):
            concepts.append((6, "DNS域名解析"))
    for chapter, term, pattern in _TOPIC_PATTERNS:
        if (chapter, term) not in concepts and pattern.search(text):
            concepts.append((chapter, term))
    if (1, "端到端时延") in concepts and (
            _DECOMPOSE_DELAY.search(text) or sum(part in text for part in _DELAY_PARTS) >= 2):
        concepts.append((1, "时延组成"))
    if (4, "IP数据报与分片") in concepts and "偏移" in text and (4, "片偏移") not in concepts:
        concepts.append((4, "片偏移"))
    if ((1, "吞吐量与链路瓶颈") not in concepts
            and re.search(r"各段|几段|多段|多跳|串联|多条链路|各条链路", text)
            and re.search(r"速率|带宽|网速", text)
            and re.search(r"快慢|上限|上界|多快|最[慢快大小高低多]|瓶颈", text)):
        concepts.append((1, "吞吐量与链路瓶颈"))
    if "滑动窗口" in text or "滑窗" in text or _RECEIVER_LIMIT.search(text):
        for chapter, term, context in _WINDOW_CONTEXT:
            if (chapter, term) not in concepts and context.search(text):
                concepts.append((chapter, term))
    return concepts


@dataclass(frozen=True)
class _Query:
    normalized: str
    expanded: str
    aliases: tuple[str, ...]
    chapters: frozenset[int]
    concepts: frozenset[str]
    hints: tuple[str, ...]
    exam_id: str | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "normalized": self.normalized,
            "expanded": self.expanded,
            "aliases": list(self.aliases),
            "chapters": sorted(self.chapters),
            "exam_id": self.exam_id,
        }


def _intent_terms(text: str, topics: Set[str]) -> tuple[str, ...]:
    """Recover operations and fields implicit in descriptions of a task."""
    terms = []
    if "时延组成" in topics and _DECOMPOSE_DELAY.search(text):
        terms.extend(("端到端时延", *_DELAY_PARTS))
    if "存储转发" in topics and re.search(r"切成|分成|拆成|小包|最后一个?包", text):
        terms.extend(("分组交换", "传输时延"))
    if "吞吐量与链路瓶颈" in topics and "吞吐量" not in text:
        terms.extend(("最大吞吐量", "链路带宽"))
    if "子网划分与CIDR" in topics and "掩码" in text and re.search(r"网络地址|网络号|网段|子网地址|子网的?第[一1]个地址", text):
        terms.extend(("子网掩码", "按位与", "网络地址"))
    if "路由聚合" in topics and re.search(r"接口|出口|下一跳", text):
        terms.extend(("路由聚合", "公共前缀"))
    if "香农定理" in topics and re.search(r"噪声|信噪比|snr", text):
        terms.extend(("信噪比", "信道容量"))
        if "容量" in text and "香农" not in text and "奈奎斯特定理" not in topics:
            terms.append("香农公式")
    if "TCP拥塞控制" in topics and "超时" in text and re.search(r"阈值|门限", text):
        terms.extend(("超时重传", "ssthresh", "cwnd"))
    if "IP数据报与分片" in topics and re.search(r"偏移|每片|分片|逐片", text):
        terms.extend(("IP分片", "片偏移", "MTU"))
    if "TCP连接建立" in topics and re.search(r"初始序号|起始序号|第[一二三]次握手", text) and "tls" not in text:
        terms.extend(("三次握手", "SYN", "ACK"))
    return tuple(term for term in terms if _normalize(term) not in text)


def _rewrite(query: str, year: int | None = None) -> _Query:
    normalized = _normalize(query)
    concepts = _concepts(normalized)
    # In a congestion-window exercise RTT often labels the horizontal
    # axis. Keep it as a literal token, without adding a latency intent
    # unless the user is explicitly asking about time or delay.
    if (1, "往返时间") in concepts and (5, "TCP拥塞控制") in concepts and not re.search(
            r"耗时|多久|时间|时延|延迟|测量|估计|估算|(?:需|花|过|等|要)(?:几个|多少个?)rtt", normalized):
        concepts.remove((1, "往返时间"))
    aliases = tuple(term for _, term in concepts if _normalize(term) not in normalized)[:8]
    topics = frozenset(term for _, term in concepts)
    hints = _intent_terms(normalized, topics)
    aliases = tuple(dict.fromkeys((*aliases, *hints)))
    expanded = " ".join((normalized, *aliases)).strip()
    chapter_counts = Counter(chapter for chapter, _ in concepts)
    peak = max(chapter_counts.values(), default=0)
    chapters = frozenset(chapter for chapter, count in chapter_counts.items() if count == peak)
    exam = _EXAM_ID.search(normalized)
    exam_id = f"{exam[1]}_{int(exam[2] or exam[3])}" if exam else None
    # Only a stand-alone question number can borrow the year filter. In
    # particular, an explicit year must not be replaced when the two conflict.
    if year is not None and not exam and (number := _QUESTION_NUMBER.fullmatch(normalized)):
        exam_id = f"{year}_{number[1] or number[2]}"
    return _Query(normalized, expanded, aliases, chapters, topics, hints, exam_id)


def rewrite_query(query: str, *, year: int | None = None) -> dict[str, Any]:
    """Expose the same rewrite used in retrieval for evaluation and UI inspection."""
    return _rewrite(query, year).as_dict()


def _chapter_number(chapter: str) -> int | None:
    chapter = _normalize(chapter)
    explicit = re.match(r"(?:第\s*)?([1-6])\s*(?:章|[:.、]|$)", chapter)
    if explicit:
        return int(explicit[1])
    return next((number for number, names in _CHAPTERS.items() if any(name in chapter for name in names)), None)


_INDEX_NOISE = re.compile(r"!\[[^\]]*\]\([^)]+\)|https?://[^\s<>]+")
_EXAM_SECTION = re.compile(r"\n\s*#\s*二、综合应用题[^\n]*")


def _clean_field(value: str) -> str:
    return _EXAM_SECTION.sub("", _INDEX_NOISE.sub("", value)).strip()


def _document_fields(document: dict) -> tuple[str, str, str]:
    question = str(document.get("question") or document.get("text") or "")
    tags = "、".join(document.get("tags") or [])
    options = document.get("options") or {}
    answer = str(document.get("answer") or "")
    correct = str(options.get(answer, answer))
    analysis = str(document.get("analysis") or "")
    distractors = " ".join(str(value) for key, value in options.items() if key != answer)
    primary = _clean_field("\n".join((question, tags)))
    evidence = _clean_field("\n".join((correct, analysis)))
    return primary, evidence, _clean_field(distractors)


def _rerank_text(document: dict) -> str:
    """Prioritize the stem and correct answer over broad, sometimes noisy tags."""
    question = _clean_field(document.get("question") or document.get("text") or "")
    answer = document.get("answer") or ""
    correct = _clean_field((document.get("options") or {}).get(answer, answer))
    analysis = _clean_field(document.get("analysis") or "")
    tags = "、".join(document.get("tags") or [])
    return f"{question}\n{correct}\n{analysis}\n考点：{tags}"


_TABLE = re.compile(r"\\begin\{array\}.*?\\end\{array\}|<table\b[^>]*>.*?</table>", re.DOTALL | re.IGNORECASE)
_SUBQUESTION = re.compile(r"(?m)(?=^[ \t]*[（(]?\d{1,2}[)）])")


def _focus_passage(document: dict, topics: Set[str], available: int) -> str:
    """Expose a matching subquestion hidden beyond the reranker's prefix."""
    text = _rerank_text(document)
    stem = _clean_field(document.get("question") or document.get("text") or "")
    raw = stem.encode("utf-8")
    if not topics or len(raw) <= available:
        return text
    # Keep the problem and its reasoning together when a table of values
    # would otherwise exhaust the whole context. Preserve the data at the end.
    if document.get("analysis"):
        tables = _TABLE.findall(stem)
        if tables:
            body = _TABLE.sub("[表格]", stem)
            text = body + text[len(stem):] + "\n" + "\n".join(tables)
            stem = body
            raw = stem.encode("utf-8")
    head = raw[:available].decode("utf-8", errors="ignore")
    missing = topics.difference(term for _, term in _concepts(_normalize(head)))
    if not missing:
        return text
    sections = _SUBQUESTION.split(stem)
    # Some imports include numbered solutions in the stem as well.
    best, overlap = "", 0
    for part in sections[1:]:
        if not re.search(r"[？?]", part):
            continue
        hits = sum(term in missing for _, term in _concepts(_normalize(part)))
        if hits > overlap:
            best, overlap = part.strip(), hits
    return best + "\n" + head if best else text


class _HttpReranker:
    """Score candidate excerpts with a rerank API or the local llama.cpp server."""

    def __init__(self, address: str, *, api_key: str | None, model: str | None, timeout: float) -> None:
        try:
            url = httpx.URL(address.strip())
        except httpx.InvalidURL:
            raise ValueError("Invalid reranker_url") from None
        if (url.scheme not in {"http", "https"} or not url.host or url.userinfo
                or url.query or url.fragment or (url.port is not None and not 0 < url.port <= 65535)):
            raise ValueError("reranker_url must be an HTTP(S) URL without credentials, query or fragment")
        self.model = (model or "").strip()
        key = (api_key or "").strip()
        if key and not re.fullmatch(r"[!-~]+", key):
            raise ValueError("Invalid reranker_api_key")
        self._headers = {"Authorization": f"Bearer {key}"} if key else {}
        self.timeout = timeout
        path = url.path.rstrip("/")
        if not path:
            url = url.copy_with(path="/v1/rerank" if self.model or key else "/reranking")
        elif path.endswith("/v1"):
            url = url.copy_with(path=path + "/rerank")
        self.url = url
        local = url.host in {"127.0.0.1", "localhost", "::1"}
        self.backend = "llama.cpp · Qwen3" if local and not (self.model or key) else "rerank-api"

    def predict(self, pairs: list[tuple[str, str]], **kwargs) -> list[float]:
        # Byte-level BPE uses at most one token per UTF-8 byte. Leave space
        # for the Qwen prompt in each of the server's 1024-token slots.
        query = pairs[0][0].encode("utf-8")[:_RERANK_QUERY_BYTES].decode("utf-8", errors="ignore")
        available = _RERANK_PAIR_BYTES - len(query.encode("utf-8"))
        documents = [text.encode("utf-8")[:available].decode("utf-8", errors="ignore") for _, text in pairs]
        payload = {"query": query, "documents": documents}
        if self.model:
            payload.update(model=self.model, top_n=len(documents))
        try:
            response = httpx.post(self.url, json=payload, headers=self._headers,
                                  timeout=self.timeout, trust_env=False, follow_redirects=False)
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError, RecursionError):
            raise RuntimeError("HTTP reranker unavailable or malformed response") from None
        rows = data.get("results") if isinstance(data, dict) else None
        if not isinstance(rows, list) or len(rows) != len(documents):
            raise ValueError("Invalid reranker result count")
        # APIs sort by relevance. Fusion needs the original candidate order.
        scores = {}
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Invalid reranker result")
            index, score = row.get("index"), row.get("relevance_score")
            if type(index) is not int or not 0 <= index < len(rows) or index in scores:
                raise ValueError("Invalid reranker result index")
            if type(score) not in (float, int) or not 0 <= score <= 1:
                raise ValueError("Invalid reranker score")
            scores[index] = score
        if not any(scores.values()):
            raise ValueError("HTTP reranker returned only zero scores")
        return [scores[i] for i in range(len(rows))]


class HybridRetriever:
    """In-memory retrieval for the small course corpus.

    Set embedding_model to a SentenceTransformers ID or local path for dense
    embeddings, and reranker_model to a CrossEncoder ID or local path for
    learned reranking. As an alternative, setting reranker_url sends queries
    and candidate excerpts to that service. Set reranker_api_model and
    reranker_api_key for hosted APIs. Defaults require no model downloads.
    """

    def __init__(
        self,
        documents: list[dict],
        *,
        embedding_model: str | None = None,
        reranker_model: str | None = None,
        reranker_url: str | None = None,
        reranker_api_model: str | None = None,
        reranker_api_key: str | None = None,
        reranker_timeout: float = 4.0,
        rerank_k: int = _RERANK_SHORTLIST,
        dense_threshold: float | None = None,
        candidate_k: int = 20,
        bm25_weight: float = 1.0,
        dense_weight: float = 1.0,
        use_jieba: bool = False,
        use_faiss: bool = False,
    ) -> None:
        if candidate_k < 1:
            raise ValueError("candidate_k must be positive")
        if type(rerank_k) is not int or rerank_k < 1:
            raise ValueError("rerank_k must be a positive integer")
        if reranker_url and reranker_model:
            raise ValueError("Configure only one of reranker_url and reranker_model")
        if not reranker_url and (reranker_api_model or reranker_api_key):
            raise ValueError("A reranker API model or key requires reranker_url")
        if (type(reranker_timeout) not in (int, float) or not math.isfinite(reranker_timeout)
                or reranker_timeout <= 0):
            raise ValueError("reranker_timeout must be a positive finite number")
        self._rerank_k = rerank_k
        self._reranker = _HttpReranker(
            reranker_url, api_key=reranker_api_key, model=reranker_api_model, timeout=reranker_timeout,
        ) if reranker_url else None
        if any(not math.isfinite(weight) or weight <= 0 for weight in (bm25_weight, dense_weight)):
            raise ValueError("RRF weights must be positive finite numbers")
        if use_faiss and not embedding_model:
            raise ValueError("FAISS requires a configured embedding model")
        self._tokenize = _tokens
        self.tokenizer_backend = "cjk-ngram"
        if use_jieba:
            import jieba

            segmenter = jieba.Tokenizer()
            segmenter.initialize()

            def jieba_tokens(text: str) -> list[str]:
                # Retain the deterministic bigrams for protocol spellings and rare terms.
                return _tokens(text) + [word for word in segmenter.lcut(text, HMM=False)
                                        if len(word) > 2 and re.fullmatch(r"[\u3400-\u9fff]+", word)]

            self._tokenize = jieba_tokens
            self.tokenizer_backend = "jieba+cjk-ngram"
        self.documents = list(documents)
        fields = [_document_fields(document) for document in documents]
        self._passages = ["\n".join(field for field in item[:2] if field) for item in fields]
        self._chapters = [_chapter_number(str(document.get("chapter") or "")) for document in documents]
        self._ids = {document["id"]: i for i, document in enumerate(documents)}
        if len(self._ids) != len(self.documents):
            raise ValueError("duplicate document ID")
        self._candidate_k = candidate_k
        self._bm25_weight = bm25_weight
        self._dense_weight = dense_weight
        self._postings: dict[str, list[tuple[int, float, bool]]] = defaultdict(list)
        self._document_concepts: list[set[str]] = []
        self._evidence_concepts: list[set[str]] = []
        self._main_topics: list[set[str]] = []
        n = len(documents)
        field_counts = [[Counter(self._tokenize(_normalize(field))) for field in item] for item in fields]
        average_lengths = [max(1, sum(sum(counts.values()) for counts in field) / max(1, n))
                           for field in zip(*field_counts)] if field_counts else [1, 1, 1]
        token_counts = []
        concept_document_frequency = Counter()
        for i, (item, count_fields) in enumerate(zip(fields, field_counts)):
            weighted_counts: dict[str, float] = defaultdict(float)
            # BM25F first normalizes each field independently, then saturates the
            # combined frequency. An incorrect choice is weak evidence of relevance.
            for counts, weight, average in zip(count_fields, (2.0, 1.0, 0.15), average_lengths):
                normalizer = 0.65 + 0.35 * sum(counts.values()) / average
                for term, count in counts.items():
                    weighted_counts[term] += weight * count / normalizer
            for term, count in weighted_counts.items():
                in_evidence = term in count_fields[0] or term in count_fields[1]
                self._postings[term].append((i, count, in_evidence))
            concepts = {term for _, term in _concepts(_normalize(" ".join(item[:2])))}
            self._document_concepts.append(concepts)
            # A broad tag such as "CSMA/CD与以太网" helps recall but does
            # not by itself mean a question discusses collision detection.
            # Grant the extra topic boost only for matches in the content.
            stem = _clean_field(documents[i].get("question") or documents[i].get("text") or "")
            main = _SUBQUESTION.split(stem, maxsplit=1)[0]
            self._main_topics.append({term for _, term in _concepts(_normalize(main))})
            self._evidence_concepts.append({term for _, term in _concepts(_normalize(stem + "\n" + item[1]))})
            concept_document_frequency.update(concepts)
            token_counts.append(weighted_counts)
        self._idf = {term: math.log1p((n - len(postings) + 0.5) / (len(postings) + 0.5)) for term, postings in self._postings.items()}
        self._concept_idf = {term: math.log1p(n / count) for term, count in concept_document_frequency.items()}
        self._encoder = None
        self._faiss = None
        self.vector_index = "in-memory"
        self.dense_backend = embedding_model or "lexical-concept-cosine"
        self.reranker_backend = self._reranker.backend if self._reranker else (reranker_model or "rrf-topic-affinity")
        self._dense_threshold = dense_threshold if dense_threshold is not None else (0.5 if embedding_model else 0.07)
        if embedding_model:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:
                raise RuntimeError("Dense model requires sentence-transformers") from exc
            self._encoder = SentenceTransformer(embedding_model, trust_remote_code=False)
            self._vectors = self._encoder.encode(self._passages, normalize_embeddings=True, show_progress_bar=False) if self._passages else None
            if use_faiss and self._vectors is not None:
                import faiss

                self._faiss = faiss.IndexFlatIP(self._vectors.shape[1])
                self._faiss.add(self._vectors.astype("float32", copy=False))
                self.vector_index = "faiss-flat-ip"
        else:
            self._vectors = [self._concept_vector(counts, concepts) for counts, concepts in zip(token_counts, self._document_concepts)]
        if reranker_model:
            try:
                from sentence_transformers import CrossEncoder
                from torch.nn import Sigmoid
            except ImportError as exc:
                raise RuntimeError("Reranker model requires sentence-transformers") from exc
            # Some models return raw relevance logits by default. Fusion needs
            # the same probability scale regardless of checkpoint configuration.
            self._reranker = CrossEncoder(
                reranker_model,
                trust_remote_code=False,
                max_length=256,
                activation_fn=Sigmoid(),
            )
        if self._reranker is not None:
            # Scope the cache to this immutable index and this model. Keys
            # include the exact reranker input and the ordered candidate IDs.
            # Do not cache a mutable API result or a failed prediction.
            self._predict = lru_cache(maxsize=64)(self._predict)

    def _predict(self, query: str, shortlist: tuple[int, ...]) -> tuple[float, ...]:
        topics = {term for _, term in _concepts(_normalize(query))}
        available = _RERANK_PAIR_BYTES - min(_RERANK_QUERY_BYTES, len(query.encode("utf-8")))
        pairs = [(query, _focus_passage(self.documents[i], topics, available)) for i in shortlist]
        values = tuple(float(v) for v in self._reranker.predict(pairs, batch_size=8, show_progress_bar=False))
        if len(values) != len(shortlist) or not all(math.isfinite(v) for v in values):
            raise ValueError("invalid reranker predictions")
        return values

    def _concept_vector(self, counts: Mapping[str, float], concepts: Set[str]) -> dict[str, float]:
        vector = {
            token: math.sqrt(count) * (0.5 + math.sqrt(self._idf[token]))
            for token, count in counts.items()
            if token in self._idf
        }
        for term in sorted(concepts):
            vector["#" + term] = 2.0 + self._concept_idf.get(term, 0.0)
        magnitude = math.sqrt(sum(value**2 for value in vector.values()))
        return {token: weight / magnitude for token, weight in vector.items()} if magnitude else {}

    def _lexical_support(self, original: set[str], concepts: Set[str], allowed: set[int]) -> set[int]:
        hits: Counter[int] = Counter()
        cues = {term for term in original if not term.isdecimal()}
        for term in cues:
            hits.update(i for i, _, in_evidence in self._postings.get(term, ()) if in_evidence and i in allowed)
        required = min(5, max(min(3, len(cues)), math.ceil(0.09 * len(cues))))
        return {i for i in allowed if concepts & self._document_concepts[i] or (required > 0 and hits[i] >= required)}

    def _bm25(self, query: _Query, original: set[str], allowed: set[int]) -> dict[int, float]:
        scores: dict[int, float] = defaultdict(float)
        expanded = {token for alias in query.aliases for token in self._tokenize(_normalize(alias))} - original
        for term in sorted(original | expanded):
            boost = 1.0 if term in original else 0.65
            for i, count, _ in self._postings.get(term, ()):
                if i in allowed:
                    scores[i] += boost * self._idf[term] * count * 2.5 / (count + 1.5)
        return scores

    def _cosines(self, query: _Query, concepts: Set[str], allowed: set[int], supported: set[int]) -> dict[int, float]:
        if self._encoder is not None:
            query_text = _BGE_QUERY_PROMPT + query.expanded if "bge-small-zh" in self.dense_backend.casefold() else query.expanded
            query_vector = self._encoder.encode([query_text], normalize_embeddings=True, show_progress_bar=False)[0]
            if self._faiss is not None:
                similarities, indices = self._faiss.search(query_vector[None, :].astype("float32", copy=False), len(self.documents))
                scores = {int(i): float(score) for i, score in zip(indices[0], similarities[0]) if i in allowed}
            else:
                similarities = self._vectors @ query_vector
                scores = {i: float(similarities[i]) for i in allowed}
        else:
            counts = Counter(self._tokenize(query.normalized))
            for alias in query.aliases:
                counts.update(self._tokenize(_normalize(alias)))
            query_vector = self._concept_vector(counts, concepts)
            scores = {i: sum(weight * self._vectors[i].get(term, 0.0) for term, weight in query_vector.items()) for i in supported}
        return {i: score for i, score in scores.items() if math.isfinite(score) and score >= self._dense_threshold}

    def _rank(self, scores: dict[int, float], k: int) -> dict[int, int]:
        ordered = sorted(scores, key=lambda i: (-scores[i], self.documents[i]["id"]))
        return {i: rank for rank, i in enumerate(ordered[:k], start=1)}

    def _shortlist(self, ranked: list[int], k: int, bm25: dict[int, int], dense: dict[int, int],
                   coverage: dict[int, float]) -> tuple[int, ...]:
        """Retain strong single-channel evidence when RRF favours consensus."""
        size = max(k, self._rerank_k)
        if len(ranked) <= size or not coverage:
            return tuple(ranked[:size])
        # Keep the fused top-k and at most a quarter of the budget per
        # channel. A tag or a distractor alone cannot reserve a place.
        quota = min(size // 4, (size - k) // 2)
        protected = set(ranked[:k])
        for i in ranked:
            if coverage[i] and min(bm25.get(i, size + 1), dense.get(i, size + 1)) <= quota:
                protected.add(i)
        for i in ranked:
            if len(protected) == size:
                break
            protected.add(i)
        return tuple(i for i in ranked if i in protected)

    def search(self, query: str, k: int = 3, *, year: int | None = None, strategy: str = "hybrid") -> dict:
        """Return ranked document records and signals without mutating the corpus."""
        if strategy not in {"hybrid", "dense", "bm25"}:
            raise ValueError(f"unsupported strategy: {strategy}")
        if k < 1:
            raise ValueError("k must be positive")
        rewritten = _rewrite(query, year)
        query_info = rewritten.as_dict()
        query_info["rerank_status"] = "skipped"
        allowed = {i for i, document in enumerate(self.documents) if year is None or document.get("year") == year}
        if not rewritten.normalized or not allowed:
            return {"query_info": query_info, "results": []}
        if rewritten.exam_id:
            index = self._ids.get(rewritten.exam_id)
            results = [{"document": self.documents[index], "score": 1.0, "channels": ["exact"]}] if index in allowed else []
            return {"query_info": query_info, "results": results}

        limit = max(k, self._candidate_k)
        original = set(self._tokenize(rewritten.normalized))
        concepts = rewritten.concepts
        supported = self._lexical_support(original, concepts, allowed)
        bm25 = self._bm25(rewritten, original, supported) if strategy != "dense" else {}
        similarities = self._cosines(rewritten, concepts, allowed, supported) if strategy != "bm25" else {}
        dense = {i: s for i, s in similarities.items() if i in supported or s >= 0.65}
        # When a paraphrase has too few literal matches, allow semantic-only
        # candidates to compete, but require independent reranker confirmation.
        provisional = set()
        if strategy == "hybrid" and self._reranker is not None and len(bm25.keys() | dense.keys()) < k:
            provisional = similarities.keys() - dense.keys()
            dense = similarities
        bm25_rank = self._rank(bm25, limit)
        dense_rank = self._rank(dense, limit)
        candidates = bm25_rank.keys() | dense_rank.keys()
        scores = {}
        weights = {term: self._concept_idf[term] for term in sorted(concepts) if term in self._concept_idf}
        # OSI is implied by each named layer. When comparing the two,
        # credit the specific layers rather than counting their parent too.
        if {"表示层", "会话层"} <= weights.keys():
            weights.pop("OSI七层模型", None)
        topic_weight = sum(weights.values())
        coverage = {}
        for i in candidates:
            if strategy == "hybrid":
                scores[i] = sum(weight / (60 + ranks[i]) for ranks, weight in
                                ((bm25_rank, self._bm25_weight), (dense_rank, self._dense_weight)) if i in ranks)
                if self._chapters[i] in rewritten.chapters:
                    scores[i] *= 1.1
                if topic_weight:
                    matched = sum(w for term, w in weights.items() if term in self._evidence_concepts[i])
                    coverage[i] = matched / topic_weight
                    scores[i] *= 1 + 0.55 * coverage[i]
            else:
                scores[i] = (bm25 if strategy == "bm25" else dense)[i]
        ranked = list(self._rank(scores, limit))
        if provisional:
            ranked.sort(key=lambda i: i in provisional)
        neural = {}
        final_scores = scores
        if self._reranker is not None and strategy == "hybrid" and ranked:
            # Keep the original question first. Only add missing task-specific terms.
            shortlist = self._shortlist(ranked, k, bm25_rank, dense_rank, coverage)
            try:
                predictions = self._predict(" ".join((query.strip(), *rewritten.hints)), shortlist)
                neural = dict(zip(shortlist, predictions))
                strongest_fused = max(scores[i] for i in shortlist)
                final_scores = {
                    i: 0.9 * prediction + 0.1 * scores[i] / strongest_fused
                    for i, prediction in neural.items()
                    if i not in provisional or prediction >= 0.5
                }
                # When scores saturate on a single topic, prefer dedicated
                # problems over passing mentions in a solution or subtask.
                # Require a full top-k of high-confidence direct matches.
                if len(concepts) == 1:
                    direct = {i for i in final_scores if concepts <= self._main_topics[i]}
                    if sum(neural[i] >= 0.95 for i in direct) >= k:
                        for i in final_scores.keys() - direct:
                            final_scores[i] *= 0.95
                ranked = list(self._rank(final_scores, k))
                # Intervene only when an apparent match covers none of the
                # user's topics and a fully grounded alternative exists.
                # Otherwise even strong, complementary sources can be
                # displaced merely for covering different parts of a query.
                if (len(weights) >= 2 and any(coverage[i] == 0 for i in ranked)
                        and any(coverage[i] == 1 for i in final_scores)):
                    final_scores = {
                        i: 0.60 * neural[i] + 0.10 * scores[i] / strongest_fused + 0.30 * coverage[i]
                        for i in final_scores
                    }
                    ranked = list(self._rank(final_scores, k))
                query_info["rerank_status"] = "applied"
            except (RuntimeError, ValueError):
                query_info["rerank_status"] = "fallback"
                ranked = [i for i in ranked if i not in provisional]
                _LOG.warning("Reranking failed, using fused scores")

        results = []
        for i in ranked[:k]:
            channels = [name for name, ranks in (("bm25", bm25_rank), ("dense", dense_rank)) if i in ranks]
            results.append({
                "document": self.documents[i],
                "score": round(final_scores[i], 6),
                "channels": channels,
                "bm25_rank": bm25_rank.get(i),
                "dense_rank": dense_rank.get(i),
                "bm25_score": round(bm25[i], 6) if i in bm25_rank else None,
                "dense_score": round(dense[i], 6) if i in dense_rank else None,
                "fused_score": round(scores[i], 6) if strategy == "hybrid" else None,
                "rerank_score": round(neural[i], 6) if i in neural else None,
                "topic_coverage": round(coverage[i], 6) if i in coverage else None,
            })
        return {"query_info": query_info, "results": results}
