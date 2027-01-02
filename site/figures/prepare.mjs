/**
 * Brings what the repository already has into the site: its pictures, its film
 * and its documents, which stay the only copy that is edited.
 *
 *     node figures/prepare.mjs
 */
import { copyFileSync, cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, posix } from "node:path";
import { fileURLToPath } from "node:url";

const SITE = join(dirname(fileURLToPath(import.meta.url)), "..");
const ROOT = join(SITE, "..");
const SOURCE = "https://github.com/rmonsur/straddle/blob/entry/";
const IMAGES = "docs/img/";
const PAGES = {
  "docs/moves.md": ["moves", "What happens to each page, and what when something breaks"],
  "docs/straddle.md": ["straddle", "Everything about the machine on two servers, and its limits"],
  "docs/benchmark.md": ["benchmark-rules", "What was fixed before the runs"],
  "docs/benchmark-2.md": ["benchmark-2-rules", "Three blocks, and what came out of them"],
  "docs/efficiency.md": ["efficiency", "How long the source was needed, and what crossed the network"],
  "docs/drain-proposal.md": ["drain-proposal", "virtax itself knows when a server is free, on a separate branch"],
  "docs/setup.md": ["setup", "From two empty servers to both of these"],
  "evidence/README.md": ["evidence", "What each run logged, and how to judge it again"],
};

/** A link to one of these documents, or to a picture, stays in the site. Any other goes to the repository. */
function linked(text, from) {
  return text.replace(/\]\((?!https?:|#)([^)#\s]+)(#[^)]*)?\)/g, (_, path, anchor = "") => {
    const target = posix.normalize(posix.join(posix.dirname(from), path));
    if (target.startsWith(IMAGES)) return `](/img/${target.slice(IMAGES.length)})`;
    return PAGES[target] ? `](/docs/reference/${PAGES[target][0]}${anchor})` : `](${SOURCE}${target}${anchor})`;
  });
}

const reference = join(SITE, "content", "docs", "reference");
rmSync(reference, { recursive: true, force: true });
mkdirSync(reference, { recursive: true });
for (const [path, [slug, description]] of Object.entries(PAGES)) {
  const [heading, ...rest] = readFileSync(join(ROOT, path), "utf8").split("\n");
  const title = heading.replace(/^# /, "");
  writeFileSync(join(reference, `${slug}.md`), `---\ntitle: ${JSON.stringify(title)}\ndescription: ${JSON.stringify(description)}\n---\n${linked(rest.join("\n"), path)}`);
}
writeFileSync(join(reference, "meta.json"), JSON.stringify({ title: "In full", pages: Object.values(PAGES).map(([slug]) => slug) }));

const shared = join(SITE, "public");
rmSync(shared, { recursive: true, force: true });
mkdirSync(shared, { recursive: true });
cpSync(join(ROOT, "docs", "img"), join(shared, "img"), { recursive: true });
for (const file of ["straddle.mp4", "live-drain.mp4", "terminal-drain.mp4", "recovery.mp4", "replay.html"]) copyFileSync(join(ROOT, "docs", file), join(shared, file));
writeFileSync(join(shared, ".nojekyll"), "");
