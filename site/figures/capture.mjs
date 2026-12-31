/**
 * Takes the README's pictures of the site's charts, which GitHub cannot draw itself.
 *
 *     npm run build && npx serve out -l 8124      # in another terminal
 *     node figures/capture.mjs http://localhost:8124/docs/results/ speed drain
 *
 * Needs Chrome, at CHROME or where macOS has it.
 */
import { spawn } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const IMAGES = join(dirname(fileURLToPath(import.meta.url)), "..", "..", "docs", "img");
const CHROME = process.env.CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const [address, ...names] = process.argv.slice(2);
const PORT = 9377;
const [TRIES, PAUSE, SETTLE] = [60, 250, 4000];
const VIEW = { width: 1360, height: 4600, deviceScaleFactor: 2, mobile: false };
const rest = (ms) => new Promise((done) => setTimeout(done, ms));

async function pageOf() {
  for (let turn = 0; turn < TRIES; turn += 1) {
    await rest(PAUSE);
    const pages = await fetch(`http://127.0.0.1:${PORT}/json`).then((answer) => answer.json()).catch(() => []);
    const found = pages.find(({ type }) => type === "page");
    if (found) return found.webSocketDebuggerUrl;
  }
  throw new Error("Chrome does not answer");
}

async function connect(url) {
  const socket = new WebSocket(url);
  await new Promise((open) => socket.addEventListener("open", open));
  const waiting = new Map();
  socket.addEventListener("message", ({ data }) => {
    const { id, result } = JSON.parse(data);
    waiting.get(id)?.(result);
  });
  return (method, params = {}) =>
    new Promise((done) => {
      const id = waiting.size + 1;
      waiting.set(id, done);
      socket.send(JSON.stringify({ id, method, params }));
    });
}

/** Where the chart is, without the closed table below it. */
const boxOf = (name) => `(() => {
  const chart = document.getElementById("chart-${name}");
  if (!chart.querySelector("[data-drawn]")) return null;
  chart.querySelector("details").remove();
  const { x, y, width, height } = chart.getBoundingClientRect();
  return { x: x + scrollX, y: y + scrollY, width, height, scale: 1 };
})()`;

async function take(send, theme) {
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: theme }] });
  await send("Page.navigate", { url: address });
  await rest(SETTLE);
  for (const name of names) {
    const { result } = await send("Runtime.evaluate", { expression: boxOf(name), returnByValue: true });
    if (!result.value) throw new Error(`${name} is not drawn`);
    const { data } = await send("Page.captureScreenshot", { format: "png", clip: result.value, captureBeyondViewport: true });
    writeFileSync(join(IMAGES, `chart-${name}-${theme}.png`), Buffer.from(data, "base64"));
  }
}

const chrome = spawn(CHROME, ["--headless=new", "--enable-unsafe-webgpu", `--remote-debugging-port=${PORT}`, `--user-data-dir=${mkdtempSync(join(tmpdir(), "charts-"))}`, "about:blank"], { stdio: "ignore" });
try {
  const send = await connect(await pageOf());
  await send("Emulation.setDeviceMetricsOverride", VIEW);
  for (const theme of ["light", "dark"]) await take(send, theme);
} finally {
  chrome.kill();
}
process.exit(0);
