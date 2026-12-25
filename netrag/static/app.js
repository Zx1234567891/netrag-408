import { $, api, btn, duration, el, facts, icon, iconBtn, labelOf, rich, showDialog, toast } from "./ui.js";

const pages = {ask: "智能问答", library: "题库浏览", saved: "我的收藏", topics: "考点分析"};
const names = {hybrid: "混合检索", dense: "向量检索", bm25: "BM25 关键词检索"};
const modes = {llm: "模型解析", extractive: "资料解析", calculation: "公式推导", insufficient: "资料不足"};
const providers = {siliconflow: "硅基流动", dashscope: "阿里云百炼", custom: "自定义接口"};
const bases = {bundled: "内置真题库", custom: "自定义题库", demo: "演示知识库"};
const filters = ["find", "kind", "chapter", "lib-year"];
const take = 12;
let health, catalog, frequency, chapters, recent, saved, page, controller;
let exampleGroup = 0, currentPage = 1, selectedTag = "", recentOnly = false;
const answers = new Map();
const exams = () => health.mode === "exam";
const storageKey = name => `netrag.${health.mode}.${name}`;

function readLocal(name) {
  try {
    const items = JSON.parse(localStorage.getItem(storageKey(name)));
    if (Array.isArray(items)) return items;
  } catch { /* Browsing still works when storage is disabled. */ }
  return [];
}

function saveLocal(name, value) {
  try { localStorage.setItem(storageKey(name), JSON.stringify(value)); }
  catch { toast("无法写入浏览器存储，本次更改仅在当前页面可见。"); }
}

function title(glyph, text) {
  return el("h2", "", icon(glyph), text);
}

function panel(heading, ...content) {
  return el("section", "panel", el("div", "panel-title", heading), ...content);
}

function setTheme(dark) {
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  $("theme").replaceChildren(icon(dark ? "sun" : "moon"));
  $("theme").title = dark ? "使用浅色主题" : "使用深色主题";
  $("theme").setAttribute("aria-label", $("theme").title);
}

const small = matchMedia("(max-width: 800px)");
function sidebar(visible) {
  document.body.classList.toggle("collapsed", !visible && !small.matches);
  document.body.classList.toggle("menu-open", visible && small.matches);
  $("scrim").hidden = !visible || !small.matches;
  $("sidebar").inert = !visible;
  document.querySelector(".workspace").inert = small.matches && visible;
  $("toggle").setAttribute("aria-expanded", visible);
  if (small.matches && visible) $("new").focus();
}

function showRecent() {
  $("clear").hidden = !recent.length;
  const items = recent.map(entry => {
    const a = el("a", "past", icon("message-square-text"), el("span", "", entry.query));
    a.title = entry.query;
    a.href = "#result/" + entry.id;
    if (location.hash === a.hash) a.setAttribute("aria-current", "page");
    return a;
  });
  $("recent").replaceChildren(...(items.length ? items : [el("p", "hint", "记录仅保存在本机")]));
}

function refreshCount() {
  $("saved-count").textContent = saved.size;
  $("saved-count").hidden = !saved.size;
}

function bookmark(d) {
  const button = iconBtn("收藏", () => {
    if (saved.has(d.id)) saved.delete(d.id);
    else saved.add(d.id);
    saveLocal("saved", [...saved]);
    refreshCount();
    for (const item of document.querySelectorAll("[data-bookmark]")) {
      if (item.dataset.bookmark === d.id) update(item);
    }
    if (page === "saved") renderLibrary();
  }, "bookmark");
  function update(item) {
    const active = saved.has(d.id);
    item.setAttribute("aria-pressed", active);
    item.title = active ? "取消收藏" : "收藏";
    item.setAttribute("aria-label", item.title + " · " + labelOf(d));
    item.replaceChildren(icon(active ? "bookmark-check" : "bookmark"));
  }
  button.dataset.bookmark = d.id;
  update(button);
  return button;
}

