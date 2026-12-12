export const $ = id => document.getElementById(id);

export function el(tag, css, ...children) {
  const n = document.createElement(tag);
  if (css) n.className = css;
  n.append(...children.filter(child => child != null));
  return n;
}

export function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(ns, "use");
  use.setAttribute("href", `/static/icons.svg#${name}`);
  svg.append(use);
  return svg;
}

export function btn(css, label, action, glyph) {
  const b = el("button", css, glyph && icon(glyph), label);
  b.type = "button";
  b.addEventListener("click", action);
  return b;
}

export function iconBtn(label, action, glyph) {
  const b = btn("icon", null, action, glyph);
  b.title = label;
  b.setAttribute("aria-label", label);
  return b;
}

export async function api(path, options) {
  const response = await fetch("/api/" + path, options);
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail;
    if (typeof detail === "string") throw new Error(detail);
    throw new Error(response.status === 422 ? "请检查问题和检索设置。" : "请求失败，请稍后重试。");
  }
  return response.json();
}

let toastTimer;
export function toast(msg) {
  clearTimeout(toastTimer);
  $("toast").textContent = msg;
  $("toast").hidden = false;
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 2400);
}

export function showDialog(title, content, drawer = false) {
  const d = $("dialog");
  d.classList.toggle("drawer", drawer);
  $("dialog-title").replaceChildren(title);
  $("dialog-body").replaceChildren(content);
  $("dialog-body").scrollTop = 0;
  if (!d.open) d.showModal();
}

export function facts(rows) {
  const list = el("dl");
  for (const [key, value] of rows) {
    if (value !== undefined && value !== null && value !== "") list.append(el("dt", "", key), el("dd", "", value));
  }
  return list;
}

export function duration(ms) {
  return ms < 1000 ? `${Math.max(0, ms).toFixed(1)} ms` : `${(ms / 1000).toFixed(2)} 秒`;
}

export function labelOf(d) {
  return d.kind === "exam" ? `${d.year} 年第 ${d.number} 题` : "原创考点";
}

// Load the local typesetter only for sources that contain math. Use native
// MathML, so the entire interface works offline without fetching web fonts.
let mathLoader;
function formula(code, displayMode) {
  const span = el("span", displayMode ? "math display" : "math", code);
  if (!mathLoader) {
    mathLoader = new Promise(resolve => {
      const script = document.createElement("script");
      script.src = "/static/vendor/katex.min.js";
      script.onload = () => resolve(window.katex);
      script.onerror = () => resolve(null);
      document.head.append(script);
    });
  }
  mathLoader.then(katex => {
    if (!katex) return;
    try {
      katex.render(code, span, {output: "mathml", displayMode, trust: false, maxSize: 8, maxExpand: 300, strict: "ignore"});
    } catch {
      span.textContent = code;
    }
  });
  return span;
}

function inline(parent, text, refs, open) {
  const tokens = /\*\*(.+?)\*\*|`([^`]+)`|!\[([^\]]*)\]\((https:\/\/[^\s)]+)\)|\[([a-zA-Z0-9_-]+)\]|【([a-zA-Z0-9_-]+)】|\\\((.+?)\\\)|\$([^$]+)\$/g;
  let start = 0;
  for (const m of text.matchAll(tokens)) {
    parent.append(text.slice(start, m.index));
    const ref = m[5] || m[6];
    const index = refs.findIndex(d => d.id === ref);
    if (m[1]) {
      const strong = el("strong");
      inline(strong, m[1], refs, open);
      parent.append(strong);
    } else if (m[2]) {
      parent.append(el("code", "", m[2]));
    } else if (m[4]) {
      const link = el("a", "external", m[3] || "查看题图", icon("external-link"));
      link.href = m[4];
      link.rel = "noopener noreferrer";
      link.target = "_blank";
      parent.append(link);
    } else if (index >= 0) {
      const b = btn("citation", `[${index + 1}] ${labelOf(refs[index])}`, () => open(refs[index]));
      b.title = ref;
      parent.append(b);
    } else if (m[7] || m[8]) {
      parent.append(formula(m[7] || m[8], false));
    } else parent.append(m[0]);
    start = m.index + m[0].length;
  }
  parent.append(text.slice(start));
}

// Copy only table structure and text, never HTML or event attributes.
function questionTable(text) {
  const table = el("table");
  for (const row of text.matchAll(/<tr\b[^>]*>([\s\S]*?)<\/tr>/gi)) {
    const tr = el("tr");
    for (const c of row[1].matchAll(/<t[dh]\b[^>]*>([\s\S]*?)<\/t[dh]>/gi)) {
      const td = el(table.rows.length ? "td" : "th");
      inline(td, c[1].replace(/<[^>]+>/g, ""), []);
      tr.append(td);
    }
    table.append(tr);
  }
  return el("div", "table-wrap", table);
}

export function rich(text, refs = [], open) {
  const root = el("div", "prose");
  for (const part of text.split(/(<table\b[^>]*>[\s\S]*?<\/table>|\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\])/gi)) {
    if (/^<table/i.test(part)) {
      root.append(questionTable(part));
      continue;
    }
    if (part.startsWith("$$") || part.startsWith("\\[")) {
      root.append(formula(part.slice(2, -2).trim(), true));
      continue;
    }
    for (let line of part.split(/\r?\n/)) {
      line = line.trim();
      if (!line) continue;
      const step = /^\*\*(\d+)\.\s*(.+?)\*\*/.exec(line);
      const heading = /^#+\s+|^[一二三四五六七八九十]+、/.test(line);
      const p = el(heading ? "h3" : "p", step ? "step" : "");
      if (step) {
        p.append(el("span", "step-index", step[1]), el("strong", "", step[2]));
        line = line.slice(step[0].length);
      }
      inline(p, line.replace(/^#+\s*/, "").replace(/^[-*]\s+/, "• "), refs, open);
      root.append(p);
    }
  }
  return root;
}
