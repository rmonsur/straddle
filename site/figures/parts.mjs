/** The parts of a server with its lid off, drawn with the anatomy kit. */
import * as k from "./kit/iso-kit.mjs";

export const CASE = { w: 176, d: 124, wall: 13, plate: 4 };
export const CHIPS = 32;
const BOARD = CASE.plate + 2;
const SCREW = { size: 0.5 };

/** A drawing kit that is bound to one camera and one server's place. */
export function bench(P, x0) {
  const items = [];
  const at = (x, y, z) => k.iso([x + x0, y, z], P);
  const plan = (x, y, w, d, r = 1) => ({ x: x + x0, y, w, d, r });
  const put = (x, y, z, w, d, h, svg) => items.push({ from: [x, y, z], to: [x + w, y + d, z + h], svg });
  const slab = (x, y, z, w, d, h, { r = 1, tone = "mid", bevel = 0.4, extra = "", ...style } = {}) =>
    put(x, y, z, w, d, h, k.solidSvg(k.slabOf(plan(x, y, w, d, r), z, h, P, 4, bevel), { tone, ...style }) + extra);
  return { P, x0, items, at, plan, put, slab };
}

const line = (d, tone = "lo") => k.lineSvg(d, { tone });
const over = (a, b, z, b0) => k.lineOnTop([a[0] + b0.x0, a[1]], [b[0] + b0.x0, b[1]], z, b0.P);
const screws = (b, points, z) => k.dotsSvg(points.map(([x, y]) => b.at(x, y, z)), SCREW);
const rings = (b, x, y, radii, z) => radii.map((radius) => k.ring(x + b.x0, y, radius, z, b.P, 28)).join("");

function fan(b, x) {
  const [y, w, d, h] = [84, 27, 16, 9];
  const top = BOARD + h;
  const spokes = [0, 1, 2, 3, 4, 5, 6].map((step) => {
    const angle = (step / 7) * Math.PI * 2;
    return over([x + w / 2 + 2 * Math.cos(angle), y + d / 2 + 2 * Math.sin(angle)], [x + w / 2 + 6.4 * Math.cos(angle + 0.7), y + d / 2 + 6.4 * Math.sin(angle + 0.7)], top, b);
  });
  b.slab(x, y, BOARD, w, d, h, {
    r: 1.6,
    extra: line(rings(b, x + w / 2, y + d / 2, [6.4], top), "mid") + line(rings(b, x + w / 2, y + d / 2, [2], top), "hi") + line(spokes.join("")) +
      screws(b, [[x + 3, y + 2.6], [x + w - 3, y + 2.6], [x + 3, y + d - 2.6], [x + w - 3, y + d - 2.6]], top),
  });
}

function processor(b) {
  const [x, y, w, d] = [66, 34, 44, 42];
  b.slab(x - 3, y - 2, BOARD, w + 6, d + 4, 2.4, { tone: "lo", extra: screws(b, [[x - 1, y], [x + w + 1, y], [x - 1, y + d], [x + w + 1, y + d]], BOARD + 2.4) });
  b.slab(x, y, BOARD + 2.4, w, d, 4, { tone: "mid" });
  for (let fin = 0; fin < 11; fin += 1) b.slab(x + 0.6 + fin * 3.95, y + 0.6, BOARD + 6.4, 2.1, d - 1.2, 9, { tone: "mid", r: 0.2, bevel: 0 });
}

/** A flat memory module with sixteen chips. A chip that holds pages of the machine is lit. */
function memory(b, x, first, server) {
  const [y, w, d, z] = [32, 46, 46, BOARD + 3];
  b.slab(x, y, BOARD, w, d, 3, {
    r: 1.4, tone: "lo",
    extra: line(k.topTicks(x + b.x0 + 4, x + b.x0 + w - 4, 1.6, 5, y + d - 3.4, z, [1.4, 2], b.P).minor, "faint") + screws(b, [[x + 2.2, y + 2.2], [x + w - 2.2, y + 2.2]], z),
  });
  for (let chip = 0; chip < CHIPS / 2; chip += 1) {
    const [cx, cy] = [x + 3.6 + (chip % 4) * 10, y + 4 + Math.floor(chip / 4) * 9.6];
    const body = k.slabOf(b.plan(cx, cy, 8.4, 7.6, 0.6), z, 2.2, b.P, 3, 0.3);
    const mark = line(k.ring(cx + b.x0 + 1.6, cy + 1.6, 0.5, z + 2.2, b.P, 8), "faint");
    b.put(cx, cy, z, 8.4, 7.6, 2.2, `<g data-page="${server}-${first + chip}">${k.solidSvg(body, { tone: "mid" })}${mark}</g>`);
  }
}