function navigate(hash) {
  if (location.hash === "#" + hash) route();
  else location.hash = hash;
}

function setQuery({query = "", year = null, strategy = "hybrid", search = false} = {}) {
  $("question").value = query;
  $("strategy").value = strategy;
  $("year-filter").value = year || "";
  $("only-search").checked = search;
  $("form-error").hidden = true;
  submitLabel();
}

function edit(entry) {
  setQuery(entry);
  navigate("ask");
  $("question").focus();
}

function submitLabel() {
  $("submit-button").querySelector("span").textContent = $("only-search").checked ? "开始检索" : "开始解答";
}

function setBusy(busy) {
  $("waiting").hidden = !busy;
  $("suggestions").hidden = busy;
  for (const field of $("ask-form").elements) field.disabled = busy;
}

function stop() {
  controller?.abort();
  controller = null;
  setBusy(false);
}

function formError(text) {
  $("form-error").hidden = false;
  $("form-error").textContent = text;
  $("question").focus();
}

async function submit(event) {
  event.preventDefault();
  if (controller) return;
  const query = $("question").value.trim();
  if (Array.from(query).length < 2) return formError("请输入至少两个字符，例如 TCP 三次握手。");
  const strategy = $("strategy").value, year = Number($("year-filter").value) || null;
  const search = $("only-search").checked;
  const job = new AbortController();
  controller = job;
  $("form-error").hidden = true;
  $("waiting").querySelector("span").textContent = search ? "正在检索相关资料…" : "正在检索资料并整理解析…";
  setBusy(true);
  const timeout = setTimeout(() => job.abort("timeout"), 65000);
  try {
    const result = await api(search ? "search" : "ask", {
      method: "POST", signal: job.signal, headers: {"Content-Type": "application/json"},
      body: JSON.stringify({query, year, strategy}),
    });
    if (controller !== job) return;
    const id = Date.now().toString(36);
    const entry = {query, year, strategy, search, id};
    answers.set(id, result);
    recent = [entry, ...recent.filter(r => r.query !== query || r.strategy !== strategy || r.year !== year || r.search !== search)].slice(0, 20);
    for (const key of answers.keys()) if (!recent.some(r => r.id === key)) answers.delete(key);
    saveLocal("recent", recent);
    navigate("result/" + id);
  } catch (err) {
    if (job.signal.aborted && job.signal.reason !== "timeout") return;
    const message = job.signal.aborted ? "等待超时，请重试或选择仅检索。" : err instanceof TypeError ? "无法连接问答服务，问题已保留，请重试。" : err.message;
    setBusy(false);
    formError(message);
  } finally {
    clearTimeout(timeout);
    if (controller === job) stop();
  }
}

function showExamples() {
  const find = id => catalog.some(d => d.id === id);
  const list = [
    ["file-text", "sky", find("2024_38") ? "2024 年第 38 题怎么解？" : "TCP 为什么要通过三次握手建立连接？"],
    ["network", "violet", "为什么 IPv6 路由器不对数据包分片？"],
    ["calculator", "mint", "192.168.10.77/26 的网络地址和广播地址是多少？"],
    ["layers", "amber", "TCP 接收窗口 8 KB，拥塞窗口 6 KB，在途 2 KB，还能发送多少？"],
    ["globe", "violet", "从输入域名到拿到 IP 地址，DNS 要做什么？"],
    ["route", "sky", "路由器如何使用最长前缀匹配转发数据包？"],
    ["binary", "mint", "TCP 序列号 100，载荷 24 字节，下一个确认号是多少？"],
    ["image-off", "amber", find("2024_33") ? "2024 年第 33 题，能否根据题图推导？" : "TCP 接收窗口 8 KB，拥塞窗口 6 KB，还能发送多少？"],
  ];
  const items = list.slice(exampleGroup * 4, exampleGroup * 4 + 4);
  $("examples").replaceChildren(...items.map(([glyph, color, text]) => {
    const button = btn("example", null, () => {
      $("question").value = text;
      $("year-filter").value = "";
      $("ask-form").requestSubmit();
    });
    button.append(el("span", "tile " + color, icon(glyph)), el("span", "", text), icon("arrow-up-right"));
    return button;
  }));
}

