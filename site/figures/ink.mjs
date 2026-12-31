/** Colours, type and the few shapes the diagrams are made of, after github.com/cathrynlavery/diagram-design. */
export const SKINS = {
  light: { paper: "#fbfbfa", ink: "#122b33", muted: "#4f6068", soft: "#5b6b72", rule: "rgba(18,43,51,0.22)", wash: "rgba(18,43,51,0.04)", accent: "#0a7f60", tint: "rgba(10,127,96,0.10)" },
  dark: { paper: "#0b0b0b", ink: "#ececec", muted: "#a9b4b4", soft: "#8f9b9b", rule: "rgba(236,236,236,0.24)", wash: "rgba(236,236,236,0.05)", accent: "#35b48e", tint: "rgba(53,180,142,0.14)" },
};
const SANS = "'Geist', system-ui, sans-serif";
const MONO = "'Geist Mono', ui-monospace, monospace";
const ADVANCE = 0.62;
const LABEL = { size: 10, tracking: 0.6, height: 16, gap: 8 };

const escape = (words) => words.replace(/&/g, "&amp;").replace(/</g, "&lt;");

export function pen(skin) {
  const text = (x, y, words, { size = 13, weight = 400, fill = skin.ink, anchor = "start", mono = false, tracking = 0 } = {}) =>
    `<text x="${x}" y="${y}" fill="${fill}" font-size="${size}" font-weight="${weight}" font-family="${mono ? MONO : SANS}" text-anchor="${anchor}"${tracking ? ` letter-spacing="${tracking}"` : ""}>${escape(words)}</text>`;
  const rect = (x, y, w, h, { fill = "none", stroke = "none", r = 0, dash = "" } = {}) =>
    `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${fill}" stroke="${stroke}"${dash ? ` stroke-dasharray="${dash}"` : ""}/>`;
  const line = (x1, y1, x2, y2, { stroke = skin.muted, dash = "", head = false, width = 1.2 } = {}) =>
    `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${stroke}" stroke-width="${width}"${dash ? ` stroke-dasharray="${dash}"` : ""}${head ? ` marker-end="url(#arrow${stroke === skin.accent ? "-accent" : ""})"` : ""}/>`;
  /** A label above a horizontal arrow, on paper so that nothing runs through it. */
  const label = (x, y, words, fill = skin.muted) => {
    const width = Math.ceil((words.length * (LABEL.size * ADVANCE + LABEL.tracking) + 8) / 4) * 4;
    return rect(x - width / 2, y - LABEL.gap - LABEL.height, width, LABEL.height, { fill: skin.paper }) +
      text(x, y - LABEL.gap - 4, words, { size: LABEL.size, fill, anchor: "middle", mono: true, tracking: LABEL.tracking });
  };
  const box = (x, y, w, h, name, sub, { focal = false } = {}) =>
    rect(x, y, w, h, { fill: skin.paper, r: 6 }) + rect(x, y, w, h, { fill: focal ? skin.tint : skin.wash, stroke: focal ? skin.accent : skin.rule, r: 6 }) +
    text(x + w / 2, y + h / 2 + (sub ? -3 : 5), name, { size: 14, weight: 600, anchor: "middle" }) +
    (sub ? text(x + w / 2, y + h / 2 + 15, sub, { size: 11, fill: skin.soft, anchor: "middle", mono: true }) : "");
  return { skin, text, rect, line, label, box };
}

export function sheet({ slug, title, about, width, height, skin, body }) {
  const head = (id, fill) => `<marker id="${id}" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="${fill}"/></marker>`;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" role="img" aria-labelledby="${slug}-title ${slug}-desc"><title id="${slug}-title">${title}</title><desc id="${slug}-desc">${about}</desc><defs>${head("arrow", skin.muted)}${head("arrow-accent", skin.accent)}</defs><rect width="100%" height="100%" fill="${skin.paper}"/>${body}</svg>`;
}
