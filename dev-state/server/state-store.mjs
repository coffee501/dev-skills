import { createHash, randomUUID } from "node:crypto";
import { chmodSync, existsSync, lstatSync, mkdirSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { basename, dirname, isAbsolute, join, posix, relative, resolve, sep, win32 } from "node:path";
import process from "node:process";
import { DatabaseSync } from "node:sqlite";

const SCHEMA_VERSION = 1;
const ID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/;
const WORKSPACE_PATTERN = /^WS-[A-F0-9]{12}$/;
const WORK_TERMINAL = new Set(["Completed", "Blocked", "Failed", "Cancelled"]);
const CHANGE_STATUSES = new Set(["Draft", "Active", "Completed", "Cancelled", "Superseded"]);
const CHANGE_ARCHIVABLE = new Set(["Completed", "Cancelled", "Superseded"]);
const CHANGE_TRANSITIONS = new Map([
  ["Draft", new Set(["Draft", "Active", "Cancelled", "Superseded"])],
  ["Active", new Set(["Active", "Completed", "Cancelled", "Superseded"])],
  ["Completed", new Set(["Completed", "Superseded"])],
  ["Cancelled", new Set(["Cancelled", "Superseded"])],
  ["Superseded", new Set(["Superseded"])],
]);
const LIFECYCLE_STATUSES = new Set(["Current", "Superseded"]);
const HANDOFF_STATUSES = new Set(["Prepared", "Acknowledged", "Accepted", "Rejected", "Superseded"]);
const ARTIFACT_INVALIDATION_STATUSES = new Set([
  "PotentiallyAffected", "PotentiallyStale", "Stale", "NeedsReview", "Expired", "Revoked", "Superseded", "Blocked",
]);
const ROUTE_SKILLS = new Set([
  "dev-ctx", "dev-fix", "dev-req", "dev-dsn", "dev-fia", "dev-impl", "dev-cr", "dev-test", "dev-val",
]);
const ROUTE_STAGES = new Set(["G0", "G1", "G2", "G3", "G4", "G5"]);
const FIA_REF = /^(?<id>FIA-[A-Za-z0-9][A-Za-z0-9._-]*)@v(?<version>[1-9][0-9]*)$/;
const IMP_REF = /^IMP-[A-Za-z0-9][A-Za-z0-9._-]*@v[1-9][0-9]*$/;
const DESIGN_ID = /^(DEC|MOD|FLOW|VAL|DET|DDEC|DATA|MIG|API|EVT|JOB|CFG|DVAL)(?:-[A-Za-z0-9][A-Za-z0-9._-]*)?$/;

export class DevStateError extends Error {
  constructor(code, message, details = undefined) {
    super(message);
    this.name = "DevStateError";
    this.code = code;
    this.details = details;
  }
}

function requireString(value, label) {
  if (typeof value !== "string" || value.trim() === "") {
    throw new DevStateError("INVALID_ARGUMENT", `${label} must be a non-empty string`);
  }
  return value.trim();
}

function requireId(value, label) {
  const normalized = requireString(value, label);
  if (!ID_PATTERN.test(normalized)) {
    throw new DevStateError("INVALID_ARGUMENT", `${label} contains unsupported characters`);
  }
  return normalized;
}

function requireVersion(value, label = "expected_version") {
  if (!Number.isInteger(value) || value < 0) {
    throw new DevStateError("INVALID_ARGUMENT", `${label} must be a non-negative integer`);
  }
  return value;
}

function requireStatus(value, allowed, label = "status") {
  const normalized = requireString(value, label);
  if (!allowed.has(normalized)) {
    throw new DevStateError("INVALID_ARGUMENT", `${label} must be one of: ${[...allowed].join(", ")}`);
  }
  return normalized;
}

function assertChangeTransition(from, to) {
  if (!CHANGE_TRANSITIONS.get(from)?.has(to)) {
    throw new DevStateError("INVALID_TRANSITION", `cannot move change from ${from} to ${to}`);
  }
}

function assertLifecycleSupersession(from, to) {
  if (from !== "Current" || to !== "Superseded") {
    throw new DevStateError("INVALID_TRANSITION", "an existing lifecycle view is immutable except for Current to Superseded");
  }
}

function assertInvalidationTransition(current, status) {
  switch (current.object_type) {
    case "CHG":
      requireStatus(status, CHANGE_STATUSES, "target.new_status");
      assertChangeTransition(current.status, status);
      break;
    case "LCV":
      requireStatus(status, LIFECYCLE_STATUSES, "target.new_status");
      assertLifecycleSupersession(current.status, status);
      break;
    case "HOF":
      requireStatus(status, HANDOFF_STATUSES, "target.new_status");
      if (status !== "Superseded" || current.status === "Superseded") {
        throw new DevStateError("INVALID_TRANSITION", "invalidation may only supersede a non-superseded handoff");
      }
      break;
    case "ARTIFACT":
      if (!ARTIFACT_INVALIDATION_STATUSES.has(status)) {
        throw new DevStateError("INVALID_TRANSITION", "invalidation may only mark artifacts for reassessment or invalidate them");
      }
      break;
    default:
      throw new DevStateError("INVALID_TRANSITION", `invalidation cannot transition ${current.object_type}; use its lifecycle operation`);
  }
}

function arrayOrEmpty(value, label) {
  if (value === undefined) return [];
  if (!Array.isArray(value)) {
    throw new DevStateError("INVALID_ARGUMENT", `${label} must be an array`);
  }
  return value;
}

function objectOrEmpty(value, label) {
  if (value === undefined) return {};
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    throw new DevStateError("INVALID_ARGUMENT", `${label} must be an object`);
  }
  return value;
}

function assertCurrentResponsibility(value, field) {
  if (typeof value === "string" && ["dev-hld", "dev-lld"].includes(value.trim())) {
    throw new DevStateError("INVALID_ARGUMENT", field + " references a retired design Skill. Use dev-dsn.");
  }
}

function assertHandoffResponsibilities({ from, to }) {
  assertCurrentResponsibility(from, "from");
  assertCurrentResponsibility(to, "to");
}

function routeEntries(route) {
  if (route === undefined) return [];
  return Array.isArray(route) ? route : [route];
}

function validateChangePayload(payload) {
  assertCurrentResponsibility(payload.owner, "owner");
  // Older CHG summaries may also list stage names instead of route nodes.
  for (const node of routeEntries(payload.route)) {
    const skill = typeof node === "string" ? node : node?.skill;
    if (typeof skill === "string" && skill.trim().startsWith("dev-")) assertRouteCapability(node, "INVALID_ARGUMENT");
  }
  if (payload.protocol_version !== "DEV-SUITE-8.1") return;
  for (const field of ["route", "gates", "lifecycle_route_ref"]) {
    if (Object.hasOwn(payload, field)) {
      throw new DevStateError("INVALID_ARGUMENT", "8.1 CHG must not copy LCV-owned " + field);
    }
  }
}

function assertRouteSkill(skill, code) {
  if (skill !== undefined && !ROUTE_SKILLS.has(skill)) {
    throw new DevStateError(code, "route skill must be a current professional Skill");
  }
}

function assertRouteCapability(node, code = "INVALID_ROUTE") {
  const skill = typeof node === "string" ? node : node?.skill;
  assertRouteSkill(skill, code);
  if (skill === "dev-dsn" && !["G2", "G3"].includes(node.stage)) {
    throw new DevStateError(code, "dev-dsn must use G2 or G3");
  }
  if (skill === "dev-fia" && node?.stage !== undefined && !["G3", "G4"].includes(node.stage)) {
    throw new DevStateError(code, "dev-fia must use G3 or G4");
  }
  if (skill === "dev-fix" && node?.stage !== undefined && node.stage !== "G0") {
    throw new DevStateError(code, "dev-fix must use G0");
  }
  if (node?.stage !== undefined && !ROUTE_STAGES.has(node.stage)) {
    throw new DevStateError(code, "route stage must be G0 through G5");
  }
}

function designOutputs(node, outputs, code) {
  const refs = new Map();
  const types = new Set();
  const invalid = (ref) => {
    throw new DevStateError(code, `dev-dsn ${node.node_id} requires a unique versioned output for ${ref}`);
  };
  for (const ref of outputs) {
    if (typeof ref !== "string") continue;
    const [key, version, ...rest] = ref.split("@");
    const match = DESIGN_ID.exec(key);
    if (!match || key === match[1]) continue;
    if (rest.length || !/^v[1-9][0-9]*$/.test(version) || refs.has(key)) invalid(key);
    refs.set(key, ref);
    types.add(match[1]);
  }
  for (const expected of node.expected_outputs ?? []) {
    if (typeof expected !== "string") continue;
    const [key, version] = expected.split("@");
    if (!DESIGN_ID.test(key)) continue;
    if (version !== undefined ? refs.get(key) !== expected : !types.has(key) && !refs.has(key)) invalid(expected);
  }
  return refs;
}