function showHome() {
  const years = health.years;
  $("lead").textContent = exams()
    ? `${years[0]}–${years.at(-1)} 年 · ${health.exam_count} 道真题 · ${health.concept_count} 张原创考点卡`
    : `基于 ${health.concept_count} 张原创考点卡，查阅知识点与解题步骤`;
  $("question").placeholder = exams() ? "输入问题、粘贴题干，或通过年份和题号查找真题…" : "输入计算机网络问题，或粘贴一道计算题…";
  $("top-title").replaceChildren(icon(exams() ? "chart-column" : "book-open"), exams() ? "近五年高频考点" : "分章考点");
  $("popular").replaceChildren(exams() ? bars(frequency.slice(0, 5)) : chapterList());
  showExamples();
}

function bars(items) {
  const box = el("div", "bars");
  const max = Math.max(1, ...items.map(d => d.recent));
  for (const d of items) {
    const button = btn("bar-row", null, () => openLibrary({tag: d.tag, recent: true}));
    const meter = el("progress");
    meter.max = max;
    meter.value = d.recent;
    meter.setAttribute("aria-hidden", "true");
    button.title = `${d.start_year}–${d.end_year} 年「${d.tag}」共 ${d.recent} 道，查看真题`;
    button.append(el("span", "", d.tag), meter, el("b", "", d.recent, el("small", "", " 次")));
    box.append(button);
  }
  return box;
}

function chapterList() {
  const group = el("div", "chapter-list");
  chapters.forEach((name, i) => {
    const count = catalog.filter(d => d.chapter === name && d.kind === (exams() ? "exam" : "concept")).length;
    const b = btn("chapter", null, () => openLibrary({chapter: name, kind: exams() ? "exam" : "concept"}));
    b.append(el("span", "chapter-index", String(i + 1).padStart(2, "0")), el("span", "", name),
      el("small", "", count + (exams() ? " 题" : " 张")), icon("chevron-right"));
    group.append(b);
  });
  return group;
}