function power(b, x) {
  const [y, w, d, h] = [5, 48, 21, 15];
  const slots = [0, 1, 2, 3, 4, 5, 6, 7].map((n) => over([x + 6 + n * 3, y + 5], [x + 6 + n * 3, y + d - 5], BOARD + h, b)).join("");
  b.slab(x, y, BOARD, w, d, h, {
    r: 1.2,
    extra: line(k.planOutline(k.insetPlan(b.plan(x, y, w, d), 2), BOARD + h, b.P), "faint") + line(slots) + line(k.planOutline(b.plan(x + 33, y + 5, 10, d - 10, 0.6), BOARD + h, b.P)) + screws(b, [[x + 2.6, y + 2.6], [x + w - 2.6, y + d - 2.6]], BOARD + h),
  });
}

function network(b) {
  b.slab(112, 5, BOARD, 50, 21, 1.8, { tone: "lo", extra: screws(b, [[114, 7], [160, 7]], BOARD + 1.8) });
  b.slab(118, 9, BOARD + 1.8, 13, 13, 5, { extra: line(k.planOutline(b.plan(120, 11, 9, 9, 0.4), BOARD + 6.8, b.P)) });
  for (const [x, y] of [[136, 8], [142, 8], [136, 17], [142, 17], [150, 9], [150, 16]]) b.slab(x, y, BOARD + 1.8, 4, 5, 2, { bevel: 0, tone: "lo", r: 0.3 });
}

/** What stands on the board, between the fans and the processor and beside it. */
function small(b) {
  for (let n = 0; n < 6; n += 1) {
    const x = 67 + n * 7.2;
    b.put(x, 28, BOARD, 4, 4, 5, k.solidSvg(k.cylinder(x + 2 + b.x0, 30, 1.9, BOARD, 5, b.P, 14), { tone: "mid" }));
  }
}

/** The near face: five drives, and the port the other server is reached through. */
function face(b) {
  const { d, w } = CASE;
  const [z, h] = [3, 11];
  for (let n = 0; n < 5; n += 1) {
    const x = 8 + n * 25;
    b.slab(x, d, z, 22, 2, h, { r: 0.3, bevel: 0.2 });
    b.slab(x + 2, d + 2, z + 2.4, 13, 1.2, 6, { r: 0.2, bevel: 0, tone: "lo" });
    b.put(x + 18, d + 2, z + 7, 1, 0.2, 1, k.dotsSvg([b.at(x + 18.4, d + 2, z + 7.6), b.at(x + 18.4, d + 2, z + 4)], { size: 0.6, tone: "hi" }));
  }
  b.slab(w - 42, d, z, 34, 2, h, { r: 0.3, bevel: 0.2, tone: "lo" });
  b.slab(w - 38, d + 2, z + 2, 11, 3, 7, { r: 0.3, tone: "mid" });
  b.slab(w - 23, d + 2, z + 2, 11, 3, 7, { r: 0.3, tone: "mid" });
}

function walls(b) {
  const { w, d, wall, plate } = CASE;
  b.slab(0, 0, 0, w, d, plate, { r: 1, extra: line(k.planOutline(b.plan(5, 5, w - 10, d - 10), plate, b.P), "faint") });
  b.slab(6, 4.4, plate, w - 12, d - 9, 2, { tone: "lo", r: 0.6, extra: line([28, 80].map((y) => over([10, y], [w - 10, y], BOARD, b)).join(""), "faint") });
  b.slab(0, 0, plate, w, 2, wall, { r: 0.2, bevel: 0 });
  b.slab(0, 2, plate, 2, d - 4, wall, { r: 0.2, bevel: 0 });
  b.slab(w - 2, 2, plate, 2, d - 4, wall, { r: 0.2, bevel: 0 });
  b.slab(0, d - 2, plate, w, 2, wall, { r: 0.2, bevel: 0 });
}

export function server(P, x0, name) {
  const b = bench(P, x0);
  walls(b);
  power(b, 8);
  power(b, 60);
  network(b);
  small(b);
  processor(b);
  memory(b, 14, 0, name);
  memory(b, 116, CHIPS / 2, name);
  for (let n = 0; n < 5; n += 1) fan(b, 12 + n * 31);
  face(b);
  return inOrder(b.items).map((item) => item.svg).join("");
}

/** Boxes that do not meet, drawn so that a nearer one is never under a farther one. */
export function inOrder(items) {
  const slack = 0.01;
  const behind = (a, b) => [0, 1, 2].some((axis) => a.to[axis] <= b.from[axis] + slack);
  const left = items.map((item) => ({ item, after: items.filter((other) => other !== item && behind(other, item) && !behind(item, other)) }));
  const done = new Set();
  const order = [];
  while (order.length < items.length) {
    const next = left.find(({ item, after }) => !done.has(item) && after.every((other) => done.has(other)));
    if (!next) throw new Error("two parts are each in front of the other");
    done.add(next.item);
    order.push(next.item);
  }
  return order;
}