function isProductImplementation(node, legacy) {
  if (node.skill !== "dev-impl" || node.stage !== "G4" || !Array.isArray(node.expected_outputs)) return false;
  const outputs = node.expected_outputs.filter((item) => typeof item === "string" && item.startsWith("IMP"));
  if (legacy && !outputs.length) return true;
  return outputs.some((item) => /^IMP(?:-[A-Za-z0-9._:-]+(?:@v[1-9][0-9]*)?|\(kind=(?:code|config|contract|migration)\))?$/.test(item));
}

function fiaSources(route, node, code, legacy) {
  const ids = new Set(Array.isArray(node.dependencies) ? node.dependencies : []);
  const inputs = route.filter((item) => item?.applicability === "Applicable" && ids.has(item.node_id));
  const drafts = inputs.filter((item) => item.skill === "dev-fia" && item.stage === "G3");
  const products = inputs.filter((item) => isProductImplementation(item, legacy));
  if (drafts.length !== 1 || !products.length) {
    throw new DevStateError(code, `G4 dev-fia ${node.node_id} requires one G3 dev-fia and its G4 dev-impl inputs`);
  }
  return { draft: drafts[0], products };
}

function validateFiaRoute(route, ancestors, fail, legacy) {
  const active = route.filter((node) => node.applicability === "Applicable");
  const drafts = active.filter((node) => node.skill === "dev-fia" && node.stage === "G3");
  const covered = new Set();
  for (const node of active) {
    if (drafts.length && !legacy && node.skill === "dev-impl" && node.stage === "G4"
        && !isProductImplementation(node, legacy) && !node.expected_outputs.includes("IMP(kind=test-automation)")) {
      fail(node.node_id + " must declare product or test-automation IMP alongside dev-fia");
    }
    if (node.skill !== "dev-fia" || node.stage !== "G4") continue;
    const { draft, products } = fiaSources(active, node, "INVALID_ROUTE", legacy);
    const id = draft.node_id;
    covered.add(id);
    const upstream = ancestors(id);
    if (products.some((impl) => upstream.has(impl.node_id) || ancestors(impl.node_id).has(id))) {
      fail(`G3 dev-fia ${id} and its dev-impl inputs must be independent`);
    }
  }
  if (active.some((node) => isProductImplementation(node, legacy)) && drafts.some((node) => !covered.has(node.node_id))) {
    fail("missing G4 dev-fia reconciliation for a G3 draft");
  }
}

function assertFiaResult(input, prior) {
  const refs = arrayOrEmpty(input.outputs, "outputs").filter((ref) => typeof ref === "string" && FIA_REF.test(ref));
  const next = refs.length === 1 && FIA_REF.exec(refs[0]).groups;
  if (!next || next.id !== prior.id || BigInt(next.version) < BigInt(prior.version)
      || !arrayOrEmpty(input.evidence, "evidence").some((ref) => typeof ref === "string" && ref.trim())) {
    throw new DevStateError("INVALID_ARGUMENT", "G4 dev-fia requires the checked FIA version and comparison evidence");
  }
}

function validateLifecycleRoute(payload) {
  assertCurrentResponsibility(payload.owner, "owner");
  assertCurrentResponsibility(payload.next_responsibility, "next_responsibility");
  const entries = routeEntries(payload.route);
  for (const node of entries) assertRouteCapability(node);
  if (payload.protocol_version === undefined
      && entries.some((node) => node && typeof node === "object"
        && (Object.hasOwn(node, "stage") || Object.hasOwn(node, "route_kind")))) {
    throw new DevStateError("INVALID_ROUTE", "formal LCV route requires protocol_version");
  }
  if (!["DEV-SUITE-8.0", "DEV-SUITE-8.1"].includes(payload.protocol_version)
      || !Object.hasOwn(payload, "route")) return;
  const route = payload.route;
  const fail = (message) => { throw new DevStateError("INVALID_ROUTE", message); };
  if (!Array.isArray(route)) fail("8.x LCV route must be an array");
  const nodes = new Map();
  const required = [
    "node_id", "stage", "skill", "applicability", "dependencies",
    "entry_conditions", "expected_outputs", "stop_conditions",
  ];
  const dvalRef = /^DVAL-[A-Za-z0-9._:-]+@v[1-9][0-9]*$/;
  for (const node of route) {
    if (!node || typeof node !== "object" || Array.isArray(node)) fail("route node must be an object");
    for (const field of required) {
      if (!Object.hasOwn(node, field)) fail("route node missing " + field);
    }
    if (typeof node.node_id !== "string" || !ID_PATTERN.test(node.node_id) || nodes.has(node.node_id)) {
      fail("route node_id must be unique and valid");
    }
    if (typeof node.skill !== "string" || !node.skill) fail("route skill must be a non-empty string");
    if (!["Applicable", "NotApplicable"].includes(node.applicability)) fail("route applicability is invalid");
    for (const field of ["agent", "parallel_groups", "attempt", "runtime_status", "work_item_id"]) {
      if (Object.hasOwn(node, field)) fail("route must not contain runtime field " + field);
    }
    for (const field of ["dependencies", "entry_conditions", "expected_outputs", "stop_conditions"]) {
      if (!Array.isArray(node[field])) fail("route " + field + " must be an array");
    }
    if (node.dependencies.some((ref) => typeof ref !== "string" || !ID_PATTERN.test(ref))) {
      fail("route dependencies must be valid node IDs");
    }
    const reason = node.applicability_reason;
    const hasReason = typeof reason === "string" ? reason.trim().length > 0
      : Array.isArray(reason) ? reason.length > 0
      : reason && typeof reason === "object" ? Object.keys(reason).length > 0 : false;
    if (node.applicability === "NotApplicable" && !hasReason) {
      fail("NotApplicable route requires applicability_reason");
    }
    if (node.skill === "dev-cr" && node.applicability === "NotApplicable") {
      const decision = node.applicability_decision;
      if (!decision || typeof decision.owner !== "string" || !decision.owner.trim()
          || ["basis", "residual_risks", "invalidates_when"].some((field) =>
            !Array.isArray(decision[field]) || decision[field].length === 0
            || decision[field].some((item) => typeof item !== "string" || !item.trim()))) {
        fail("NotApplicable dev-cr requires a complete applicability_decision");
      }
    }
    if (payload.protocol_version === "DEV-SUITE-8.1") {
      const stages = {
        "dev-ctx": ["G0"], "dev-req": ["G1"], "dev-test": ["G1", "G2", "G3"],
        "dev-val": node.route_kind === "design-validation" ? ["G3"] : ["G5"],
      }[node.skill];
      if (stages && !stages.includes(node.stage)) fail(node.skill + " must use " + stages.join(" or "));
    }
    if (node.route_kind !== undefined) {
      if (payload.protocol_version !== "DEV-SUITE-8.1") fail("route_kind requires 8.1");
      if (!["design-probe", "design-validation"].includes(node.route_kind)) fail("unsupported route_kind");
      const isProbe = node.route_kind === "design-probe";
      const expected = isProbe ? ["probe-evidence"] : ["RUN", "EVD"];
      if (node.stage !== "G3" || node.skill !== (isProbe ? "dev-impl" : "dev-val")) {
        fail("design route node must use the G3 specialist");
      }
      if (node.expected_outputs.length !== expected.length
          || node.expected_outputs.some((item) => !expected.includes(item))
          || new Set(node.expected_outputs).size !== expected.length) {
        fail("design route node has invalid expected_outputs");
      }
      if (!Array.isArray(node.design_refs)
          || !node.design_refs.some((ref) => typeof ref === "string" && dvalRef.test(ref))) {
        fail("design route node requires a versioned DVAL");
      }
    }
    nodes.set(node.node_id, node);
  }
  for (const node of route) {
    if (node.dependencies.some((ref) => !nodes.has(ref))) fail("route has an unknown dependency");
  }
  const visiting = new Set();
  const visited = new Set();
  const visit = (id) => {
    if (visiting.has(id)) fail("route dependencies must be acyclic");
    if (visited.has(id)) return;
    visiting.add(id);
    for (const dependency of nodes.get(id).dependencies) visit(dependency);
    visiting.delete(id);
    visited.add(id);
  };
  for (const id of nodes.keys()) visit(id);
  const ancestors = (id) => {
    const result = new Set();
    const pending = [...nodes.get(id).dependencies];
    while (pending.length) {
      const dependency = pending.pop();
      if (result.has(dependency)) continue;
      result.add(dependency);
      pending.push(...nodes.get(dependency).dependencies);
    }
    return result;
  };
  // A later test refinement can consume contracts, but the G1 draft starts alongside design.
  const designBranches = route.filter((node) => node.applicability === "Applicable"
    && (node.skill === "dev-dsn" || (node.skill === "dev-test" && node.stage === "G1")));
  const active = route.filter((node) => node.applicability === "Applicable");
  const requirements = active.filter((node) => node.skill === "dev-req");
  for (const node of designBranches) {
    const dependencies = ancestors(node.node_id);
    if (payload.protocol_version === "DEV-SUITE-8.1" && requirements.length
        && !requirements.some((req) => dependencies.has(req.node_id))
        && !designBranches.some((branch) => branch.skill === node.skill && dependencies.has(branch.node_id))
        && !node.entry_conditions.some((ref) => typeof ref === "string" && /^REQ-[A-Za-z0-9._:-]+@v[1-9][0-9]*$/.test(ref))) {
      fail(node.node_id + " requires a dev-req dependency or versioned REQ baseline");
    }
    const other = designBranches.find((branch) => branch.skill !== node.skill && dependencies.has(branch.node_id));
    if (other) fail(`G1 dev-test and dev-dsn must be independent: ${node.node_id} depends on ${other.node_id}`);
  }
  validateFiaRoute(route, ancestors, fail, payload.protocol_version === "DEV-SUITE-8.0");
  const reviews = route.filter((node) => node.skill === "dev-cr");
  for (const node of reviews) {
    if (node.stage !== "G4") fail("dev-cr must use G4");
  }
  const probes = active.filter((node) => node.route_kind === "design-probe");
  const paired = new Set();
  for (const check of active.filter((node) => node.route_kind === "design-validation")) {
    const dependencies = ancestors(check.node_id);
    const matches = probes.filter((probe) => dependencies.has(probe.node_id)
      && probe.design_refs.some((ref) => typeof ref === "string" && dvalRef.test(ref) && check.design_refs.includes(ref)));
    if (!matches.length) fail("design-validation requires a preceding design-probe for the same DVAL");
    for (const probe of matches) paired.add(probe);
  }
  if (paired.size !== probes.length) fail("design-probe must lead to matching G3 design-validation");
  for (const node of active) {
    if (node.skill === "dev-impl" && node.route_kind !== "design-probe") {
      if (node.stage !== "G4") fail("product dev-impl must use G4");
      if (!reviews.some((review) => ancestors(review.node_id).has(node.node_id))) {
        fail("product dev-impl must lead to dev-cr");
      }
    }
    if (node.skill === "dev-val" && node.stage === "G5") {
      const dependencies = ancestors(node.node_id);
      if (payload.protocol_version === "DEV-SUITE-8.1" && active.some((input) =>
        input.skill === "dev-impl" && input.stage === "G4" && !dependencies.has(input.node_id))) {
        fail("G5 dev-val must depend on candidate dev-impl nodes");
      }
      if (reviews.some((review) => review.applicability === "Applicable" && !dependencies.has(review.node_id))) {
        fail("G5 dev-val must depend on all applicable dev-cr");
      }
    }
  }
}

