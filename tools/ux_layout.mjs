// Measure web pages in Chromium. Reads {base, cookie, pages, lang, shots} from standard input.
import { createRequire } from "node:module";
import { execSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import { readFileSync } from "node:fs";

const require = createRequire(`${execSync("npm root -g").toString().trim()}/`);
const { chromium } = require("playwright");
const job = JSON.parse(readFileSync(0, "utf8"));

// Runs in the page. Returns one line of text for each problem.
function problems({phone, panel}) {
  const root = panel || document;
  const found = [];
  const page = document.documentElement;
  const name = (item) => {
    const text = item.getAttribute("name") || item.innerText || item.value || item.id || "";
    return `${item.tagName.toLowerCase()} "${text.trim().slice(0, 40)}"`;
  };
  // Text ranges and element boxes include the invisible parts of ellipsized
  // titles and scrollable panes. Intersect them with the actual clipping area.
  const clip = (box, parent) => {
    let {left,right,top,bottom} = box;
    for (let node = parent; node && node !== document.body; node = node.parentElement) {
      const style = getComputedStyle(node);
      if (style.clipPath === "inset(50%)" || style.clip !== "auto" && node.classList.contains("sr-only")) return null;
      if (style.overflowX === "visible" && style.overflowY === "visible") continue;
      const bounds = node.getBoundingClientRect();
      if (style.overflowX !== "visible") {
        left = Math.max(left, bounds.left);
        right = Math.min(right, bounds.right);
      }
      if (style.overflowY !== "visible") {
        top = Math.max(top, bounds.top);
        bottom = Math.min(bottom, bounds.bottom);
      }
    }
    return right > left && bottom > top ? {left,right,top,bottom} : null;
  };
  const seen = (item) => {
    const box = item.getBoundingClientRect();
    const style = getComputedStyle(item);
    return box.width > 0 && box.height > 0 && style.visibility !== "hidden" &&
      !item.closest("details:not([open]) > :not(summary)");
  };
  if (page.scrollWidth > window.innerWidth + 1) {
    const wide = [...document.body.querySelectorAll("*")].filter((item) => seen(item) &&
      item.getBoundingClientRect().right > window.innerWidth + 1 &&
      ![...item.children].some((child) =>
        child.getBoundingClientRect().right > window.innerWidth + 1));
    found.push(`scrolls sideways by ${page.scrollWidth - window.innerWidth} px: ` +
      wide.slice(0, 3).map(name).join(", "));
  }
  const controls = [...root.querySelectorAll(
    "button, select, textarea, input:not([type=hidden]), summary, a[href]")].filter(seen);
  const boxes = controls.map(item => clip(item.getBoundingClientRect(), item.parentElement));
  controls.forEach((item, index) => {
    const box = boxes[index];
    if (!box) return;
    const link = item.tagName === "A" && getComputedStyle(item).display === "inline";
    const tick = ["checkbox", "radio"].includes(item.type);
    if (phone && !link) {
      const target = tick && item.closest("label") ? item.closest("label") : item;
      const size = target.getBoundingClientRect();
      if (size.height < 24 || size.width < 24) {
        found.push(`small target ${name(item)}: ${Math.round(size.width)} x ` +
          `${Math.round(size.height)}`);
      }
    }
    if (box.left < -1 && !item.closest("[class*=skip]")) found.push(`off the left: ${name(item)}`);
    for (let next = index + 1; next < controls.length; next++) {
      const other = boxes[next];
      if (!other) continue;
      const across = Math.min(box.right, other.right) - Math.max(box.left, other.left);
      const down = Math.min(box.bottom, other.bottom) - Math.max(box.top, other.top);
      if (across > 1 && down > 1 && !item.contains(controls[next]) &&
          !controls[next].contains(item)) {
        found.push(`${name(item)} overlaps ${name(controls[next])}`);
      }
    }
  });
  // Text such as a hint must not touch the control below it.
  const fields = controls.map((item, index) => [item, boxes[index]])
    .filter(([item,box]) => box && item.matches("select, textarea, button, input:not([type=checkbox])"));
  const texts = document.createTreeWalker(panel || document.body, NodeFilter.SHOW_TEXT);
  while (texts.nextNode()) {
    const text = texts.currentNode;
    if (!text.data.trim() || !seen(text.parentElement) ||
        text.parentElement.closest("button, select, textarea, option, summary, a")) continue;
    const range = document.createRange();
    range.selectNodeContents(text);
    for (const rect of range.getClientRects()) {
      const line = clip(rect, text.parentElement);
      if (!line) continue;
      for (const [item, box] of fields) {
        // A caption may sit on its own field, and a description may wrap below its button.
        const label = text.parentElement.closest("label");
        if (label && (label.contains(item) || label.htmlFor === item.id)) continue;
        if (item.tagName === "BUTTON" && item.parentElement === text.parentElement) continue;
        const across = Math.min(box.right, line.right) - Math.max(box.left, line.left);
        const down = Math.min(box.bottom, line.bottom) - Math.max(box.top, line.top);
        if (across > 1 && down > -1) {
          found.push(`text "${text.data.trim().slice(-40)}" touches ${name(item)}`);
          break;
        }
      }
    }
  }
  if (panel) {
    const bounds = panel.getBoundingClientRect();
    if (bounds.left < -1 || bounds.right > innerWidth+1) found.push("menu outside viewport");
  }
  return [...new Set(found)];
}

function focusShown() {
  const item = document.activeElement;
  if (!item || item === document.body) return "";
  const style = getComputedStyle(item);
  return style.outlineStyle !== "none" && parseFloat(style.outlineWidth) >= 1 ? "" :
    `no visible focus on ${item.tagName.toLowerCase()} ${item.name || item.innerText || ""}`;
}

const browser = await chromium.launch();
let bad = 0;
for (const width of [390, 1280]) {
  const context = await browser.newContext({
    viewport: { width, height: width === 390 ? 844 : 900 }, locale: job.lang || "en",
  });
  const host = new URL(job.base);
  await context.addCookies((job.cookies || []).map(([name, value]) =>
    ({ name, value, domain: host.hostname, path: "/" })));
  const page = await context.newPage();
  for (const path of job.pages) {
    const steps = path.split(" > ");
    await page.goto(job.base + steps[0]);
    for (const step of steps.slice(1)) {
      await Promise.all([page.waitForNavigation(), page.click(step)]);
    }
    const phone = width === 390;
    const found = await page.evaluate(problems, {phone});
    for (let tab = 0; tab < 12; tab++) {
      await page.keyboard.press("Tab");
      const problem = await page.evaluate(focusShown);
      if (problem) found.push(problem);
    }
    // A dropdown overlays its page by design. Check its contents separately
    // and close it before opening the next mutually exclusive menu.
    const menus = ".command-bar details, #catalog-menu > details";
    for (const menu of await page.locator(menus).elementHandles()) {
      if (!await menu.isVisible()) continue;
      const panel = await menu.evaluateHandle(item => {
        item.open = true;
        return item.querySelector(":scope > div");
      });
      for (const item of await page.evaluate(problems, {phone,panel})) {
        found.push(`menu: ${item}`);
      }
      await menu.evaluate(item => { item.open = false; });
      await panel.dispose();
    }
    await page.evaluate(menus => {
      document.activeElement.blur();
      document.querySelectorAll("details").forEach(item => { item.open = !item.matches(menus); });
      window.scrollTo(0, 0);
    }, menus);
    for (const item of await page.evaluate(problems, {phone})) {
      if (!found.includes(item)) found.push(`opened: ${item}`);
    }
    if (job.shots) {
      mkdirSync(job.shots, { recursive: true });
      const file = `${path.replace(/\W+/g, "_").slice(0, 60)}_${job.lang}_${width}.png`;
      await page.screenshot({ path: `${job.shots}/${file}`, fullPage: true });
    }
    for (const item of new Set(found)) {
      bad++;
      console.log(`${width} px ${path}: ${item}`);
    }
  }
  await context.close();
}
await browser.close();
console.log(`${job.pages.length} pages at 390 and 1280 px, ${bad} problems`);
process.exit(bad ? 1 : 0);