function route() {
  const [target, key] = location.hash.slice(1).split("/");
  const entry = target === "result" && recent.find(r => r.id === key);
  const output = entry && answers.get(key);
  if (target !== "ask") stop();
  if (small.matches) sidebar(false);
  $("dialog").close();
  page = Object.hasOwn(pages, target) ? target : "ask";
  $("crumb").textContent = pages[page];
  document.title = pages[page] + " · NetRAG 408";
  for (const link of document.querySelectorAll("nav a")) {
    if (link.hash === "#" + page) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  $("home").hidden = page !== "ask" || Boolean(output);
  $("results").hidden = !output;
  $("browser").hidden = !["library", "saved"].includes(page);
  $("topics").hidden = page !== "topics";
  if (entry) setQuery(entry);
  if (output) showResult(entry, output);
  else if (entry) toast("已恢复上次问题，提交后可重新查询。");
  if (!$("browser").hidden) {
    resetFilters();
    if (page === "library" && key) {
      const params = new URLSearchParams(key);
      selectedTag = params.get("tag") || "";
      recentOnly = params.has("recent");
      $("kind").value = params.get("kind") || "";
      $("chapter").value = params.get("chapter") || "";
    }
    renderLibrary();
  }
  if (page === "topics") showTopics();
  showRecent();
  window.scrollTo(0, 0);
  if (output) $("main").focus({preventScroll: true});
}

function openLibrary({tag, chapter, kind, recent} = {}) {
  const params = new URLSearchParams();
  if (tag) params.set("tag", tag);
  if (chapter) params.set("chapter", chapter);
  if (kind || tag) params.set("kind", kind || "exam");
  if (recent) params.set("recent", "1");
  navigate("library/" + params);
}

function resetFilters() {
  for (const id of filters) $(id).value = "";
  selectedTag = "";
  recentOnly = false;
  currentPage = 1;
}

function renderLibrary() {
  const favorites = page === "saved";
  $("library-heading").textContent = pages[page];
  $("library-sub").textContent = favorites ? "收藏的资料只保存在当前浏览器。" :
    exams() ? `${health.exam_count} 道历年真题 · ${health.concept_count} 张原创考点卡` : "当前为演示库，仅包含原创考点。";
  const [q, kind, chapter, year] = filters.map(id => $(id).value.trim().toLowerCase());
  const rows = catalog.filter(d => (!favorites || saved.has(d.id)) &&
    (!kind || d.kind === kind) && (!chapter || d.chapter.toLowerCase() === chapter) &&
    (!year || d.year === Number(year)) && (!selectedTag || d.tags.includes(selectedTag)) &&
    (!recentOnly || d.year >= frequency[0]?.start_year) &&
    (!q || [d.id, d.preview, d.chapter, labelOf(d), ...d.tags].join(" ").toLowerCase().replace(/\s/g, "").includes(q.replace(/\s/g, ""))));
  const meta = $("lib-meta");
  meta.replaceChildren(el("span", "", `共 ${rows.length} 条`));
  if (selectedTag) meta.append(btn("chip", selectedTag, () => { selectedTag = ""; renderLibrary(); }, "x"));
  if (recentOnly) meta.append(btn("chip", "近五年", () => { recentOnly = false; renderLibrary(); }, "x"));
  const total = Math.ceil(rows.length / take);
  currentPage = Math.min(currentPage, total || 1);
  const records = rows.slice((currentPage - 1) * take, currentPage * take);
  $("records").replaceChildren(...records.map(d => sourceRow(d)));
  if (!rows.length) {
    const none = favorites && !saved.size;
    $("records").append(el("div", "empty", icon(none ? "bookmark" : "search"),
      el("h2", "", none ? "还没有收藏" : "没有匹配的资料"),
      el("p", "", none ? "点击题目旁的书签，方便下次复习。" : "试试其他关键词，或放宽筛选条件。"),
      btn("secondary", none ? "浏览题库" : "清除筛选", () => none ? openLibrary() : $("reset").click())));
  }
  const pager = $("pagination");
  pager.hidden = total < 2;
  const go = step => { currentPage += step; renderLibrary(); window.scrollTo(0, 0); };
  const prev = iconBtn("上一页", () => go(-1), "chevron-left");
  const next = iconBtn("下一页", () => go(1), "chevron-right");
  prev.disabled = currentPage <= 1;
  next.disabled = currentPage >= total;
  pager.replaceChildren(prev, el("span", "", `${currentPage} / ${total}`), next);
}

function showTopics() {
  const page = $("topics");
  const subtitle = exams() ? `近五年按 ${frequency[0].start_year}–${frequency[0].end_year} 年统计，同一题的同一考点只计一次。`
    : "当前为原创考点库。导入真题后可查看近五年的出题频次。";
  page.replaceChildren(el("div", "page-title", el("h1", "", "考点分析"), el("p", "", subtitle)));
  const list = panel(title("book-open", exams() ? "历年真题分布" : "分章考点"), chapterList());
  if (!exams()) { page.append(list); return; }
  const input = el("input");
  input.placeholder = "查找考点";
  input.type = "search";
  input.setAttribute("aria-label", "查找考点");
  const rows = el("div", "ranking");
  const range = frequency[0];
  const years = Array.from({length: 5}, (_, i) => range.start_year + i);
  function update() {
    rows.replaceChildren(el("div", "trend heading", el("span", "", "关联考点"),
      ...years.map(y => el("span", "", el("span", "century", String(y).slice(0, 2)), String(y).slice(2))),
      el("span", "", "近五年"), el("span", "", "历年")));
    const filtered = frequency.filter(d => d.tag.toLowerCase().includes(input.value.toLowerCase().trim()));
    if (!filtered.length) rows.append(el("p", "hint", "没有匹配的考点。"));
    for (const {tag, recent, total} of filtered) {
      const relevant = catalog.filter(d => d.kind === "exam" && d.tags.includes(tag));
      const row = btn("trend", null, () => openLibrary({tag}));
      row.setAttribute("aria-label", `${tag}，近五年 ${recent} 次，历年 ${total} 次，查看真题`);
      row.title = "查看历年真题 · " + tag;
      row.append(el("span", "", tag), ...years.map(y => {
        const n = relevant.filter(d => d.year === y).length;
        return el("span", "heat l" + Math.min(n, 4), health.years.includes(y) ? n : "—");
      }), el("b", "", recent), el("span", "", total));
      rows.append(row);
    }
  }
  input.addEventListener("input", update);
  update();
  const grid = panel(title("chart-column", "考点频次"), rows);
  grid.firstChild.append(el("label", "query", icon("search"), input));
  page.append(el("div", "columns topic-layout", grid, list));
}

const channelNames = {dense: "向量", bm25: "BM25", exact: "题号匹配"};

function sourceRow(d, index) {
  const top = el("div", "source-meta", el("b", "", labelOf(d)), el("span", "", d.chapter));
  if (d.channels) top.append(el("span", "channels", d.channels.map(c => channelNames[c]).join(" + ")));
  else if (d.type) top.append(el("span", "channels", d.type));
  const b = btn("source-open", null, () => showSource(d));
  if (index != null) b.append(el("span", "index", index + 1));
  const excerpt = (d.preview || d.question).replace(/!\[.*?\]\(.+?\)/g, "［题图］").replace(/<table\b[^>]*>[\s\S]*?<\/table>/gi, "［表格］");
  const content = el("div", "excerpt", top, rich(excerpt));
  if (index == null) content.append(el("small", "", d.tags.slice(0, 4).join("  ·  ")));
  b.append(content);
  return el("div", "source", b, bookmark(d));
}

let sourceRequest = 0;
async function showSource(item) {
  const token = ++sourceRequest;
  showDialog(labelOf(item), el("p", "hint", "正在读取资料…"), true);
  try {
    const d = item.question ? item : await api("sources/" + encodeURIComponent(item.id));
    if (token !== sourceRequest || !$("dialog").open) return;
    const exam = d.kind === "exam";
    const actions = el("div", "row between", el("span", "muted", [d.chapter, d.type, d.score_points ? d.score_points + " 分" : ""].filter(Boolean).join("  ·  ")), bookmark(d));
    const body = el("div", "source-detail", actions, rich(d.question));
    const flags = d.quality_flags || [];
    if (flags.includes("stem_has_image") && !body.querySelector(".external")) {
      body.append(el("p", "notice", "原题含图，当前未收录题图。请对照原卷核实图中条件。"));
    }
    const solution = el("div", "solution");
    if (d.answer) solution.append(el("h3", "", exam ? "参考答案" : "知识要点"), rich(d.answer));
    if (d.analysis) solution.append(el("h3", "", d.analysis_source === "netrag-supplement" ? "补充解析" : "解析"), rich(d.analysis));
    else if (exam) solution.append(el("p", "notice", flags.includes("analysis_mismatch") ?
      "原解析与题干不符，已排除该解析。" : "题库没有提供独立解析。"));
    if (d.errata) solution.append(el("p", "notice", "勘误 · " + d.errata));
    const choices = el("div", "choices");
    const reveal = btn("secondary", "查看答案与解析", () => showKey());
    function showKey(choice) {
      reveal.hidden = true;
      solution.hidden = false;
      for (const option of choices.children) {
        option.disabled = true;
        if (option.dataset.key === d.answer) option.classList.add("correct");
        else if (option.dataset.key === choice) option.classList.add("wrong");
      }
      if (choice) solution.prepend(el("b", "", choice === d.answer ? "回答正确" : `你选择了 ${choice}，请核对参考答案。`));
    }
    for (const [key, value] of Object.entries(d.options || {})) {
      const option = btn("option", null, () => showKey(key));
      option.dataset.key = key;
      option.append(el("b", "", key), rich(value));
      choices.append(option);
    }
    if (exam) body.append(choices, reveal);
    body.append(solution);
    if (exam && !item.question) solution.hidden = true;
    else showKey();
    body.append(facts([["来源编号", d.id], ["关联考点", d.tags.join("、")], ["OSI 层次", d.osi_layer], ["TCP/IP 层次", d.tcpip_layer]]));
    body.append(btn("primary", exam ? "在问答中查看" : "用此问题提问", () => {
      $("dialog").close();
      setQuery({query: exam ? d.id : d.question});
      navigate("ask");
      $("ask-form").requestSubmit();
    }, "messages-square"));
    $("dialog-body").replaceChildren(body);
  } catch {
    if (token === sourceRequest) $("dialog-body").replaceChildren(el("p", "notice", "未能读取来源，请稍后重试。"));
  }
}

function showTrace(output, entry) {
  const info = output.query_info;
  const detail = el("details", "trace", el("summary", "row", icon("route"), "查看检索过程", icon("chevron-down")));
  detail.append(facts([["查询方式", info.exam_id ? "题号精确匹配" : names[entry.strategy]],
    ["归一化", info.normalized], ["扩展检索词", info.aliases?.join("、")],
    ["章节", info.chapters?.map(i => `第 ${i} 章`).join("、")], ["题号", info.exam_id], ["检索耗时", duration(output.retrieval_ms)]]));
  if (!info.exam_id && output.sources.length) {
    const table = el("table");
    const hybrid = entry.strategy === "hybrid";
    const cols = ["来源", "BM25 排名", "向量排名"];
    if (hybrid) cols.push("融合分", "重排分", "考点覆盖");
    cols.push("排序分");
    table.append(el("tr", "", ...cols.map(t => el("th", "", t))));
    const score = n => Number.isFinite(n) ? n.toFixed(4) : "—";
    output.sources.forEach(({ranking: d, score: finalScore}, i) => {
      const cells = [`[${i + 1}]`, d.bm25_rank, d.dense_rank];
      if (hybrid) {
        const coverage = Number.isFinite(d.topic_coverage) ? Math.round(100 * d.topic_coverage) + "%" : "—";
        cells.push(score(d.fused_score), score(d.rerank_score), coverage);
      }
      cells.push(score(finalScore));
      table.append(el("tr", "", ...cells.map(n => el("td", "", n ?? "—"))));
    });
    const explanation = hybrid ? "考点覆盖按正文匹配的考点权重计算，较少见的考点权重更高。" : "";
    detail.append(el("div", "table-wrap", table), el("small", "", explanation + "横线表示该项无数据。分值仅用于排序。"));
  }
  return detail;
}

function showResult(entry, output) {
  const back = btn("text", "返回提问", () => navigate("ask"), "arrow-left");
  const change = btn("secondary", "编辑问题", () => edit(entry), "pencil");
  const editor = el("div", "question-head", el("div", "row between", back, change), el("h1", "", entry.query));
  const column = el("div", "stack");
  const side = el("div", "stack");
  if (!entry.search) {
    const answer = panel(title(output.mode === "insufficient" ? "circle-alert" : "sparkles", modes[output.mode]),
      rich(output.answer, output.sources, showSource));
    answer.classList.add("answer");
    answer.firstChild.append(btn("text", "复制答案", async () => {
      try { await navigator.clipboard.writeText(output.answer); toast("已复制答案"); }
      catch { toast("无法访问剪贴板，请手动选择文本。"); }
    }, "copy"));
    column.append(answer);
  }
  const evidence = panel(title("layers", `检索来源（${output.sources.length}）`));
  if (output.sources.length) evidence.append(...output.sources.map((d, i) => sourceRow(d, i)));
  else evidence.append(el("p", "hint", entry.year ? "没有符合条件的来源。请核对题号与筛选年份。" : "没有匹配的资料，请补充协议名或题干。"));
  evidence.append(showTrace(output, entry));
  column.append(evidence);
  side.append(panel(title("activity", "本次查询"), facts([
    ["检索方式", output.query_info.exam_id ? "精确题号" : names[entry.strategy]],
    ["年份范围", entry.year ? entry.year + " 年" : "全部年份"],
    ["重排", output.query_info.rerank_status === "applied" ? (providers[health.rerank_provider] || "本地模型")
      : output.query_info.rerank_status === "fallback" ? "重排失败，已用融合排序" : null],
    ["生成", output.generation_status === "applied" ? providers[health.llm_provider]
      : output.generation_status === "fallback" ? "模型结果不可用，已回退" : null],
    ["检索耗时", duration(output.retrieval_ms)],
    ["总耗时", duration(output.elapsed_ms)],
  ])));
  if (output.frequency.length) {
    const rows = output.frequency;
    side.append(panel(title("chart-column", "关联考点"), el("p", "hint", `${rows[0].start_year}–${rows[0].end_year} 年真题频次`), bars(rows)));
  } else if (exams()) {
    side.append(panel(title("chart-column", "关联考点"), el("p", "hint", "本次没有可统计的真题考点。")));
  }
  if (entry.search) side.append(btn("primary", "生成解析", () => {
    setQuery({...entry, search: false});
    navigate("ask");
    $("ask-form").requestSubmit();
  }, "sparkles"));
  $("results").replaceChildren(editor, el("div", "columns", column, side));
}

function guide() {
  const items = [
    ["按题号定位", exams() ? "输入 2024_38 或 2024 年第 38 题。选定年份后，也可以只输入题号，例如 38。" : "演示库使用原创考点。导入真题后可按年份、题号直接定位。"],
    ["检索与问答", "混合检索汇总关键词和向量结果。切换到仅检索，可直接核对排名和来源，最多展示三条。按 Ctrl 或 ⌘ 加 Enter 提交。"],
    ["计算题", "请给出必要的数值与单位。例如 TCP 接收窗口 8 KB，拥塞窗口 6 KB，在途 2 KB，还能发送多少？"],
    ["证据与复习", "点击答案中的编号核对资料。题库中的选择题支持先选答案再看解析，书签可保存题目。"],
    ["本地记录", "本浏览器保留最近 20 条问题和筛选条件。刷新后点击记录可重新提交。答案不写入浏览器存储。"],
  ];
  showDialog("使用指南", el("div", "guide", ...items.map(([k, v]) => el("section", "", el("h3", "", k), el("p", "", v)))));
}

function bind() {
  for (const item of document.querySelectorAll("[data-icon]")) item.replaceWith(icon(item.dataset.icon));
  setTheme(document.documentElement.dataset.theme === "dark");
  $("theme").onclick = () => {
    setTheme(document.documentElement.dataset.theme !== "dark");
    try { localStorage.setItem("netrag.theme", document.documentElement.dataset.theme); } catch { /* session only */ }
  };
  $("guide").onclick = guide;
  $("close").onclick = () => $("dialog").close();
  $("dialog").addEventListener("click", e => {
    if (e.target === $("dialog")) $("dialog").close();
  });
  sidebar(!small.matches);
  small.addEventListener("change", () => sidebar(!small.matches));
  $("toggle").onclick = () => sidebar($("sidebar").inert);
  $("hide-menu").onclick = () => { sidebar(false); $("toggle").focus(); };
  $("scrim").onclick = () => sidebar(false);
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && !$("dialog").open && small.matches) { sidebar(false); $("toggle").focus(); }
  });
  $("sidebar").addEventListener("click", e => {
    if (small.matches && e.target.closest("a,button")) sidebar(false);
  });
  $("new").onclick = () => { stop(); edit(); };
  $("clear").onclick = () => {
    const cancel = btn("secondary", "取消", () => $("dialog").close());
    const confirm = btn("primary", "清空记录", () => {
      recent = [];
      saveLocal("recent", []);
      answers.clear();
      showRecent();
      $("dialog").close();
      edit();
    });
    showDialog("清空最近提问", el("div", "guide", el("p", "", "将删除当前资料库在此浏览器中的提问记录，收藏会保留。"), el("div", "row end", cancel, confirm)));
  };
  $("info").onclick = () => showDialog("知识库与服务", facts([
    ["版本", "NetRAG 408 · " + health.version],
    ["真题", exams() ? `${health.exam_count} 道 · ${health.years.length} 年` : "未导入"],
    ["原创考点", `${health.concept_count} 张`],
    ["分词", health.tokenizer], ["向量模型", health.dense_backend === "lexical-concept-cosine" ? "本地考点词向量" : health.dense_backend],
    ["向量索引", health.vector_index],
    ["重排", providers[health.rerank_provider] || (health.reranker === "rrf-topic-affinity" ? "章节与考点加权" : health.reranker)],
    ["生成方式", health.llm_configured ? providers[health.llm_provider] + " · 公式计算 · 资料抽取" : "公式计算 · 资料抽取"],
    ["API 配置", health.rerank_provider || health.llm_provider
      ? "已配置的服务会收到问题和相关资料片段，实际使用情况见「本次查询」。"
      : "可在项目根目录 .env 填入硅基流动或百炼通用密钥，重启后生效。"],
  ]));
  $("cancel").onclick = () => { stop(); $("question").focus(); };
  $("only-search").onchange = submitLabel;
  $("shuffle").onclick = () => { exampleGroup = 1 - exampleGroup; showExamples(); };
  $("ask-form").onsubmit = submit;
  $("question").onkeydown = e => {
    if (!e.isComposing && (e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      $("ask-form").requestSubmit();
    }
  };
  for (const id of filters) $(id).oninput = () => {
    if (id === "lib-year" && $(id).value) { $("kind").value = "exam"; recentOnly = false; }
    if (id === "kind" && $(id).value === "concept") { $("lib-year").value = ""; recentOnly = false; }
    currentPage = 1;
    renderLibrary();
  };
  $("reset").onclick = () => { resetFilters(); renderLibrary(); };
  window.addEventListener("hashchange", route);
}