function canonicalJson(value) {
  if (Array.isArray(value)) return `[${value.map(canonicalJson).join(",")}]`;
  if (value && typeof value === "object") {
    return `{${Object.keys(value).sort().map((key) => `${JSON.stringify(key)}:${canonicalJson(value[key])}`).join(",")}}`;
  }
  return JSON.stringify(value);
}

function digest(value) {
  return createHash("sha256").update(value).digest("hex");
}

function nowIso() {
  return new Date().toISOString();
}

function canonicalPath(input) {
  let ancestor = resolve(requireString(input, "path"));
  const missing = [];
  while (!existsSync(ancestor)) {
    // An existing but unresolved link must fail rather than hide its target.
    if (lstatSync(ancestor, { throwIfNoEntry: false })) realpathSync.native(ancestor);
    const parent = dirname(ancestor);
    if (parent === ancestor) break;
    missing.push(basename(ancestor));
    ancestor = parent;
  }
  const real = resolve(realpathSync.native(ancestor), ...missing.reverse());
  return process.platform === "win32" ? real.toLowerCase() : real;
}

function pathIsWithin(parent, candidate) {
  const offset = relative(canonicalPath(parent), canonicalPath(candidate));
  return offset === "" || (offset !== ".." && !offset.startsWith(`..${sep}`) && !isAbsolute(offset));
}

function assertExternalStatePaths(stateHome, databasePath, projectRoot) {
  // SQLite can write each companion independently of the main database file.
  for (const suffix of ["", "-wal", "-shm", "-journal"]) {
    const path = `${databasePath}${suffix}`;
    const file = lstatSync(path, { throwIfNoEntry: false });
    if (!file) continue;
    if (file.isSymbolicLink()) {
      throw new DevStateError("STATE_DATABASE_LINK", "external state database files must not be symbolic links", { path });
    }
    if (!file.isFile()) {
      throw new DevStateError("STATE_DATABASE_FILE", "external state database paths must be regular files", { path });
    }
    if (file.nlink !== 1) {
      throw new DevStateError("STATE_DATABASE_HARDLINK", "external state database files must have exactly one link", { path });
    }
  }
  if (projectRoot && (pathIsWithin(projectRoot, stateHome) || pathIsWithin(projectRoot, databasePath))) {
    throw new DevStateError("STATE_INSIDE_PROJECT", "external state paths must not be inside the project");
  }
}

export function resolveStateHome(env = process.env, platform = process.platform, userHome = homedir()) {
  const pathApi = platform === "win32" ? win32 : posix;
  if (env.DEV_SKILLS_STATE_HOME?.trim()) return pathApi.resolve(env.DEV_SKILLS_STATE_HOME.trim());
  if (env.CLAUDE_PLUGIN_DATA?.trim()) return pathApi.resolve(env.CLAUDE_PLUGIN_DATA.trim(), "dev-state");
  if (platform === "win32") {
    return win32.resolve(env.LOCALAPPDATA?.trim() || win32.join(userHome, "AppData", "Local"), "dev-skills", "state");
  }
  if (platform === "darwin") return posix.resolve(userHome, "Library", "Application Support", "dev-skills", "state");
  return posix.resolve(env.XDG_STATE_HOME?.trim() || posix.join(userHome, ".local", "state"), "dev-skills");
}

function ensurePrivateDirectory(directory) {
  mkdirSync(directory, { recursive: true, mode: 0o700 });
  if (process.platform !== "win32") {
    try { chmodSync(directory, 0o700); } catch { /* best effort */ }
  }
}

export class StateStore {
  constructor({ stateHome = resolveStateHome(), projectRoot = process.env.CLAUDE_PROJECT_DIR, clock = nowIso } = {}) {
    this.stateHome = resolve(stateHome);
    this.clock = clock;
    this.databasePath = join(this.stateHome, "dev-state.db");
    assertExternalStatePaths(this.stateHome, this.databasePath, projectRoot);
    ensurePrivateDirectory(this.stateHome);
    this.db = new DatabaseSync(this.databasePath);
    try {
      this.db.exec("PRAGMA foreign_keys = ON; PRAGMA journal_mode = WAL; PRAGMA busy_timeout = 5000;");
      this.#migrate();
    } catch (error) {
      this.db.close();
      throw error;
    }
    if (process.platform !== "win32") {
      try { chmodSync(this.databasePath, 0o600); } catch { /* best effort */ }
    }
  }

  close() {
    this.db.close();
  }

  info() {
    return { schema_version: SCHEMA_VERSION, state_home: this.stateHome, database_path: this.databasePath };
  }

