// Offline o200k_base text estimate. Never reads a conversation or fetches a vocabulary.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const [vocab, revision] = process.argv.slice(2);
if (!vocab) throw Error("Usage: node scripts/measure_context.mjs <o200k_base.tiktoken> [baseline-commit]");
if (revision && !/^[a-f0-9]{7,40}$/.test(revision)) throw Error("Expected Git commit SHA");
const bytes = readFileSync(vocab);
if (createHash("sha256").update(bytes).digest("hex") !== "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d")
  throw Error("Unexpected o200k_base vocabulary");
const ranks = new Map(bytes.toString("ascii").trim().split("\n").map(line => {
  const [key, rank] = line.split(" ");
  return [Buffer.from(key, "base64").toString("latin1"), Number(rank)];
}));
const words = /[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]*[\p{Ll}\p{Lm}\p{Lo}\p{M}]+(?:'s|'t|'re|'ve|'m|'ll|'d)?|[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]+[\p{Ll}\p{Lm}\p{Lo}\p{M}]*(?:'s|'t|'re|'ve|'m|'ll|'d)?|\p{N}{1,3}| ?[^\s\p{L}\p{N}]+[\r\n\/]*|\s*[\r\n]+|\s+(?!\S)|\s+/gu;

function countPiece(piece) {
  const key = Buffer.from(piece).toString("latin1");
  if (ranks.has(key)) return 1;
  const parts = key.split("");
  while (parts.length > 1) {
    let min = Infinity, at = -1;
    for (let i = 0; i < parts.length - 1; i++) {
      const rank = ranks.get(parts[i] + parts[i + 1]);
      if (rank < min) { min = rank; at = i; }
    }
    if (at < 0) break;
    parts.splice(at, 2, parts[at] + parts[at + 1]);
  }
  return parts.length;
}

function measure(ref) {
  const cache = new Map();
  function count(path) {
    if (!cache.has(path)) {
      const text = ref
        ? execFileSync("git", ["show", ref + ":" + path], {cwd: root, encoding: "utf8"})
        : readFileSync(root + path, "utf8");
      let tokens = 0;
      for (const [piece] of text.replaceAll("\r\n", "\n").matchAll(words)) tokens += countPiece(piece);
      cache.set(path, tokens);
    }
    return cache.get(path);
  }
  const result = {};
  const entries = ref
    ? execFileSync("git", ["ls-tree", "-r", "--name-only", ref], {cwd: root, encoding: "utf8"}).split("\n")
    : readdirSync(root).map(name => name + "/SKILL.md").filter(path => existsSync(root + path));
  for (const path of entries.filter(path => /^dev-[a-z-]+\/SKILL\.md$/.test(path)).sort()) {
    result[path.split("/")[0].slice(4)] = count(path);
  }
  result.orch = count("dev-orch/AGENT.md");
  result.entries = Object.values(result).reduce((a,b) => a+b, 0);
  const routing = result.orch + count("dev-orch/references/capability-routing.md");
  result.startup = routing + count(".agents/skills/dev-orch/SKILL.md");
  result.claudeFiles = routing + count(".claude/skills/dev-orch/SKILL.md") + count(".claude/agents/dev-orch.md");
  const route = (skill, names) => names.reduce((n, name) => n + count("dev-" + skill + "/references/" + name + ".md"), result[skill]);
  // Compare complete files selected for the same four scenarios. See docs/efficiency.md.
  const split = ref
    ? execFileSync("git", ["ls-tree", "--name-only", ref, "dev-val/references/validation-workflow.md"], {cwd: root}).length > 0
    : true;
  result.localFix = route("impl", ["execution-safety", "brownfield-change", ...(split ? [] : ["outline"])]);
  result.targeted = route("val", split ? ["execution-safety"] : ["execution-safety", "execution-model", "evidence-model", "outline"]);
  result.fullGate = route("val", [...(split ? ["validation-workflow"] : []), "execution-safety", "execution-model", "evidence-model", "outline", "gate-evaluation", "output-contracts", "review-checklist"]);
  result.merge = route("spec", [...(split ? ["merge-workflow"] : []), "rule-library", "prepare-bundle"]);
  return result;
}

const before = revision ? measure(revision) : {};
const after = measure();
for (const [key, value] of Object.entries(after)) {
  console.log(key, before[key] ?? "-", value, before[key] ? ((value / before[key] - 1) * 100).toFixed(1) + "%" : "");
}
