/**
 * Draws the three diagrams, light and dark, into docs/img.
 *
 *     node figures/diagrams.mjs
 *
 * The times of the drain are those of one recorded run, read from lib/data.json.
 */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { pen, sheet, SKINS } from "./ink.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const IMAGES = join(HERE, "..", "..", "docs", "img");
const DATA = JSON.parse(readFileSync(join(HERE, "..", "lib", "data.json"), "utf8"));
const FILMED = "drain-1230-133646-1gbit-reboot";

function move(p) {
  const { skin, text, rect, line, label, box } = p;
  const [one, two, top, end] = [280, 680, 88, 536];
  const steps = [
    [one, two, 144, "MEMORY, ROUND 1", {}],
    [one, two, 184, "ROUND 2, 3 ...", {}],
    [one, two, 280, "STATE + LIST", {}],
    [two, one, 344, "WAITS FOR 7", { dash: "5,4" }],
    [one, two, 384, "PAGE 7", { stroke: skin.accent }],
    [one, two, 424, "ALL THE OTHERS", {}],
    [two, one, 488, "MAY LET GO", { dash: "5,4" }],
  ];
  const note = (x, y, words, anchor) => text(x, y, words, { size: 12, fill: skin.soft, anchor });
  return [
    ...[one, two].map((x) => line(x, top, x, end, { stroke: skin.rule, dash: "3,3", width: 1 })),
    rect(one - 4, 104, 8, 176, { fill: skin.accent }),
    rect(two - 4, 288, 8, 248, { fill: skin.accent }),
    rect(64, 212, 832, 32, { fill: skin.paper, r: 4 }), rect(64, 212, 832, 32, { fill: skin.wash, stroke: skin.rule, r: 4 }),
    text(480, 233, "The machine writes faster than the rounds carry. virtax 0.1.23 calls the move off here.", { size: 13, anchor: "middle" }),
    ...steps.map(([from, to, y, , style]) => line(from + (to > from ? 8 : -8), y, to + (to > from ? -8 : 8), y, { ...style, head: true })),
    ...steps.map(([, , y, words, style]) => label(480, y, words, style.stroke ?? skin.muted)),
    box(one - 88, 40, 176, 48, "Server one", "the old one"),
    box(two - 88, 40, 176, 48, "Server two", "the new one"),
    note(one - 20, 128, "the machine runs here", "end"),
    note(two + 20, 312, "the machine runs here", "start"),
    note(two + 20, 368, "a page it touches", "start"),
    note(two + 20, 384, "comes at once", "start"),
    note(one - 20, 476, "still needed", "end"),
    note(one - 20, 508, "its memory is given back", "end"),
  ].join("");
}

/** To scale: where something happened, seconds after virtax said "drained". */
function drain(p) {
  const { skin, text, rect, line } = p;
  const run = DATA.runs.find(({ name }) => name === FILMED);
  const [left, scale, base] = [80, 16, 152];
  const at = (seconds) => left + seconds * scale;
  const place = (seconds) => Math.round(at(seconds));
  const marks = [
    [0, "virtax says “drained”", -1, "start"],
    [run.asked, "told to restart; it waits", 1, "start"],
    [run.after_drain, "the last page has gone", -1, "middle"],
    [run.down, "it goes down", 1, "middle"],
    [run.up, "it is back", -1, "middle"],
  ];
  const gone = place(run.after_drain);
  return [
    rect(left, base - 12, gone - left, 24, { fill: skin.tint, stroke: skin.accent }),
    text((left + gone) / 2, base + 5, "the machine still needs this server", { size: 13, weight: 600, anchor: "middle" }),
    line(gone, base, at(50), base, { stroke: skin.rule }),
    ...marks.map(([seconds, words, side, anchor]) => {
      const x = place(seconds);
      const [from, to] = side < 0 ? [base - 12, base - 40] : [base + 12, base + 40];
      const y = side < 0 ? base - 64 : base + 58;
      return line(x, from, x, to, { stroke: skin.muted, width: 1 }) + text(x, y, words, { size: 13, weight: 600, anchor }) +
        text(x, y + 16, `${seconds.toFixed(1)} s`, { size: 12, fill: skin.soft, anchor, mono: true });
    }),
  ].join("");
}

function split(p) {
  const { skin, text, rect, line, label, box } = p;
  const zone = (x, name) => rect(x, 144, 344, 304, { stroke: skin.rule, r: 8, dash: "4,3" }) + text(x + 16, 168, name, { size: 11, fill: skin.soft, mono: true, tracking: 1 });
  return [
    zone(56, "SERVER ONE"), zone(560, "SERVER TWO"),
    line(228, 88, 228, 184, { head: true }), line(384, 212, 576, 212, { head: true }),
    line(384, 308, 576, 308, { stroke: skin.accent, head: true }), line(576, 332, 384, 332, { stroke: skin.accent, head: true }),
    line(228, 240, 228, 288, { head: true }), line(732, 240, 732, 288, { head: true }),
    label(480, 212, "START A SIDE"), label(480, 308, "PAGES", skin.accent),
    text(480, 352, "encrypted", { size: 11, fill: skin.soft, anchor: "middle", mono: true }),
    box(140, 40, 176, 48, "vx", "virtax’s own"),
    box(80, 184, 304, 56, "Worker", "virtax-worker"), box(576, 184, 304, 56, "Worker", "virtax-worker"),
    box(80, 288, 304, 64, "VMM with the straddle engine", "who holds which page"), box(576, 288, 304, 64, "VMM with the straddle engine", "who holds which page"),
    rect(80, 376, 800, 56, { fill: skin.paper, r: 6 }), rect(80, 376, 800, 56, { fill: skin.tint, stroke: skin.accent, r: 6 }),
    text(480, 409, "One Linux guest", { size: 14, weight: 600, anchor: "middle" }),
    text(232, 409, "processor 0, half the memory", { size: 12, anchor: "middle" }), text(728, 409, "processor 1, half the memory", { size: 12, anchor: "middle" }),
  ].join("");
}

const DIAGRAMS = [
  { slug: "late-move", title: "A move that finishes", about: "The machine is copied in rounds, runs on the new server before all of its memory is there, and fetches the pages it touches first.", width: 960, height: 560, draw: move },
  { slug: "drained", title: "When the old server may really stop", about: "Seconds after virtax said drained, in one recorded run: the machine needed the old server until the last page had gone.", width: 960, height: 248, draw: drain },
  { slug: "split-guest", title: "One machine on two servers", about: "Each server's VMM runs one of the guest's processors and holds half of its memory, and pages pass between them over an encrypted connection.", width: 960, height: 472, draw: split },
];

mkdirSync(IMAGES, { recursive: true });
for (const { draw, ...about } of DIAGRAMS) {
  for (const [theme, skin] of Object.entries(SKINS)) {
    const slug = `${about.slug}-${theme}`;
    writeFileSync(join(IMAGES, `${slug}.svg`), sheet({ ...about, slug, skin, body: draw(pen(skin)) }));
  }
}
