"""Conservative, single-problem network calculations. Unsupported inputs fall through."""

from __future__ import annotations

import ipaddress
import math
import re
import unicodedata


_NUMBER = r"[0-9]{1,12}(?:\.[0-9]{1,8})?"
_RATE = r"[kKMGT]?b(?:it)?(?:/s|ps)(?![a-zA-Z/])"
_SCALE = {"k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9, "T": 1e12}
_IP = r"(?:[0-9]{1,3}\.){3}[0-9]{1,3}"


def _fmt(value: float) -> str:
    return f"{value:.10g}"


def _steps(*parts: tuple[str, str]) -> str:
    return "\n\n".join(f"**{i}. {title}。** {text}" for i, (title, text) in enumerate(parts, 1))


def _ungroup(q: str) -> str:
    """Allow thousands grouping in scalar expressions, never in lists of link rates."""
    return re.sub(r"(?<![\d.,])\d{1,3}(?:,\d{3})+(?![\d,])", lambda m: m[0].replace(",", ""), q)


def _delay(q: str) -> str | None:
    if not re.search(r"时延|延迟|多久|耗时|多长时间|发送时间|传播时间", q):
        return None
    if re.search(r"往返|RTT|首位到达|第[一1]位到达|多跳|串联|转发|路由器|交换机|分片|分组数|吞吐量|利用率"
                 r"|[两二三四五六七八九十多]\s*(?:个)?(?:帧|包|分组|报文|链路|段)|连续发送", q, re.I):
        return None
    # Normalize velocity separately: a distance in km and a speed in km/s
    # cannot both be treated as distances.
    q = re.sub(rf"每秒\s*({_NUMBER})\s*(亿米|千米|公里|米)", r"\1\2/s", _ungroup(q))
    q = q.replace("每秒", "/s").replace("/秒", "/s")
    pattern = re.compile(
        rf"({_NUMBER})\s*(?:(?P<rate>{_RATE})|"
        rf"(?P<speed>(?:亿米|千米|公里|米|km|m)/s)|"
        rf"(?P<length>KiB|MiB|KB|MB|字节|比特|bits?|B|b)|(?P<distance>千米|公里|米|km|m))"
        r"(?![a-zA-Z/])"
    )
    values = {}
    for m in pattern.finditer(q):
        kind = m.lastgroup
        unit = m[kind]
        value = float(m[1])
        if kind in values or value <= 0:
            return None
        if kind == "rate":
            value *= _SCALE.get(unit[0], 1)
        elif kind == "length":
            value *= {"B": 8, "字节": 8, "KiB": 8192, "KB": 8192, "MiB": 8388608, "MB": 8388608}.get(unit, 1)
            if not value.is_integer():
                return None
        else:
            value *= {"亿米": 1e8, "千米": 1e3, "公里": 1e3, "km": 1e3}.get(unit.removesuffix("/s"), 1)
        values[kind] = value
    if re.search(r"\d", pattern.sub("", q)):
        return None  # Extra conditions, multiple frames or unsupported units.
    parts = []
    if values.keys() >= {"length", "rate"}:
        bits, rate = values["length"], values["rate"]
        send = bits / rate * 1000
        conversion = "按 1 KB = 1024 B、1 MB = 1024 KB 换算。" if re.search("[KM]B", q) else ""
        parts.append(("发送时延", f"{conversion}`L/R = {_fmt(bits)} bit ÷ {_fmt(rate)} bit/s = {_fmt(send)} ms`。"))
    if values.keys() >= {"distance", "speed"}:
        distance, speed = values["distance"], values["speed"]
        propagation = distance / speed * 1000
        parts.append(("传播时延", f"`d/v = {_fmt(distance)} m ÷ {_fmt(speed)} m/s = {_fmt(propagation)} ms`。"))
    if len(parts) == 2:
        parts.append(("单程合计", "单帧、单链路，忽略处理和排队时延，从开始发送到收齐最后一位需 "
                      f"`{_fmt(send)} + {_fmt(propagation)} = {_fmt(send + propagation)} ms`。"))
    elif len(parts) == 1 and len(values) == 2 and not re.search("总|合计|收齐|端到端", q):
        if parts[0][0][:2] not in q or ("传播" in q and "发送" in q):
            return None
    else:
        return None
    return _steps(*parts)


def _bottleneck(q: str) -> str | None:
    if not (re.search("串联|依次|顺序经过|段链路|条链路|多跳", q) and
            re.search("吞吐|瓶颈|速率上限|最大速率|带宽上限|最高速率", q)):
        return None
    if re.search(r"并联|聚合|共享|均分|时延|重传|利用率|多流|竞争流|\d,\d{3}(?!\d)", q):
        return None
    segments = re.findall(r"(\d{1,3})\s*[段条]链路", q)
    q = re.sub(r"\d{1,3}\s*[段条]链路", "链路", q)
    values = list(re.finditer(rf"({_NUMBER})\s*({_RATE})?", q))
    if len(values) < 2 or not values[-1][2] or any(int(x) != len(values) for x in segments):
        return None
    if any(not re.fullmatch(r"\s*[,、和与及]\s*", q[a.end():b.start()]) for a, b in zip(values, values[1:])):
        return None
    # Either every value has its own unit, or a single unit follows the list.
    if sum(bool(m[2]) for m in values) not in (1, len(values)):
        return None
    rates = [float(m[1]) * _SCALE.get((m[2] or values[-1][2])[0], 1) / 1e6 for m in values]
    if min(rates) <= 0:
        return None
    return _steps(("确定瓶颈", "串联路径上的每一段都要承载同一条流。统一为 Mb/s，"
                   f"`min({', '.join(map(_fmt, rates))}) = {_fmt(min(rates))} Mb/s`。"),
                  ("区分上限与实测", "无竞争且充分流水时，单流速率受最慢链路限制。"
                   "协议首部和重传会消耗带宽，应用层实测有效吞吐量可以更低。"))


def _capacity(q: str) -> str | None:
    if not re.search("带宽|带限|低通", q) or not re.search("速率|容量|上限|码元率|比特率|波特率", q):
        return None
    q = _ungroup(q)
    width = re.search(rf"({_NUMBER})\s*([kKMG]?Hz)(?![a-zA-Z/])", q)
    if not width or float(width[1]) <= 0 or re.search(r"[-−负.]\s*$", q[:width.start()]):
        return None
    bandwidth = float(width[1]) * _SCALE.get(width[2][0], 1)
    rest = q[:width.start()] + q[width.end():]
    snr = re.search(rf"(线性信噪比|信噪比|S/N|SNR)\s*(?:为|是|=|:)?\s*([+-]?{_NUMBER})\s*(dB|分贝|倍)?(?![a-zA-Z/])", rest, re.I)
    if snr:
        if re.search("奈氏|奈奎斯特|无噪声|码元|电平|进制|反求|所需|最低信噪比", q):
            return None
        remaining = rest[:snr.start()] + rest[snr.end():]
        precision = re.search(r"(?:精确到|约)\s*0\.(0{0,5}1)\s*kb/s", remaining)
        digits = 1
        if precision:
            digits = len(precision[1])
            remaining = remaining[:precision.start()] + remaining[precision.end():]
        if re.search(r"\d", remaining):
            return None
        value = float(snr[2])
        if snr[3] and snr[3] != "倍":
            if snr[1].startswith("线性") or abs(value) > 300:
                return None
            ratio = 10 ** (value / 10)
            conversion = f"`S/N = 10^({_fmt(value)}/10) = {_fmt(ratio)}`。"
        elif value >= 0 and (snr[1] in ("线性信噪比", "S/N") or snr[3] == "倍"):
            ratio = value
            conversion = f"题设已给出线性功率比 `S/N = {_fmt(ratio)}`。"
        else:
            return None
        capacity = bandwidth * math.log1p(ratio) / math.log(2)
        return _steps(("换算信噪比", conversion),
                      ("计算香农容量", f"`C = B × log₂(1 + S/N) = {_fmt(bandwidth)} × log₂(1 + {_fmt(ratio)})`，"
                       f"约 `{_fmt(capacity)} bit/s`（`{capacity / 1000:.{digits}f} kb/s`）。"))
    if not re.search("无噪声|无噪音|理想低通|奈氏|奈奎斯特", q) or re.search("信噪比|dB|香农|带通|有噪", q):
        return None
    baud = ("奈奎斯特码元率上限", f"理想无噪声低通信道中，`2B = 2 × {_fmt(bandwidth)} = {_fmt(2 * bandwidth)} Baud`。")
    states = re.search(r"(?:M\s*=|码元状态数[为是:]?)\s*(\d{1,8})|"
                       r"(\d{1,8})\s*(?:种(?:不同的?)?(?:码元|状态|电平)|电平|进制|元调制)", rest)
    if not states and re.search("波特率|码元速?率", rest) and not re.search(r"\d|比特|数据速率|传输速率|容量", rest):
        return _steps(baud)
    if not states or re.search(r"\d", rest[:states.start()] + rest[states.end():]):
        return None
    count = int(states[1] or states[2])
    if count < 2 or count & (count - 1):
        return None
    bits = count.bit_length() - 1
    return _steps(baud,
                  ("换算最高比特率", f"每个码元携带 `log₂({count}) = {bits} bit`，"
                   f"`2B × log₂(M) = {_fmt(2 * bandwidth)} × {bits} = {_fmt(2 * bandwidth * bits)} bit/s`。"))


def _windows(q: str) -> str | None:
    gbn = re.search(r"\bGBN\b|回退\s*N\s*帧|后退\s*N\s*帧|Go-Back-N", q, re.I | re.ASCII)
    sr = re.search(r"\bSR\b|选择重传|选择重发", q, re.I | re.ASCII)
    if not (gbn or sr) or not re.search("窗口|发送窗", q) or not re.search("最大|至多|上限|最多", q):
        return None
    bits = re.search(r"(?:帧序号|序号|编号|序列号)(?:字段|长度)?\s*(?:为|占|用|是|使用|有|=)?\s*"
                     r"(\d{1,2})\s*(?:位|bits?|比特)|(\d{1,2})\s*(?:位|bits?|比特)\s*的?(?:序号|编号|序列号)", q)
    if not bits or re.search(r"\d|不等|不同大小|不相同|非对称|利用率|吞吐量|最小", q[:bits.start()] + q[bits.end():]):
        return None
    n = int(bits[1] or bits[2])
    if not 1 <= n <= 32:
        return None
    lines = [("计算序号空间", f"`{n}` 位序号循环使用，共有 `2^{n} = {2**n}` 个不同序号。")]
    if gbn:
        lines.append(("回退 N 帧（GBN）", f"接收窗口为 1，不缓存乱序帧。最大发送窗口为 `2^{n} − 1 = {2**n - 1}` 帧。"))
    if sr:
        lines.append(("选择重传（SR）", f"收发窗口之和不能超过序号空间，以免新旧帧混淆。若收发窗口等大，"
                      f"每个窗口最大为 `2^{n} ÷ 2 = {2**(n - 1)}` 帧。SR 可在接收窗口内缓存乱序帧。"))
    return _steps(*lines)


def _route(q: str) -> str | None:
    if not re.search("路由表|下一跳|最长前缀|转发表|发给谁|走哪", q):
        return None
    entries = re.compile(rf"(?<![\d./])({_IP}/\d{{1,2}}|默认(?:路由)?)(?![\d./])"
                         rf"(?:\s*(?:→|->|=>|:)\s*({_IP}|[a-zA-Z0-9_-]+|[甲乙丙丁戊己庚辛壬癸]"
                         rf"|(?:接口|端口|路由器)\s*[a-zA-Z0-9_-]+)(?![\d./]))?")
    remaining = entries.sub(" ", q)
    destinations = re.findall(rf"(?<![\d./]){_IP}(?![\d./])", remaining)
    if len(destinations) != 1 or re.search(r"[/→]|->|=>|聚合|策略路由|源地址|子网掩码|广播地址", remaining):
        return None
    routes = {}
    try:
        address = ipaddress.IPv4Address(destinations[0])
        for row in entries.finditer(q):
            prefix = ipaddress.IPv4Network("0.0.0.0/0" if row[1].startswith("默认") else row[1])
            if prefix in routes:
                return None
            if row[2] and "." in row[2]:
                ipaddress.IPv4Address(row[2])
            routes[prefix] = row[2]
    except ValueError:
        return None
    if not routes or (None in routes.values() and (any(routes.values()) or "最长前缀" not in q or "默认" in q)):
        return None
    matches = [prefix for prefix in routes if address in prefix]
    if not matches:
        return f"**没有匹配项。** `{address}` 不属于给出的任何前缀，表中也没有默认路由，无法确定下一跳。"
    best = max(matches, key=lambda network: network.prefixlen)
    next_hop = f"，转发至 `{routes[best]}`" if routes[best] else ""
    return _steps(("检查目的地址", f"`{address}` 匹配 " + "、".join(f"`{prefix}`" for prefix in matches) + "。"),
                  ("最长前缀匹配", f"在命中项中选前缀最长的 `{best}`{next_hop}。"))


def calculate_network(query: str) -> str | None:
    """Solve explicit network exercises, without inferring unprovided operands."""
    q = unicodedata.normalize("NFKC", query.replace("，", "、").replace("10⁸", "10^8"))
    q = q.replace("−", "-")
    q = re.sub(r"(?<![\d.])(\d(?:\.\d+)?)\s*(?:[×*x]\s*10\^|[eE]\+?)8\s*m/s", r"\1亿米/s", q)
    if not re.search(r"\d", q) or re.search(r"(?:19|20)\d\d\s*(?:年|_)\s*(?:第)?\d|如图|下图|根据图", q):
        return None
    if "/" in q:
        routed = _route(q)
        if routed:
            return routed
    if re.search(r"(?<!\d)\.\d|[负-]\s*\d", q) and not re.search("信噪比|SNR|S/N", q):
        return None
    return _capacity(q) or _windows(q) or _delay(q) or _bottleneck(q)
