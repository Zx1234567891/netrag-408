// Run against an already started NetRAG server. No paid API or test data is required.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const path = require("node:path");
const base = process.env.NETRAG_TEST_URL || "http://127.0.0.1:8000";
const output = process.env.NETRAG_SCREENSHOTS;
const errors = [];

async function run() {
  const browser = await chromium.launch({channel: process.env.BROWSER_CHANNEL || undefined});
  try {
    const p = await browser.newPage({viewport: {width: 1440, height: 900}, reducedMotion: "reduce"});
    p.setDefaultTimeout(14000);
    p.on("pageerror", error => errors.push(error.message));
    p.on("console", msg => { if (msg.type() === "error") errors.push(msg.text()); });
    const shot = async name => {
      await p.waitForTimeout(150);
      if (output) await p.screenshot({path: path.join(output, name + ".png")});
    };
    const nav = async name => {
      if (p.viewportSize().width <= 800) await p.click("#toggle");
      await p.click(`nav a[href="#${name}"]`);
      await p.waitForSelector(`nav a[href="#${name}"][aria-current]`, {state: "attached"});
    };
    const checkWidth = async () => assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
      `横向溢出 ${p.url()} ${p.viewportSize().width}`);
    const answer = async (query, token) => {
      await p.fill("#question", query);
      await p.press("#question", "Control+Enter");
      await p.waitForSelector("#results:visible .answer");
      const text = await p.innerText(".answer");
      assert(text.includes(token), text.slice(0, 250));
    };
    await p.goto(base);
    await p.waitForSelector("#examples .example");
    const health = await (await p.request.get(base + "/api/health")).json();
    const live = health.mode === "exam";
    await shot(live ? "live" : "demo");
    await p.click("#guide");
    await p.keyboard.press("Escape");
    assert.equal(await p.evaluate(() => document.activeElement.id), "guide");
    await p.fill("#question", "  ");
    await p.click("#submit-button");
    await p.waitForSelector("#form-error:visible");
    await answer("192.168.10.77/26 的网络地址和广播地址是多少？", "192.168.10.127");
    await shot(live ? "solution" : "demo-solution");
    await p.click(".trace summary");
    assert(await p.isVisible(".trace table"));
    assert((await p.innerText(".trace table")).includes("考点覆盖"));
    assert((await p.innerText(".trace table")).includes("排序分"));
    await p.click("#new");
    await p.selectOption("#strategy", "bm25");
    await p.check("#only-search");
    await p.fill("#question", "TCP 三次握手");
    await p.click("#submit-button");
    await p.waitForSelector("#results:visible .source");
    assert.equal(await p.locator("#results .answer").count(), 0);
    await p.click("#results .stack:last-child .primary");
    await p.waitForSelector("#results:visible .answer");
    await p.click("#new");
    if (live) {
      await answer("2024 年第 38 题怎么解？", "60.04");
      await p.locator(".citation").first().click();
      assert((await p.innerText("#dialog-body")).includes("2024_38"));
      await p.click("#dialog-body [data-bookmark]");
      await p.click("#close");
      await nav("saved");
      assert.equal(await p.locator("#records .source").count(), 1);
      await p.reload();
      await p.click("#records .source-open");
      assert(!await p.isVisible(".solution"));
      await p.click("[data-key=D]");
      assert((await p.innerText(".solution")).includes("回答正确"));
      await p.keyboard.press("Escape");
      await p.click("#new");
      await p.selectOption("#year-filter", "2025");
      await answer("2024_38", "不一致");
      await p.click("#new");
      await answer("2024_33", "未附题图");
      await p.click("#new");
      await p.locator(".example").nth(1).click();
      await p.waitForSelector("#results:visible .citation");
      await shot("ipv6");
      await p.click("#new");
      await p.locator(".bar-row").first().click();
      await p.waitForSelector("#lib-meta .chip");
      assert.equal(await p.locator("#lib-meta .chip").count(), 2);
      await p.click("#reset");
      await p.fill("#find", "2015_38");
      await p.click("#records .source-open");
      await p.waitForSelector("#dialog-body table");
      await p.click("#close");
      await p.fill("#find", "2026_34");
      await p.click("#records .source-open");
      await p.waitForSelector("#dialog-body math");
      await p.click("#close");
    }
    await p.click("#new");
    await p.click("#clear");
    await p.click("#dialog .primary");
    assert.equal(await p.locator(".past").count(), 0);
    for (const [width, height] of [[320,740],[375,812],[768,1024],[844,390],[1024,768],[1440,900]]) {
      await p.setViewportSize({width, height});
      for (const name of ["ask","topics","library","saved"]) {
        await nav(name);
        await checkWidth();
        if (width === 375 && name === "ask") await shot("mobile-" + health.mode);
      }
    }
    await nav("library");
    await p.fill("#find", "不存在的考点zzz");
    await p.waitForSelector(".empty");
    await p.click("#reset");
    await p.click("#pagination button:last-child");
    assert((await p.innerText("#pagination")).includes("2 /"));
    await p.click("#theme");
    await nav("topics");
    await shot("topics-" + health.mode);
    await p.reload();
    await p.waitForSelector("html[data-theme=dark] #topics:visible");
    assert.deepEqual(errors, []);
    console.log(health.mode, "desktop/mobile checks passed");
  } finally {
    await browser.close();
  }
}
run().catch(err => { console.error(err); process.exitCode = 1; });
