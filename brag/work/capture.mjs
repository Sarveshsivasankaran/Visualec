import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const WORK_DIR = path.resolve(import.meta.dirname);
const HTML_URL = pathToFileURL(path.join(WORK_DIR, "video.html")).href;
const MODE = process.argv.includes("--frames") ? "frames" : "stills";
const ONLY_ARG = process.argv.find((a) => a.startsWith("--only="));
const ONLY = ONLY_ARG ? new Set(ONLY_ARG.slice("--only=".length).split(",")) : null;
const WORKERS = MODE === "frames" ? 3 : 1;

const WIDTH = 1920;
const HEIGHT = 1080;
const FPS = 30;
const DURATION = 20.0;
const TOTAL_FRAMES = Math.round(DURATION * FPS); // 600 exact

const BROWSER_CANDIDATES = [
  path.join(process.env.LOCALAPPDATA || "", "ms-playwright", "chromium_headless_shell-1255", "chrome-headless-shell-win64", "chrome-headless-shell.exe"),
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
];
const BROWSER_EXE = BROWSER_CANDIDATES.find((p) => fs.existsSync(p));
if (!BROWSER_EXE) throw new Error("No headless Chromium/Chrome executable found.");

async function waitForEndpoint(port, timeoutMs = 15000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/json/version`);
      if (res.ok) return await res.json();
    } catch {}
    await new Promise((r) => setTimeout(r, 120));
  }
  throw new Error(`Timed out waiting for Chrome DevTools endpoint on port ${port}`);
}

class CDP {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.id = 0;
    this.pending = new Map();
    this.openPromise = new Promise((resolve, reject) => {
      this.ws.addEventListener("open", resolve, { once: true });
      this.ws.addEventListener("error", reject, { once: true });
    });
    this.ws.addEventListener("message", (evt) => {
      const msg = JSON.parse(evt.data);
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(msg.error.message || JSON.stringify(msg.error)));
        else resolve(msg.result);
      }
    });
  }
  async send(method, params = {}) {
    await this.openPromise;
    const id = ++this.id;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  close() {
    this.ws.close();
  }
}

async function openReadyPage(port) {
  const proc = spawn(
    BROWSER_EXE,
    [
      `--remote-debugging-port=${port}`,
      "--headless=new",
      "--disable-gpu-sandbox",
      "--no-sandbox",
      "--disable-dev-shm-usage",
      "--disable-background-timer-throttling",
      "--allow-file-access-from-files",
      "--hide-scrollbars",
      `--window-size=${WIDTH},${HEIGHT}`,
      "about:blank",
    ],
    { stdio: ["ignore", "ignore", "pipe"] }
  );
  await waitForEndpoint(port);
  const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  const pageTarget = targets.find((t) => t.type === "page") || targets[0];
  const cdp = new CDP(pageTarget.webSocketDebuggerUrl);
  await cdp.send("Page.enable");
  await cdp.send("Runtime.enable");
  await cdp.send("Emulation.setDeviceMetricsOverride", {
    width: WIDTH,
    height: HEIGHT,
    deviceScaleFactor: 1,
    mobile: false,
  });
  await cdp.send("Page.navigate", { url: HTML_URL });
  await new Promise((r) => setTimeout(r, 700));
  const info = await cdp.send("Runtime.evaluate", {
    expression: `(async () => {
      if (document.readyState !== 'complete') {
        await new Promise(res => window.addEventListener('load', res, { once: true }));
      }
      await document.fonts.ready;
      const imgs = [...document.images];
      await Promise.all(imgs.map(img => img.complete ? img.decode().catch(() => {}) : new Promise(res => { img.onload = () => img.decode().catch(() => {}).finally(res); img.onerror = res; })));
      const loaded = [...document.fonts].filter(f => f.status === 'loaded').map(f => f.family + ':' + f.weight);
      return JSON.stringify({ fonts: [...new Set(loaded)], imgs: imgs.length });
    })()`,
    awaitPromise: true,
    returnByValue: true,
  });
  return { proc, cdp, info: info.result?.value || "{}" };
}

async function run() {
  if (MODE === "stills") {
    const outDir = path.join(WORK_DIR, "stills");
    fs.mkdirSync(outDir, { recursive: true });
    const { proc, cdp, info } = await openReadyPage(9310 + Math.floor(Math.random() * 200));
    console.log("Browser:", BROWSER_EXE);
    console.log("Ready:", info);
    const times = [
      ["s1_settled", 1.50],
      ["s1_exit", 2.96],
      ["s2_enter", 3.05],
      ["s2_settled", 5.20],
      ["s2_exit", 6.46],
      ["s3_enter", 6.55],
      ["s3_mid", 8.20],
      ["s3_settled", 10.10],
      ["s3_exit", 10.96],
      ["s4_enter", 11.05],
      ["s4_drag", 12.15],
      ["s4_save", 13.02],
      ["s4_settled", 13.80],
      ["s4_exit", 14.46],
      ["s5_enter", 14.55],
      ["s5_mid", 16.20],
      ["s5_settled", 17.05],
      ["s5_exit", 17.46],
      ["s6_enter", 17.55],
      ["s6_settled", 19.00],
    ].filter(([name]) => !ONLY || ONLY.has(name));

    try {
      for (const [name, t] of times) {
        await cdp.send("Runtime.evaluate", {
          expression: `window.setTime(${t}); new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));`,
          awaitPromise: true,
        });
        const shot = await cdp.send("Page.captureScreenshot", { format: "png", fromSurface: true });
        fs.writeFileSync(path.join(outDir, `${name}.png`), Buffer.from(shot.data, "base64"));
      }
      console.log(`Captured ${times.length} stills to ${outDir}`);
    } finally {
      cdp.close();
      proc.kill();
    }
    return;
  }

  // Parallel sharded full-frame render
  const outDir = path.join(WORK_DIR, "frames");
  fs.mkdirSync(outDir, { recursive: true });
  const t0 = Date.now();
  let completed = 0;
  const chunk = Math.ceil(TOTAL_FRAMES / WORKERS);

  await Promise.all(
    Array.from({ length: WORKERS }, async (_, wIdx) => {
      const start = wIdx * chunk;
      const end = Math.min(TOTAL_FRAMES, start + chunk);
      const port = 9400 + wIdx * 23 + Math.floor(Math.random() * 10);
      const { proc, cdp, info } = await openReadyPage(port);
      if (wIdx === 0) console.log(`Launched ${WORKERS} workers (${info})`);
      try {
        for (let i = start; i < end; i++) {
          const t = i / FPS;
          await cdp.send("Runtime.evaluate", {
            expression: `window.setTime(${t.toFixed(6)}); new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));`,
            awaitPromise: true,
          });
          const shot = await cdp.send("Page.captureScreenshot", { format: "png", fromSurface: true });
          fs.writeFileSync(path.join(outDir, `${String(i).padStart(4, "0")}.png`), Buffer.from(shot.data, "base64"));
          completed++;
          if (completed % 60 === 0 || completed === TOTAL_FRAMES) {
            console.log(`Progress ${completed}/${TOTAL_FRAMES} (${((Date.now() - t0) / 1000).toFixed(1)}s elapsed)`);
          }
        }
      } finally {
        cdp.close();
        proc.kill();
      }
    })
  );
  console.log(`All ${TOTAL_FRAMES} frames complete in ${((Date.now() - t0) / 1000).toFixed(1)}s`);
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
