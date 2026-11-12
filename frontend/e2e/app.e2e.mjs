// End-to-end checks against a running app: frontend (npm run dev) + backend
// with the real index and an LLM. Uses the installed Chrome or Edge.
//
//   E2E_BASE=http://localhost:3000/ node e2e/app.e2e.mjs
//
// One RAG answer per role is generated, so expect a few minutes with Ollama.
import { chromium } from "playwright";

const BASE = process.env.E2E_BASE ?? "http://localhost:3000/";
const OUT = process.env.E2E_SCREENSHOTS ?? "";
const results = [];
const check = (name, ok, extra = "") => {
  results.push({ name, ok });
  console.log(`${ok ? "PASS" : "FAIL"} ${name}${extra ? " — " + extra : ""}`);
};
const shot = async (target, name) => OUT && target.screenshot({ path: `${OUT}/${name}.png` });

async function launch() {
  for (const channel of ["chrome", "msedge"]) {
    try {
      return await chromium.launch({ channel });
    } catch {}
  }
  throw new Error("Chrome or Edge is required");
}

const browser = await launch();
try {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const p = await ctx.newPage();
  await p.goto(BASE, { waitUntil: "load", timeout: 120000 });
  await p.waitForTimeout(2500);
  const ta = p.locator("textarea");

  // 1. Role picker before the first question
  check("role switch has 3 options", (await p.getByRole("radio").count()) === 3);
  await p.getByRole("radio", { name: /Doanh nghiệp/ }).click();
  check("employer suggestions shown", await p.getByText("Doanh nghiệp có 15 lao động").isVisible());
  await p.getByRole("radio", { name: /Người lao động/ }).click();
  check("worker suggestions shown", await p.getByText("Công ty nợ lương 2 tháng").first().isVisible());

  // 2. Table of contents and article view
  await p.getByRole("button", { name: "Mục lục", exact: true }).click();
  await p.getByText(/Chương I · /i).first().waitFor({ timeout: 30000 });
  check("TOC lists 17 chapters", (await p.getByText(/^Chương [IVXL]+ · /i).count()) === 17);
  const search = p.getByLabel("Tìm Điều");
  check("search box focused on open", await search.evaluate((el) => el === document.activeElement));
  await search.fill("76");
  check("missing article noted", await p.getByText(/Điều 76 không có trong bản văn bản/).isVisible());
  await search.fill("thử việc");
  check("keyword search finds Điều 25", await p.getByRole("button", { name: /Điều 25 / }).first().isVisible());
  await search.fill("");
  await p.getByRole("button", { name: "Doanh nghiệp", exact: true }).click();
  const has = async (n) => (await p.getByRole("button", { name: new RegExp(`^Điều ${n} `) }).count()) > 0;
  check("employer filter keeps 36, drops 35", (await has(36)) && !(await has(35)));
  await p.getByRole("button", { name: "Tất cả", exact: true }).click();
  await p.getByRole("button", { name: /^Điều 35 / }).click();
  await p.getByRole("heading", { name: /^Điều 35\./ }).waitFor({ timeout: 15000 });
  const art = await p.locator("aside[role=dialog]").innerText();
  check("article 35 has its notice periods", /45 ngày/.test(art) && /30 ngày/.test(art));
  await shot(p, "toc-article");
  await p.keyboard.press("Escape");
  check("Escape closes the drawer", (await p.locator("aside[role=dialog]").getAttribute("aria-hidden")) === "true");

  // 3. Article lookup without the LLM, typed with and without diacritics
  let t0 = Date.now();
  await ta.fill("Điều 139 nói gì?");
  await ta.press("Enter");
  await p.getByText("Toàn văn · không qua AI").last().waitFor({ timeout: 30000 });
  check("article lookup answered without LLM", Date.now() - t0 < 15000, `${Date.now() - t0} ms`);
  await ta.fill("dieu 46 noi gi");
  await ta.press("Enter");
  await p.getByText(/Điều 46\. Trợ cấp thôi việc/).last().waitFor({ timeout: 30000 });
  check("unaccented lookup returns the article", true);

  // 4. RAG answer as a worker: help card and source card
  t0 = Date.now();
  await ta.fill("Công ty nợ lương tôi 2 tháng, tôi có được nghỉ việc ngay mà không cần báo trước không?");
  await ta.press("Enter");
  const help = p.getByRole("region", { name: "Nếu quyền lợi của bạn bị vi phạm" });
  await help.waitFor({ timeout: 400000 });
  const answer = await p.locator(".prose-answer").last().innerText();
  check("RAG answer as worker", answer.length > 50, `${Math.round((Date.now() - t0) / 1000)} s`);
  check("help card lists mediation and time limits", /hòa giải viên/.test(await help.innerText()) && /06 tháng/.test(await help.innerText()));
  await shot(help, "guide-worker");
  await help.getByRole("button", { name: "Điều 190" }).click();
  await p.getByRole("heading", { name: /^Điều 190\./ }).waitFor({ timeout: 15000 });
  check("help card opens Điều 190", true);
  await p.keyboard.press("Escape");
  const srcBtn = p.getByRole("button", { name: /Xem toàn văn Điều \d+/ }).first();
  const srcText = await srcBtn.innerText();
  await srcBtn.click();
  await p.getByRole("heading", { name: new RegExp(`^Điều ${srcText.match(/\d+/)[0]}\\.`) }).waitFor({ timeout: 15000 });
  check("source card opens its article", true, srcText.trim());
  await p.keyboard.press("Escape");

  // 5. One role per conversation
  await p.reload({ waitUntil: "load" });
  await p.waitForTimeout(2500);
  check("role locked after reload",
    (await p.getByTestId("role-locked").innerText()) === "Người lao động" && (await p.getByRole("radio").count()) === 0);
  await p.getByRole("button", { name: "Cuộc hỏi đáp mới" }).first().click();
  await p.waitForTimeout(500);
  check("new conversation offers the role picker", (await p.getByRole("radio").count()) === 3);
  await p.getByRole("radio", { name: /Doanh nghiệp/ }).click();
  const req = p.waitForRequest((r) => r.url().includes("/chat") && r.method() === "POST");
  await ta.fill("Công ty chúng tôi có 15 lao động, có phải đăng ký nội quy lao động không?");
  await ta.press("Enter");
  const body = JSON.parse((await req).postData() || "{}");
  check("employer request sends audience=employer", body.audience === "employer");
  const rules = p.getByRole("region", { name: "Nội quy lao động: nội dung bắt buộc và đăng ký" });
  await rules.waitFor({ timeout: 400000 });
  check("employer answer shows the internal-rules checklist", /chưa có trong kho tài liệu/.test(await rules.innerText()));
  await shot(rules, "guide-employer");
  check("employer conversation locked", (await p.getByTestId("role-locked").innerText()) === "Doanh nghiệp / HR");
  p.once("dialog", (d) => d.accept());
  await p.getByRole("button", { name: "Xóa", exact: true }).click();
  await p.waitForTimeout(500);
  check("clearing messages keeps the role locked", (await p.getByRole("radio").count()) === 0);
  await p.getByText(/· Người lao động$/).first().click();
  await p.waitForTimeout(500);
  check("switching back restores the worker role", (await p.getByTestId("role-locked").innerText()) === "Người lao động");

  // 6. Mobile
  const m = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  await m.goto(BASE, { waitUntil: "load" });
  await m.waitForTimeout(2500);
  await m.getByLabel("Mục lục Bộ luật", { exact: true }).click();
  await m.getByText(/Chương I · /i).first().waitFor({ timeout: 30000 });
  const box = await m.locator("aside[role=dialog]").boundingBox();
  check("mobile drawer is full width", Math.round(box.width) === 390, `${box.width}px`);
  check("mobile has no horizontal scroll",
    !(await m.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)));
} catch (e) {
  check("run completed", false, e.message.split("\n")[0]);
} finally {
  await browser.close();
}
const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} passed`);
process.exit(failed.length ? 1 : 0);