async function init() {
  try {
    const [status, index, stats] = await Promise.all([api("health"), api("catalog"), api("frequency")]);
    health = status;
    frequency = stats.tags;
    chapters = [...new Set(index.items.sort((a, b) => a.chapter_number - b.chapter_number).map(d => d.chapter))];
    catalog = index.items.sort((a, b) => (b.year || 0) - (a.year || 0) || a.number - b.number);
    recent = readLocal("recent").filter(r => r && typeof r.query === "string" && typeof r.id === "string" && Object.hasOwn(names, r.strategy));
    saved = new Set(readLocal("saved").filter(id => catalog.some(d => d.id === id)));
    bind();
    refreshCount();
    for (const name of chapters) $("chapter").add(new Option(name, name));
    for (const id of ["year-filter", "lib-year"]) {
      for (const y of [...health.years].reverse()) $(id).add(new Option(y + " 年", y));
    }
    $("year-box").hidden = $("kind").hidden = $("lib-year").hidden = !exams();
    $("db-name").textContent = bases[health.knowledge_base] || "知识库";
    $("db-count").textContent = exams() ? `${health.years.length} 年 · ${health.exam_count} 题` : `${health.concept_count} 张原创考点卡`;
    $("service").classList.add("ready");
    $("service").textContent = "服务在线";
    showHome();
    route();
  } catch (err) {
    $("service").textContent = "连接失败";
    $("load-error").hidden = false;
    $("load-error").replaceChildren("知识库加载失败，请确认本地服务已启动。", btn("text", "重新加载", () => location.reload()));
    console.error(err);
  }
}

init();
