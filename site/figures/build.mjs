/**
 * Draws two servers that share one machine's memory.
 *
 *     node figures/build.mjs
 *
 * writes lib/servers.json for the page, which moves the parts, and still
 * pictures of it for the README.
 */
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import * as k from "./kit/iso-kit.mjs";
import * as G from "./kit/lathe.mjs";
import { tubePieces, tubeSvg } from "./kit/tube.mjs";
import { CASE, CHIPS, server } from "./parts.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const SITE = join(HERE, "..");
const IMAGES = join(SITE, "..", "docs", "img");
const WIDTH = 960;
const HEIGHT = 560;
const APART = 236;
const GUEST = { x: 71, y: 41, w: 34, d: 28, r: 2, z: 21.6, h: 8 };
const PORT = { x: CASE.w - 32.5, y: CASE.d + 5, z: 8.5 };
const PLATE = { x: 30, y: CASE.d + 34, w: 74, d: 17, r: 2 };
const LABEL = "Two servers with their lids off, joined by one cable. Each has a processor, fans, drives and two memory modules of sixteen chips. The chips that hold pages of the machine are lit, and a small block marked VM sits on the processor of the server the machine runs on.";

const P = k.fitProjection(
  [...k.boxCorners({ x: 0, y: 0, w: APART + CASE.w, d: CASE.d + 52 }, 0, 34)], WIDTH, HEIGHT, { pad: 14, azimuth: 58, elevation: 42 },
);

function plate(x0, text) {
  const plan = { ...PLATE, x: PLATE.x + x0 };
  const words = k.faceTextSvg(k.topMatrix([plan.x + plan.w / 2, plan.y + 11.6], 2, P, "x"), text, { size: 8, tone: "hi", anchor: "middle" });
  return k.solidSvg(k.slabOf(plan, 0, 2, P, 5, 0.4), { tone: "mid" }) + k.lineSvg(k.planOutline(k.insetPlan(plan, 1.8), 2, P), { tone: "faint" }) + words;
}

/** The connection the two workers hold open, and one page on its way. */
function cable() {
  const [near, far] = [PORT.x, PORT.x + APART];
  const out = PORT.y + 16;
  const points = G.fillet([[near, PORT.y, PORT.z], [near, out, PORT.z], [near + 40, out, 2], [far - 40, out, 2], [far, out, PORT.z], [far, PORT.y, PORT.z]], 5);
  const pieces = tubePieces(points, 1.9, P, { maxLength: 400 });
  const path = k.pathOf(points.map((point) => k.iso(point, P)));
  return pieces.map((piece) => tubeSvg(piece)).join("") + `<path data-cable="" d="${path}"/>`;
}

function guest(x0, name) {
  const plan = { x: GUEST.x + x0, y: GUEST.y, w: GUEST.w, d: GUEST.d, r: GUEST.r };
  const top = GUEST.z + GUEST.h;
  const words = k.faceTextSvg(k.topMatrix([plan.x + plan.w / 2, plan.y + 18], top, P, "x"), "VM", { size: 12, tone: "hi", anchor: "middle" });
  const rim = k.lineSvg(k.planOutline(k.insetPlan(plan, 2), top, P), { tone: "mid" });
  return `<g data-guest="${name}">${k.solidSvg(k.slabOf(plan, GUEST.z, GUEST.h, P, 5, 0.6), { tone: "hi", lit: true })}${rim}${words}</g>`;
}

const halo = (x0) => `<path class="iso-halo" d="${k.haloOf({ x: x0, y: 0, w: CASE.w, d: CASE.d, r: 2 }, 0, 4, P)}"/>`;
const body = [halo(0), halo(APART), `<g data-server="one">${server(P, 0, "one")}</g>`, guest(0, "one"), `<g data-server="two">${server(P, APART, "two")}</g>`, guest(APART, "two"), plate(0, "SERVER ONE"), plate(APART, "SERVER TWO"), cable()].join("");

/** A still picture: which chips are lit, and where the machine runs. */
function still(theme, lit, runs) {
  const marks = lit.map((page) => `[data-page="${page}"]`).join(",");
  const hidden = ["one", "two"].filter((name) => !runs.includes(name)).map((name) => `[data-guest="${name}"]{display:none}`).join("");
  const [top, side, edge] = theme === "dark" ? ["#1fa37c", "#14684f", "#8fe0c6"] : ["#35b48e", "#0a7f60", "#075743"];
  const style = `<style>${marks}{--anatomy-top:${top};--anatomy-shade-0:${side};--anatomy-shade-1:${side};--anatomy-shade-2:${side};--anatomy-shade-3:${side};--anatomy-mid:${edge}}[data-cable]{display:none}${hidden}</style>`;
  return k.figureSvg({ width: WIDTH, height: HEIGHT, label: LABEL, standalone: theme, body: body + style });
}

const names = (server_, from, to) => Array.from({ length: to - from }, (_, n) => `${server_}-${from + n}`);
const MOVED = 12;
mkdirSync(IMAGES, { recursive: true });
for (const theme of ["light", "dark"]) {
  writeFileSync(join(IMAGES, `servers-late-${theme}.svg`), still(theme, [...names("one", 0, MOVED), ...names("two", MOVED, CHIPS)], ["one"]));
  writeFileSync(join(IMAGES, `servers-split-${theme}.svg`), still(theme, [...names("one", 0, CHIPS / 2), ...names("two", CHIPS / 2, CHIPS)], ["one", "two"]));
}
writeFileSync(join(SITE, "lib", "servers.json"), JSON.stringify({ chips: CHIPS, svg: k.figureSvg({ width: WIDTH, height: HEIGHT, label: LABEL, body }) }));