  #migrate() {
    const currentVersion = this.db.prepare("PRAGMA user_version").get().user_version;
    if (currentVersion > SCHEMA_VERSION) {
      throw new DevStateError("UNSUPPORTED_SCHEMA", `database schema ${currentVersion} is newer than supported ${SCHEMA_VERSION}`);
    }
    this.db.exec(`
      CREATE TABLE IF NOT EXISTS workspaces (
        workspace_id TEXT PRIMARY KEY,
        display_name TEXT NOT NULL,
        git_common_dir TEXT,
        remote_fingerprint TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
      );
      CREATE TABLE IF NOT EXISTS workspace_bindings (
        binding_path TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
        created_at TEXT NOT NULL
      );
      CREATE TABLE IF NOT EXISTS objects (
        workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
        change_id TEXT NOT NULL,
        object_type TEXT NOT NULL,
        object_id TEXT NOT NULL,
        version INTEGER NOT NULL,
        status TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        actor TEXT NOT NULL,
        source TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY (workspace_id, change_id, object_type, object_id)
      );
      CREATE INDEX IF NOT EXISTS idx_objects_change ON objects(workspace_id, change_id, object_type, status);
      CREATE TABLE IF NOT EXISTS audit_events (
        sequence INTEGER PRIMARY KEY AUTOINCREMENT,
        workspace_id TEXT NOT NULL,
        change_id TEXT NOT NULL,
        object_type TEXT NOT NULL,
        object_id TEXT NOT NULL,
        operation TEXT NOT NULL,
        from_version INTEGER NOT NULL,
        to_version INTEGER NOT NULL,
        actor TEXT NOT NULL,
        source TEXT NOT NULL,
        snapshot_json TEXT NOT NULL,
        created_at TEXT NOT NULL
      );
      CREATE INDEX IF NOT EXISTS idx_audit_artifact_version
        ON audit_events(workspace_id, change_id, object_type, object_id, to_version);
      PRAGMA user_version = ${SCHEMA_VERSION};
    `);
  }

  #transaction(action) {
    this.db.exec("BEGIN IMMEDIATE");
    try {
      const result = action();
      this.db.exec("COMMIT");
      return result;
    } catch (error) {
      try { this.db.exec("ROLLBACK"); } catch { /* original error wins */ }
      throw error;
    }
  }

  resolveWorkspace(input) {
    const projectPath = canonicalPath(input.project_path);
    const gitCommonDir = input.git_common_dir ? canonicalPath(input.git_common_dir) : null;
    const bindingPath = gitCommonDir || projectPath;
    const displayName = input.display_name?.trim() || basename(projectPath);
    const remoteFingerprint = input.remote_fingerprint?.trim() || null;
    const requestedId = input.workspace_id?.trim() || null;
    if (requestedId && !WORKSPACE_PATTERN.test(requestedId)) {
      throw new DevStateError("INVALID_ARGUMENT", "workspace_id must match WS-[A-F0-9]{12}");
    }
    assertExternalStatePaths(this.stateHome, this.databasePath, projectPath);

    return this.#transaction(() => {
      const findBinding = this.db.prepare(`
        SELECT w.* FROM workspace_bindings b JOIN workspaces w ON w.workspace_id = b.workspace_id
        WHERE b.binding_path = ?
      `);
      const byProject = findBinding.get(projectPath);
      const byCommonDir = gitCommonDir ? findBinding.get(gitCommonDir) : null;
      let requestedWorkspace = null;
      if (requestedId) {
        requestedWorkspace = this.db.prepare("SELECT * FROM workspaces WHERE workspace_id = ?").get(requestedId);
        if (!requestedWorkspace) throw new DevStateError("NOT_FOUND", `workspace ${requestedId} does not exist`);
      }
      const knownWorkspaces = [byProject, byCommonDir, requestedWorkspace].filter(Boolean);
      if (new Set(knownWorkspaces.map((row) => row.workspace_id)).size > 1) {
        throw new DevStateError("CONFLICT", "project path, Git common directory, and requested workspace must identify the same workspace");
      }
      let workspace = knownWorkspaces[0] || null;

      const timestamp = this.clock();
      if (!workspace) {
        const workspaceId = `WS-${digest(bindingPath).slice(0, 12).toUpperCase()}`;
        this.db.prepare(`
          INSERT INTO workspaces(workspace_id, display_name, git_common_dir, remote_fingerprint, created_at, updated_at)
          VALUES (?, ?, ?, ?, ?, ?)
        `).run(workspaceId, displayName, gitCommonDir, remoteFingerprint, timestamp, timestamp);
        workspace = this.db.prepare("SELECT * FROM workspaces WHERE workspace_id = ?").get(workspaceId);
      } else {
        this.db.prepare(`
          UPDATE workspaces SET display_name = ?, git_common_dir = COALESCE(?, git_common_dir),
            remote_fingerprint = COALESCE(?, remote_fingerprint), updated_at = ? WHERE workspace_id = ?
        `).run(input.display_name?.trim() || workspace.display_name, gitCommonDir, remoteFingerprint, timestamp, workspace.workspace_id);
        workspace = this.db.prepare("SELECT * FROM workspaces WHERE workspace_id = ?").get(workspace.workspace_id);
      }

      this.#bindPath(workspace.workspace_id, bindingPath, timestamp);
      this.#bindPath(workspace.workspace_id, projectPath, timestamp);
      return this.#workspaceEnvelope(workspace, projectPath, bindingPath);
    });
  }

  #bindPath(workspaceId, bindingPath, timestamp) {
    const existing = this.db.prepare("SELECT workspace_id FROM workspace_bindings WHERE binding_path = ?").get(bindingPath);
    if (existing && existing.workspace_id !== workspaceId) {
      throw new DevStateError("CONFLICT", `binding already belongs to ${existing.workspace_id}`);
    }
    this.db.prepare("INSERT OR IGNORE INTO workspace_bindings(binding_path, workspace_id, created_at) VALUES (?, ?, ?)")
      .run(bindingPath, workspaceId, timestamp);
  }

  #workspaceEnvelope(row, projectPath, bindingPath) {
    return {
      workspace_id: row.workspace_id,
      display_name: row.display_name,
      git_common_dir: row.git_common_dir,
      remote_fingerprint: row.remote_fingerprint,
      project_path: projectPath,
      binding_path: bindingPath,
      state_uri: `devstate://workspace/${row.workspace_id}`,
      state_home: this.stateHome,
    };
  }

  getObject({ workspace_id, change_id, object_type, object_id }) {
    const workspaceId = requireString(workspace_id, "workspace_id");
    if (!WORKSPACE_PATTERN.test(workspaceId)) throw new DevStateError("INVALID_ARGUMENT", "workspace_id is invalid");
    const changeId = requireId(change_id, "change_id");
    const objectType = requireId(object_type, "object_type").toUpperCase();
    const objectId = requireId(object_id, "object_id");
    const row = this.db.prepare(`
      SELECT * FROM objects WHERE workspace_id = ? AND change_id = ? AND object_type = ? AND object_id = ?
    `).get(workspaceId, changeId, objectType, objectId);
    return row ? this.#objectEnvelope(row) : null;
  }

  listObjects({ workspace_id, change_id, object_type, status, limit = 100, after }, payloadFilters = {}) {
    const workspaceId = requireString(workspace_id, "workspace_id");
    if (!WORKSPACE_PATTERN.test(workspaceId)) throw new DevStateError("INVALID_ARGUMENT", "workspace_id is invalid");
    const changeId = requireId(change_id, "change_id");
    if (!Number.isInteger(limit) || limit < 1 || limit > 200) {
      throw new DevStateError("INVALID_ARGUMENT", "limit must be between 1 and 200");
    }
    const clauses = ["workspace_id = ?", "change_id = ?"];
    const values = [workspaceId, changeId];
    if (object_type) { clauses.push("object_type = ?"); values.push(requireId(object_type, "object_type").toUpperCase()); }
    if (status) { clauses.push("status = ?"); values.push(requireString(status, "status")); }
    for (const field of ["artifact_type", "work_item_id", "agent_id"]) {
      if (payloadFilters[field] !== undefined) {
        clauses.push(`json_extract(payload_json, '$.${field}') = ?`);
        values.push(payloadFilters[field]);
      }
    }
    if (after !== undefined) {
      const cursor = objectOrEmpty(after, "after");
      const updatedAt = requireString(cursor.updated_at, "after.updated_at");
      const objectType = requireId(cursor.object_type, "after.object_type").toUpperCase();
      const objectId = requireId(cursor.object_id, "after.object_id");
      clauses.push("(updated_at < ? OR (updated_at = ? AND (object_type > ? OR (object_type = ? AND object_id > ?))))");
      values.push(updatedAt, updatedAt, objectType, objectType, objectId);
    }
    values.push(limit);
    return this.db.prepare(`SELECT * FROM objects WHERE ${clauses.join(" AND ")}
      ORDER BY updated_at DESC, object_type ASC, object_id ASC LIMIT ?`)
      .all(...values).map((row) => this.#objectEnvelope(row));
  }

  putObject(input) {
    return this.#transaction(() => this.#putObjectInTransaction(input));
  }

  #putObjectInTransaction(input) {
    const workspaceId = requireString(input.workspace_id, "workspace_id");
    if (!WORKSPACE_PATTERN.test(workspaceId)) throw new DevStateError("INVALID_ARGUMENT", "workspace_id is invalid");
    const changeId = requireId(input.change_id, "change_id");
    const objectType = requireId(input.object_type, "object_type").toUpperCase();
    const objectId = requireId(input.object_id, "object_id");
    const expectedVersion = requireVersion(input.expected_version);
    const status = requireString(input.status, "status");
    const actor = requireString(input.actor, "actor");
    assertCurrentResponsibility(actor, "actor");
    const source = requireString(input.source, "source");
    const payload = objectOrEmpty(input.payload, "payload");
    const workspace = this.db.prepare("SELECT workspace_id FROM workspaces WHERE workspace_id = ?").get(workspaceId);
    if (!workspace) throw new DevStateError("NOT_FOUND", `workspace ${workspaceId} does not exist`);

    const current = this.db.prepare(`
      SELECT * FROM objects WHERE workspace_id = ? AND change_id = ? AND object_type = ? AND object_id = ?
    `).get(workspaceId, changeId, objectType, objectId);
    const currentVersion = current?.version || 0;
    if (currentVersion !== expectedVersion) {
      throw new DevStateError("VERSION_CONFLICT", `expected version ${expectedVersion}, found ${currentVersion}`, {
        current: current ? this.#objectEnvelope(current) : null,
      });
    }

    const timestamp = this.clock();
    const nextVersion = currentVersion + 1;
    const payloadJson = canonicalJson(payload);
    if (current) {
      this.db.prepare(`
        UPDATE objects SET version = ?, status = ?, payload_json = ?, actor = ?, source = ?, updated_at = ?
        WHERE workspace_id = ? AND change_id = ? AND object_type = ? AND object_id = ?
      `).run(nextVersion, status, payloadJson, actor, source, timestamp, workspaceId, changeId, objectType, objectId);
    } else {
      this.db.prepare(`
        INSERT INTO objects(workspace_id, change_id, object_type, object_id, version, status, payload_json,
          actor, source, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
      `).run(workspaceId, changeId, objectType, objectId, nextVersion, status, payloadJson, actor, source, timestamp, timestamp);
    }
    const updated = this.db.prepare(`
      SELECT * FROM objects WHERE workspace_id = ? AND change_id = ? AND object_type = ? AND object_id = ?
    `).get(workspaceId, changeId, objectType, objectId);
    const envelope = this.#objectEnvelope(updated);
    this.db.prepare(`
      INSERT INTO audit_events(workspace_id, change_id, object_type, object_id, operation, from_version,
        to_version, actor, source, snapshot_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    `).run(workspaceId, changeId, objectType, objectId, current ? "update" : "create", currentVersion,
      nextVersion, actor, source, canonicalJson(envelope), timestamp);
    return envelope;
  }

  #objectEnvelope(row) {
    return {
      workspace_id: row.workspace_id,
      change_id: row.change_id,
      object_type: row.object_type,
      object_id: row.object_id,
      version: row.version,
      status: row.status,
      payload: JSON.parse(row.payload_json),
      actor: row.actor,
      source: row.source,
      created_at: row.created_at,
      updated_at: row.updated_at,
      state_uri: `devstate://workspace/${row.workspace_id}/change/${row.change_id}/${row.object_type}/${row.object_id}@v${row.version}`,
    };
  }

  changeGetOrCreate(input) {
    const existing = this.getObject({ ...input, object_type: "CHG", object_id: input.change_id });
    if (existing) return { created: false, change: existing };
    const status = requireStatus(input.status || "Draft", CHANGE_STATUSES);
    const payload = objectOrEmpty(input.payload, "payload");
    validateChangePayload(payload);
    const change = this.putObject({
      ...input, object_type: "CHG", object_id: input.change_id, expected_version: 0,
      status, payload,
    });
    return { created: true, change };
  }

  changeGet(input) {
    return this.getObject({ ...input, object_type: "CHG", object_id: input.change_id });
  }

  changePut(input) {
    const current = this.#requireObject(input, "CHG", input.change_id);
    const status = requireStatus(input.status, CHANGE_STATUSES);
    assertChangeTransition(current.status, status);
    const payload = objectOrEmpty(input.payload, "payload");
    validateChangePayload(payload);
    return this.putObject({
      ...input, object_type: "CHG", object_id: input.change_id, status, payload,
    });
  }

  lifecycleGet(input) {
    const current = this.listObjects({ ...input, object_type: "LCV", status: "Current", limit: 2 });
    if (current.length > 1) {
      throw new DevStateError("CONFLICT", "multiple Current lifecycle views exist");
    }
    return current[0] || null;
  }

  lifecyclePut(input) {
    const lifecycleId = requireId(input.lifecycle_id, "lifecycle_id");
    if (!lifecycleId.startsWith("LCV-")) {
      throw new DevStateError("INVALID_ARGUMENT", "lifecycle_id must start with LCV-");
    }
    const status = requireStatus(input.status, LIFECYCLE_STATUSES);
    const existing = this.getObject({ ...input, object_type: "LCV", object_id: lifecycleId });
    if (existing) {
      assertLifecycleSupersession(existing.status, status);
      return this.putObject({
        ...input, object_type: "LCV", object_id: lifecycleId, status, payload: existing.payload,
      });
    }
    if (status !== "Current") {
      throw new DevStateError("INVALID_TRANSITION", "a new lifecycle view must start as Current");
    }

    return this.#transaction(() => {
      const current = this.listObjects({ ...input, object_type: "LCV", status: "Current", limit: 2 });
      if (current.length > 1) {
        throw new DevStateError("CONFLICT", "multiple Current lifecycle views exist");
      }
      const payload = objectOrEmpty(input.payload, "payload");
      validateLifecycleRoute(payload);
      if (current.length === 0) {
        if (input.supersedes_lifecycle_id !== undefined || input.supersedes_expected_version !== undefined) {
          throw new DevStateError("INVALID_ARGUMENT", "supersedes fields require a current lifecycle view");
        }
        return this.#putObjectInTransaction({
          ...input, object_type: "LCV", object_id: lifecycleId, status, payload,
        });
      }

      const previous = current[0];
      const supersedesId = requireId(input.supersedes_lifecycle_id, "supersedes_lifecycle_id");
      const supersedesVersion = requireVersion(input.supersedes_expected_version, "supersedes_expected_version");
      if (supersedesId !== previous.object_id || supersedesVersion !== previous.version) {
        throw new DevStateError("VERSION_CONFLICT", "supersedes lifecycle identity or version is stale", { current: previous });
      }
      this.#putObjectInTransaction({
        ...input, object_type: "LCV", object_id: previous.object_id,
        expected_version: previous.version, status: "Superseded",
        payload: { ...previous.payload, superseded_by: `${lifecycleId}@v1` },
      });
      return this.#putObjectInTransaction({
        ...input, object_type: "LCV", object_id: lifecycleId, expected_version: 0, status: "Current",
        payload: { ...payload, supersedes: [previous.state_uri] },
      });
    });
  }

  artifactPut(input) {
    const artifactType = requireId(input.artifact_type, "artifact_type").toUpperCase();
    assertCurrentResponsibility(input.payload?.owner, "owner");
    return this.putObject({
      ...input, object_type: "ARTIFACT", object_id: requireId(input.artifact_id, "artifact_id"),
      payload: { ...objectOrEmpty(input.payload, "payload"), artifact_type: artifactType },
    });
  }

  artifactList(input) {
    const artifactType = input.artifact_type === undefined ? undefined : requireId(input.artifact_type, "artifact_type").toUpperCase();
    return this.listObjects({ ...input, object_type: "ARTIFACT" }, { artifact_type: artifactType });
  }

  artifactGet(input) {
    const workspaceId = requireString(input.workspace_id, "workspace_id");
    const changeId = requireId(input.change_id, "change_id");
    const artifactId = requireId(input.artifact_id, "artifact_id");
    if (input.version === undefined) {
      return this.getObject({ workspace_id: workspaceId, change_id: changeId, object_type: "ARTIFACT", object_id: artifactId });
    }
    const version = requireVersion(input.version, "version");
    if (version === 0) throw new DevStateError("INVALID_ARGUMENT", "version must be positive");
    const row = this.db.prepare(`
      SELECT snapshot_json FROM audit_events
      WHERE workspace_id = ? AND change_id = ? AND object_type = 'ARTIFACT' AND object_id = ? AND to_version = ?
      ORDER BY sequence DESC LIMIT 1
    `).get(workspaceId, changeId, artifactId, version);
    return row ? JSON.parse(row.snapshot_json) : null;
  }

  workPrepare(input) {
    return this.#transaction(() => {
      const inputVersions = arrayOrEmpty(input.input_versions, "input_versions");
      const skill = requireString(input.skill, "skill");
      const lifecycleBinding = this.#lifecycleRouteBinding({ ...input, skill });
      assertRouteSkill(skill, "INVALID_ARGUMENT");
      const payload = {
        skill,
        ...lifecycleBinding,
        input_versions: inputVersions,
        input_fingerprint: digest(canonicalJson(inputVersions)),
        owned_paths: arrayOrEmpty(input.owned_paths, "owned_paths"),
        owned_artifacts: arrayOrEmpty(input.owned_artifacts, "owned_artifacts"),
        expected_outputs: arrayOrEmpty(input.expected_outputs, "expected_outputs"),
        constraints: objectOrEmpty(input.constraints, "constraints"),
        attempt: 0,
        agent_id: null,
      };
      const workItemId = requireId(input.work_item_id, "work_item_id");
      const current = this.getObject({ ...input, object_type: "WIT", object_id: workItemId });
      if (current) {
        throw new DevStateError("INVALID_TRANSITION", "work item " + workItemId + " already exists in " + current.status);
      }
      return this.#putObjectInTransaction({
        ...input, object_type: "WIT", object_id: workItemId,
        status: "Prepared", payload,
      });
    });
  }

  workGet(input) {
    return this.getObject({ ...input, object_type: "WIT", object_id: input.work_item_id });
  }

  workList(input) {
    return this.listObjects({ ...input, object_type: "WIT" });
  }

  workClaim(input) {
    return this.#transaction(() => {
      const current = this.#requireObject(input, "WIT", input.work_item_id);
      if (!new Set(["Prepared", "Blocked"]).has(current.status)) {
        throw new DevStateError("INVALID_TRANSITION", `cannot claim work item in ${current.status}`);
      }
      this.#assertCurrentRouteBinding(input, current);
      const agentId = requireString(input.agent_id, "agent_id");
      return this.#putObjectInTransaction({
        ...input, object_type: "WIT", object_id: input.work_item_id, status: "Running",
        payload: { ...current.payload, agent_id: agentId, attempt: (current.payload.attempt || 0) + 1, started_at: this.clock() },
      });
    });
  }

  workCancel(input) {
    return this.#transaction(() => {
      const current = this.#requireObject(input, "WIT", input.work_item_id);
      if (current.status !== "Prepared" && current.status !== "Blocked") {
        throw new DevStateError("INVALID_TRANSITION", `cannot cancel pending work item in ${current.status}; use work_complete for Running work`);
      }
      const reason = requireString(input.reason, "reason");
      const activeRuns = this.listObjects({
        ...input, object_type: "AGENT_RUN", status: "Running", limit: 1, after: undefined,
      }, { work_item_id: current.object_id });
      if (activeRuns.length) {
        throw new DevStateError("INVALID_TRANSITION", "cannot cancel pending work with an active agent run; reconcile its running state first");
      }
      const cancelledAt = this.clock();
      return this.#putObjectInTransaction({
        ...input, object_type: "WIT", object_id: current.object_id, status: "Cancelled",
        payload: {
          ...current.payload, completed_at: cancelledAt,
          cancellation: { cancelled_by: requireString(input.actor, "actor"), cancelled_at: cancelledAt, reason },
        },
      });
    });
  }

  workComplete(input) {
    return this.#transaction(() => {
      const current = this.#requireObject(input, "WIT", input.work_item_id);
      if (current.status !== "Running") throw new DevStateError("INVALID_TRANSITION", "cannot complete work item in " + current.status);
      const agentId = requireString(input.agent_id, "agent_id");
      if (current.payload.agent_id !== agentId) throw new DevStateError("AGENT_MISMATCH", "agent_id does not own this work item");
      const fingerprint = requireString(input.input_fingerprint, "input_fingerprint");
      if (current.payload.input_fingerprint !== fingerprint) {
        throw new DevStateError("STALE_INPUT", "work result input fingerprint does not match current work item");
      }
      const status = requireString(input.status, "status");
      if (!WORK_TERMINAL.has(status)) throw new DevStateError("INVALID_TRANSITION", "unsupported terminal status " + status);
      if (status === "Completed") {
        const priorFia = this.#assertCurrentRouteBinding(input, current, true);
        if (priorFia) assertFiaResult(input, priorFia);
      }
      const runs = this.#agentRunsForWork(input, input.work_item_id, agentId, "Running")
        .filter((run) => run.payload.input_fingerprint === fingerprint);
      if (status === "Completed" && runs.some((run) => run.payload.claim_version !== current.version)) {
        throw new DevStateError("STALE_CLAIM", "running agent records have an unverified claim; close without success before retrying");
      }
      const completedAt = this.clock();
      const completed = this.#putObjectInTransaction({
        ...input, object_type: "WIT", object_id: input.work_item_id, status,
        payload: {
          ...current.payload,
          outputs: arrayOrEmpty(input.outputs, "outputs"),
          evidence: arrayOrEmpty(input.evidence, "evidence"),
          result: objectOrEmpty(input.result, "result"),
          completed_at: completedAt,
        },
      });
      for (const run of runs) {
        this.#putObjectInTransaction({
          ...input,
          object_type: "AGENT_RUN",
          object_id: run.object_id,
          expected_version: run.version,
          status,
          payload: {
            ...run.payload, completed_at: completedAt, work_status: status,
            ...(run.payload.claim_version !== current.version ? {
              claim_cleanup: { work_claim_version: current.version, reason: "unverified run claim closed without success" },
            } : {}),
          },
        });
      }
      return completed;
    });
  }

  agentRunBind(input) {
    return this.#transaction(() => {
      const workItem = this.#requireObject(input, "WIT", input.work_item_id);
      if (workItem.status !== "Running") {
        throw new DevStateError("INVALID_TRANSITION", `cannot bind agent run to work item in ${workItem.status}`);
      }
      const agentId = requireString(input.agent_id, "agent_id");
      if (workItem.payload.agent_id !== agentId) {
        throw new DevStateError("AGENT_MISMATCH", "agent_id does not own this work item");
      }
      const inputFingerprint = requireString(input.input_fingerprint, "input_fingerprint");
      if (workItem.payload.input_fingerprint !== inputFingerprint) {
        throw new DevStateError("STALE_INPUT", "agent run input fingerprint does not match current work item");
      }
      const claimVersion = requireVersion(input.claim_version, "claim_version");
      if (claimVersion === 0) throw new DevStateError("INVALID_ARGUMENT", "claim_version must be positive");
      if (claimVersion !== workItem.version) {
        throw new DevStateError("STALE_CLAIM", "agent run claim_version does not match the current work claim", {
          claim_version: workItem.version,
        });
      }
      this.#assertCurrentRouteBinding(input, workItem);
      const runId = requireId(input.run_id || `RUN-${randomUUID()}`, "run_id");
      if (this.getObject({ ...input, object_type: "AGENT_RUN", object_id: runId })) {
        throw new DevStateError("INVALID_TRANSITION", "agent run identity already exists; use a new run_id for a new binding");
      }
      return this.#putObjectInTransaction({
        ...input, object_type: "AGENT_RUN", object_id: runId,
        status: requireStatus(input.status || "Running", new Set(["Running"]), "status"),
        payload: {
          agent_id: agentId,
          work_item_id: requireId(input.work_item_id, "work_item_id"),
          input_fingerprint: inputFingerprint,
          claim_version: claimVersion,
          attempt: workItem.payload.attempt,
          details: objectOrEmpty(input.details, "details"),
        },
      });
    });
  }

  agentRunList(input) {
    const workItemId = input.work_item_id === undefined ? undefined : requireId(input.work_item_id, "work_item_id");
    const agentId = input.agent_id === undefined ? undefined : requireString(input.agent_id, "agent_id");
    return this.listObjects({ ...input, object_type: "AGENT_RUN" }, { work_item_id: workItemId, agent_id: agentId });
  }

  #lifecycleRouteBinding(input) {
    const hasAnyRouteField = input.lifecycle_route_ref !== undefined
      || input.route_version !== undefined
      || input.node_id !== undefined;
    const current = this.lifecycleGet(input);
    if (!current && !hasAnyRouteField) {
      throw new DevStateError("INVALID_ARGUMENT", "Current lifecycle view and route binding are required to prepare work item");
    }
    const lifecycleRouteRef = requireString(input.lifecycle_route_ref, "lifecycle_route_ref");
    const routeVersion = requireVersion(input.route_version, "route_version");
    const nodeId = requireId(input.node_id, "node_id");
    if (!current) {
      throw new DevStateError("STALE_ROUTE", "lifecycle route binding was provided but no Current lifecycle view exists");
    }
    this.#assertRouteMatchesCurrent(input, current, { lifecycle_route_ref: lifecycleRouteRef, route_version: routeVersion, node_id: nodeId });
    return {
      lifecycle_route_ref: lifecycleRouteRef, route_version: routeVersion, node_id: nodeId,
      route_fingerprint: this.#routeFingerprint(current, nodeId),
    };
  }

  #assertCurrentRouteBinding(input, workItem, completing = false) {
    assertRouteSkill(workItem.payload.skill, "STALE_ROUTE");
    const binding = {
      lifecycle_route_ref: workItem.payload.lifecycle_route_ref,
      route_version: workItem.payload.route_version,
      node_id: workItem.payload.node_id,
    };
    if (binding.lifecycle_route_ref === undefined && binding.route_version === undefined && binding.node_id === undefined) {
      throw new DevStateError("STALE_ROUTE", "work item has no lifecycle route binding; replan it under the Current lifecycle view");
    }
    const current = this.lifecycleGet(input);
    if (!current) {
      throw new DevStateError("STALE_ROUTE", "work item route binding exists but no Current lifecycle view exists");
    }
    if (workItem.payload.route_fingerprint === undefined) {
      // Existing work items retain their strict version binding until replanned.
      this.#assertRouteMatchesCurrent({ ...input, skill: workItem.payload.skill }, current, binding);
    } else {
      const fingerprint = requireString(workItem.payload.route_fingerprint, "route_fingerprint");
      if (fingerprint !== this.#routeFingerprint(current, binding.node_id, workItem.payload.skill)) {
        throw new DevStateError("STALE_ROUTE", "work item route node or its dependencies changed; replan it under the Current lifecycle view");
      }
    }
    if (workItem.payload.skill === "dev-dsn") {
      const node = current.payload.route.find((item) => item?.node_id === binding.node_id);
      if (node.stage === "G3") this.#checkDesignInputs(current, node, workItem.payload);
      if (completing) designOutputs(node, arrayOrEmpty(input.outputs, "outputs"), "INVALID_ARGUMENT");
    }
    if (workItem.payload.skill === "dev-fia") {
      const node = current.payload.route.find((item) => item?.node_id === binding.node_id);
      if (node.stage === "G4") return this.#checkFiaInputs(current, node, workItem.payload);
    }
  }

  #checkDesignInputs(current, node, work) {
    const { workspace_id, change_id } = current;
    const sources = new Map(current.payload.route
      .filter((item) => item?.skill === "dev-dsn" && item.applicability === "Applicable")
      .map((item) => [item.node_id, item]));
    const checked = new Map();
    // Read the newest completion before checking its scope. Filtering by fingerprint
    // first could resurrect a superseded version when a route changes back.
    const latest = this.db.prepare(`
      SELECT snapshot_json FROM audit_events
      WHERE workspace_id = ? AND change_id = ? AND object_type = 'WIT'
        AND json_extract(snapshot_json, '$.status') = 'Completed'
        AND json_extract(snapshot_json, '$.payload.skill') = 'dev-dsn'
        AND json_extract(snapshot_json, '$.payload.node_id') = ?
      ORDER BY sequence DESC LIMIT 1
    `);
    const check = (target, inputs) => {
      for (const id of target.dependencies ?? []) {
        const source = sources.get(id);
        if (!source) continue;
        const stale = () => {
          throw new DevStateError("STALE_INPUT", `dev-dsn ${target.node_id} requires current design outputs of ${id}`);
        };
        if (!checked.has(id)) {
          const row = latest.get(workspace_id, change_id, id);
          const prior = row && JSON.parse(row.snapshot_json).payload;
          if (!prior || prior.route_fingerprint !== this.#routeFingerprint(current, id, source.skill)) stale();
          check(source, prior.input_versions);
          const refs = designOutputs(source, prior.outputs ?? [], "STALE_INPUT");
          for (const [key, ref] of refs) {
            const registered = this.artifactGet({ workspace_id, change_id, artifact_id: key });
            if (registered && (registered.payload.artifact_type !== key.split("-")[0]
                || key + "@v" + registered.version !== ref || ARTIFACT_INVALIDATION_STATUSES.has(registered.status))) stale();
          }
          checked.set(id, refs);
        }
        for (const [key, ref] of checked.get(id)) {
          const provided = inputs.filter((item) => typeof item === "string" && item.split("@")[0] === key);
          if (provided.length !== 1 || provided[0] !== ref) stale();
        }
      }
    };
    check(node, work.input_versions);
  }

  #checkFiaInputs(current, node, work) {
    // Audit order distinguishes successive candidates even when timestamps coincide.
    const latest = this.db.prepare(`
      SELECT json_extract(snapshot_json, '$.payload.outputs') AS outputs FROM audit_events
      WHERE workspace_id = ? AND change_id = ? AND object_type = 'WIT'
        AND json_extract(snapshot_json, '$.status') = 'Completed'
        AND json_extract(snapshot_json, '$.payload.route_fingerprint') IN (?, ?)
      ORDER BY sequence DESC LIMIT 1
    `);
    const inputs = new Set(Array.isArray(work.input_versions) ? work.input_versions : []);
    const { draft, products } = fiaSources(current.payload.route, node, "STALE_ROUTE",
      current.payload.protocol_version === "DEV-SUITE-8.0");
    const requireOutputs = (source, pattern) => {
      const fingerprint = this.#routeFingerprint(current, source.node_id, source.skill);
      // On recheck, the preceding reconciliation may have superseded the original draft.
      const previous = source === draft ? work.route_fingerprint ?? null : null;
      const row = latest.get(current.workspace_id, current.change_id, fingerprint, previous);
      const outputs = JSON.parse(row?.outputs ?? "[]");
      const refs = outputs.filter((ref) => typeof ref === "string" && pattern.test(ref));
      if (!refs.length || (source === draft && refs.length !== 1) || refs.some((ref) => !inputs.has(ref))) {
        throw new DevStateError("STALE_INPUT", `G4 dev-fia requires the latest completed outputs of ${source.node_id}`);
      }
      return refs;
    };
    const [reference] = requireOutputs(draft, FIA_REF);
    for (const impl of products) requireOutputs(impl, IMP_REF);
    return FIA_REF.exec(reference).groups;
  }

  #routeFingerprint(current, nodeId, skill) {
    const route = Array.isArray(current.payload.route) ? current.payload.route : [];
    const nodes = new Map();
    for (const node of route) {
      if (!node || typeof node.node_id !== "string") continue;
      if (nodes.has(node.node_id)) throw new DevStateError("STALE_ROUTE", "duplicate route node " + node.node_id);
      nodes.set(node.node_id, node);
    }
    const visited = new Set();
    const visiting = new Set();
    const closure = [];
    const visit = (id) => {
      if (visiting.has(id)) throw new DevStateError("STALE_ROUTE", "cyclic route dependency " + id);
      if (visited.has(id)) return;
      const node = nodes.get(id);
      if (!node) throw new DevStateError("STALE_ROUTE", "route dependency " + id + " is missing");
      assertRouteCapability(node, "STALE_ROUTE");
      if (node.skill === "dev-fia" && node.stage === "G4" && node.applicability !== "NotApplicable") {
        fiaSources(route, node, "STALE_ROUTE", current.payload.protocol_version === "DEV-SUITE-8.0");
      }
      visiting.add(id);
      const dependencies = Array.isArray(node.dependencies) ? node.dependencies : [];
      for (const dependency of dependencies) visit(dependency);
      visiting.delete(id);
      visited.add(id);
      closure.push({ ...node, dependencies: [...dependencies].sort() });
    };
    visit(requireId(nodeId, "node_id"));
    const node = nodes.get(nodeId);
    if (node.applicability === "NotApplicable") {
      throw new DevStateError("STALE_ROUTE", "target route node " + nodeId + " is NotApplicable");
    }
    // A legacy node without a Skill cannot establish a dev-dsn binding.
    const needsSkill = node.skill !== undefined || skill === "dev-dsn";
    if (skill !== undefined && needsSkill && node.skill !== skill) {
      throw new DevStateError("STALE_ROUTE", "route node " + nodeId + " changed skill");
    }
    return digest(canonicalJson(closure.sort((a, b) => a.node_id.localeCompare(b.node_id))));
  }

  #assertRouteMatchesCurrent(input, current, binding) {
    const lifecycleRouteRef = requireString(binding.lifecycle_route_ref, "lifecycle_route_ref");
    const routeVersion = requireVersion(binding.route_version, "route_version");
    const nodeId = requireId(binding.node_id, "node_id");
    if (routeVersion !== current.version) {
      throw new DevStateError("STALE_ROUTE", "route_version does not match the Current lifecycle view", { current });
    }
    const shortRef = current.object_id + "@v" + current.version;
    if (lifecycleRouteRef !== current.state_uri && lifecycleRouteRef !== shortRef) {
      throw new DevStateError("STALE_ROUTE", "lifecycle_route_ref does not match the Current lifecycle view", { current });
    }
    const route = Array.isArray(current.payload.route) ? current.payload.route : [];
    if (route.length === 0) {
      throw new DevStateError("STALE_ROUTE", "Current lifecycle view has no route nodes", { current });
    }
    const node = route.find((item) => item?.node_id === nodeId);
    if (!node) {
      throw new DevStateError("STALE_ROUTE", "node_id " + nodeId + " does not exist in the Current lifecycle route", { current });
    }
    if (node.skill !== undefined && node.skill !== input.skill) {
      throw new DevStateError("STALE_ROUTE", "node_id " + nodeId + " is bound to " + node.skill + ", not " + input.skill, { current });
    }
    this.#routeFingerprint(current, nodeId, input.skill);
  }

  #agentRunsForWork(input, workItemId, agentId, status) {
    const workspaceId = requireString(input.workspace_id, "workspace_id");
    const changeId = requireId(input.change_id, "change_id");
    const rows = this.db.prepare(`
      SELECT * FROM objects WHERE workspace_id = ? AND change_id = ? AND object_type = 'AGENT_RUN' AND status = ?
    `).all(workspaceId, changeId, requireString(status, "status"));
    const normalizedWorkItemId = requireId(workItemId, "work_item_id");
    const normalizedAgentId = requireString(agentId, "agent_id");
    return rows.map((row) => this.#objectEnvelope(row)).filter((item) => (
      item.payload.work_item_id === normalizedWorkItemId && item.payload.agent_id === normalizedAgentId
    ));
  }

  handoffPrepare(input) {
    const from = requireId(input.from, "from");
    const to = requireId(input.to, "to");
    assertHandoffResponsibilities({ from, to });
    if (from === to) throw new DevStateError("INVALID_ARGUMENT", "handoff from and to must differ");
    const protocolVersion = requireStatus(
      input.protocol_version === undefined ? "DEV-SUITE-8.1" : input.protocol_version,
      new Set(["DEV-SUITE-7.0", "DEV-SUITE-7.1", "DEV-SUITE-8.0", "DEV-SUITE-8.1"]), "protocol_version",
    );
    return this.#transaction(() => {
      const handoffId = requireId(input.handoff_id, "handoff_id");
      const current = this.handoffGet({ ...input, handoff_id: handoffId });
      if (current) {
        throw new DevStateError("INVALID_TRANSITION", "handoff " + handoffId + " already exists in " + current.status);
      }
      return this.#putObjectInTransaction({
        ...input, object_type: "HOF", object_id: handoffId, status: "Prepared",
        payload: {
          protocol_version: protocolVersion,
          from,
          to,
          reason: requireString(input.reason, "reason"),
          inputs: arrayOrEmpty(input.inputs, "inputs"),
          preserved_behavior: arrayOrEmpty(input.preserved_behavior, "preserved_behavior"),
          decisions: arrayOrEmpty(input.decisions, "decisions"),
          unresolved: arrayOrEmpty(input.unresolved, "unresolved"),
          invalidated: arrayOrEmpty(input.invalidated, "invalidated"),
          expected_outputs: arrayOrEmpty(input.expected_outputs, "expected_outputs"),
          entry_conditions: arrayOrEmpty(input.entry_conditions, "entry_conditions"),
        },
      });
    });
  }

  handoffGet(input) {
    return this.getObject({ ...input, object_type: "HOF", object_id: input.handoff_id });
  }

  handoffList(input) {
    return this.listObjects({ ...input, object_type: "HOF" });
  }

  handoffAcknowledge(input) {
    const current = this.#requireObject(input, "HOF", input.handoff_id);
    if (current.status !== "Prepared") {
      throw new DevStateError("INVALID_TRANSITION", `cannot acknowledge handoff in ${current.status}`);
    }
    assertHandoffResponsibilities(current.payload);
    return this.putObject({
      ...input, object_type: "HOF", object_id: input.handoff_id, status: "Acknowledged",
      payload: {
        ...current.payload,
        acknowledgement: {
          acknowledged_by: requireString(input.acknowledged_by, "acknowledged_by"),
          acknowledged_at: this.clock(),
          evidence: arrayOrEmpty(input.evidence, "evidence"),
        },
      },
    });
  }

  handoffTransition(input, status) {
    requireStatus(status, new Set(["Accepted", "Rejected"]));
    const current = this.#requireObject(input, "HOF", input.handoff_id);
    if (!new Set(["Prepared", "Acknowledged"]).has(current.status)) {
      throw new DevStateError("INVALID_TRANSITION", `cannot ${status.toLowerCase()} handoff in ${current.status}`);
    }
    if (status === "Accepted") assertHandoffResponsibilities(current.payload);
    const decisionEvidence = {
      reason: requireString(input.reason, "reason"),
      evidence: arrayOrEmpty(input.evidence, "evidence"),
    };
    const decision = status === "Accepted"
      ? {
        accepted_by: requireString(input.accepted_by, "accepted_by"),
        accepted_at: this.clock(),
        ...decisionEvidence,
      }
      : {
        rejected_by: requireString(input.rejected_by, "rejected_by"),
        rejected_at: this.clock(),
        ...decisionEvidence,
      };
    return this.putObject({
      ...input, object_type: "HOF", object_id: input.handoff_id, status,
      payload: { ...current.payload, [status === "Accepted" ? "acceptance" : "rejection"]: decision },
    });
  }

  handoffSupersede(input) {
    const current = this.#requireObject(input, "HOF", input.handoff_id);
    if (current.status === "Superseded") {
      throw new DevStateError("INVALID_TRANSITION", "handoff is already superseded");
    }
    return this.putObject({
      ...input, object_type: "HOF", object_id: input.handoff_id, status: "Superseded",
      payload: {
        ...current.payload,
        supersession: {
          superseded_by: requireString(input.superseded_by, "superseded_by"),
          superseded_at: this.clock(),
          reason: requireString(input.reason, "reason"),
          evidence: arrayOrEmpty(input.evidence, "evidence"),
        },
      },
    });
  }

  applyInvalidation(input) {
    const targets = arrayOrEmpty(input.targets, "targets");
    if (targets.length === 0) throw new DevStateError("INVALID_ARGUMENT", "targets must not be empty");
    return this.#transaction(() => {
      const invalidationId = requireId(input.invalidation_id, "invalidation_id");
      const changed = targets.map((target) => {
        const current = this.#requireObject(input, target.object_type, target.object_id);
        const objectType = requireId(target.object_type, "target.object_type").toUpperCase();
        const newStatus = requireString(target.new_status, "target.new_status");
        assertInvalidationTransition(current, newStatus);
        const targetReason = requireString(target.reason, "target.reason");
        return this.#putObjectInTransaction({
          ...input,
          object_type: objectType,
          object_id: target.object_id,
          expected_version: requireVersion(target.expected_version, "target.expected_version"),
          status: newStatus,
          payload: {
            ...current.payload,
            invalidated_by: invalidationId,
            invalidation_reason: targetReason,
            ...(objectType === "HOF" ? {
              supersession: {
                superseded_by: requireString(input.actor, "actor"),
                superseded_at: this.clock(),
                reason: targetReason,
                evidence: [`${invalidationId}@v${requireVersion(input.expected_version) + 1}`],
              },
            } : {}),
          },
        });
      });
      const record = this.#putObjectInTransaction({
        ...input, object_type: "INVALIDATION", object_id: invalidationId,
        status: "Applied", payload: { reason: requireString(input.reason, "reason"), targets: changed.map((item) => item.state_uri) },
      });
      return { invalidation: record, targets: changed };
    });
  }

  promotionPrepare(input) {
    return this.putObject({
      ...input, object_type: "PROMOTION", object_id: requireId(input.promotion_id, "promotion_id"), status: "Prepared",
      payload: {
        source_ref: requireString(input.source_ref, "source_ref"),
        target_path: requireString(input.target_path, "target_path"),
        expected_hash: input.expected_hash?.trim() || null,
        authorization_required: true,
        writes_project: false,
      },
    });
  }

  promotionConfirm(input) {
    const current = this.#requireObject(input, "PROMOTION", input.promotion_id);
    if (current.status !== "Prepared") throw new DevStateError("INVALID_TRANSITION", `cannot confirm promotion in ${current.status}`);
    const actualPath = requireString(input.actual_path, "actual_path");
    if (canonicalPath(actualPath) !== canonicalPath(current.payload.target_path)) {
      throw new DevStateError("PROMOTION_MISMATCH", "actual_path does not match the prepared target_path");
    }
    const actualHash = requireString(input.actual_hash, "actual_hash");
    if (current.payload.expected_hash && current.payload.expected_hash !== actualHash) {
      throw new DevStateError("PROMOTION_MISMATCH", "actual_hash does not match the prepared expected_hash");
    }
    return this.putObject({
      ...input, object_type: "PROMOTION", object_id: input.promotion_id, status: "Confirmed",
      payload: {
        ...current.payload,
        actual_path: actualPath,
        actual_hash: actualHash,
        confirmed_by: requireString(input.confirmed_by, "confirmed_by"),
        confirmed_at: this.clock(),
        evidence: arrayOrEmpty(input.evidence, "evidence"),
        writes_project: false,
      },
    });
  }

  archiveChange(input) {
    const current = this.#requireObject(input, "CHG", input.change_id);
    if (!CHANGE_ARCHIVABLE.has(current.status)) {
      throw new DevStateError("INVALID_TRANSITION", `cannot archive change in ${current.status}`);
    }
    return this.putObject({
      ...input, object_type: "CHG", object_id: input.change_id, status: current.status,
      payload: {
        ...current.payload,
        archival: {
          archived_by: requireString(input.archived_by, "archived_by"),
          archived_at: this.clock(),
          reason: requireString(input.reason, "reason"),
        },
      },
    });
  }

  auditList(input) {
    const workspaceId = requireString(input.workspace_id, "workspace_id");
    const changeId = requireId(input.change_id, "change_id");
    const limit = input.limit ?? 100;
    if (!Number.isInteger(limit) || limit < 1 || limit > 500) throw new DevStateError("INVALID_ARGUMENT", "limit must be between 1 and 500");
    return this.db.prepare(`
      SELECT * FROM audit_events WHERE workspace_id = ? AND change_id = ? ORDER BY sequence DESC LIMIT ?
    `).all(workspaceId, changeId, limit).map((row) => ({ ...row, snapshot: JSON.parse(row.snapshot_json), snapshot_json: undefined }));
  }

  #requireObject(input, objectType, objectId) {
    const current = this.getObject({ ...input, object_type: objectType, object_id: objectId });
    if (!current) throw new DevStateError("NOT_FOUND", `${objectType}/${objectId} does not exist`);
    return current;
  }
}
