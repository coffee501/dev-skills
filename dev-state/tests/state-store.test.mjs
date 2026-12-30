import assert from "node:assert/strict";
import { existsSync, linkSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { DatabaseSync } from "node:sqlite";
import { DevStateError, StateStore, resolveStateHome } from "../server/state-store.mjs";

function fixture() {
  const root = mkdtempSync(join(tmpdir(), "dev-state-test-"));
  const project = join(root, "project");
  const stateHome = join(root, "external-state");
  const store = new StateStore({ stateHome, clock: () => "2026-08-20T00:00:00.000Z" });
  const workspace = store.resolveWorkspace({ project_path: project, display_name: "project" });
  const common = { workspace_id: workspace.workspace_id, change_id: "CHG-001", actor: "dev-orch", source: "test" };
  return {
    root, project, stateHome, store, workspace, common,
    close() { store.close(); rmSync(root, { recursive: true, force: true }); },
  };
}

let routeCounter = 0;

function routeNode(id, stage, skill, dependencies = [], extra = {}) {
  return {
    node_id: id, stage, skill, applicability: "Applicable", dependencies,
    entry_conditions: [], expected_outputs: [], stop_conditions: [], ...extra,
  };
}

function prepareRoute(fx, skill, nodeId = `${skill}-node`, stage) {
  routeCounter += 1;
  const lifecycleId = `LCV-WIT-${routeCounter}`;
  const lcv = fx.store.lifecyclePut({
    ...fx.common, lifecycle_id: lifecycleId, expected_version: 0, status: "Current",
    payload: stage === undefined
      ? { route: [{ node_id: nodeId, skill, dependencies: [] }] }
      : { protocol_version: "DEV-SUITE-8.1", route: [routeNode(nodeId, stage, skill)] },
  });
  return { lifecycle_route_ref: `${lifecycleId}@v${lcv.version}`, route_version: lcv.version, node_id: nodeId };
}
test("state home never defaults to the project", () => {
  assert.equal(resolveStateHome({ DEV_SKILLS_STATE_HOME: "D:/state" }, "win32", "C:/Users/test"), "D:\\state");
  assert.equal(resolveStateHome({ CLAUDE_PLUGIN_DATA: "D:/plugin-data" }, "win32", "C:/Users/test"), "D:\\plugin-data\\dev-state");
  assert.equal(resolveStateHome({ LOCALAPPDATA: "D:/local" }, "win32", "C:/Users/test"), "D:\\local\\dev-skills\\state");
  assert.equal(resolveStateHome({ XDG_STATE_HOME: "/var/user-state" }, "linux", "/home/test"), "/var/user-state/dev-skills");
});

test("state store rejects a configured state directory inside the project", () => {
  const root = mkdtempSync(join(tmpdir(), "dev-state-boundary-"));
  const project = join(root, "project");
  const stateHome = join(project, ".state");
  try {
    assert.throws(
      () => new StateStore({ stateHome, projectRoot: project }),
      (error) => error instanceof DevStateError && error.code === "STATE_INSIDE_PROJECT",
    );
    assert.equal(existsSync(stateHome), false);
  } finally { rmSync(root, { recursive: true, force: true }); }
});

test("state store rejects missing descendants of a junction into the project before creating files", () => {
  const root = mkdtempSync(join(tmpdir(), "dev-state-junction-boundary-"));
  const project = join(root, "project");
  const alias = join(root, "external-alias");
  const stateHome = join(alias, "missing", "nested-state");
  let store;
  try {
    mkdirSync(project);
    symlinkSync(project, alias, process.platform === "win32" ? "junction" : "dir");
    assert.throws(() => { store = new StateStore({ stateHome, projectRoot: project }); },
      (error) => error instanceof DevStateError && error.code === "STATE_INSIDE_PROJECT");
    assert.equal(existsSync(join(project, "missing")), false);
  } finally { store?.close(); rmSync(root, { recursive: true, force: true }); }
});

test("missing state paths under an external junction remain usable", () => {
  const root = mkdtempSync(join(tmpdir(), "dev-state-junction-external-"));
  const project = join(root, "project");
  const external = join(root, "external");
  const alias = join(root, "external-alias");
  const stateHome = join(alias, "missing", "nested-state");
  let store;
  try {
    mkdirSync(project);
    mkdirSync(external);
    symlinkSync(external, alias, process.platform === "win32" ? "junction" : "dir");
    store = new StateStore({ stateHome, projectRoot: project });
    store.resolveWorkspace({ project_path: project });
    assert.equal(realpathSync.native(store.databasePath), realpathSync.native(join(external, "missing", "nested-state", "dev-state.db")));
    assert.equal(existsSync(join(project, "missing")), false);
  } finally { store?.close(); rmSync(root, { recursive: true, force: true }); }
});

test("state path checks fail closed on a dangling junction before creating its target", () => {
  const root = mkdtempSync(join(tmpdir(), "dev-state-junction-dangling-"));
  const project = join(root, "project");
  const missingTarget = join(project, "missing-target");
  const alias = join(root, "dangling-alias");
  let store;
  try {
    mkdirSync(project);
    symlinkSync(missingTarget, alias, process.platform === "win32" ? "junction" : "dir");
    assert.throws(() => { store = new StateStore({ stateHome: join(alias, "state"), projectRoot: project }); });
    assert.equal(existsSync(missingTarget), false);
  } finally { store?.close(); rmSync(root, { recursive: true, force: true }); }
});

for (const targetExists of [true, false]) {
  for (const projectKnown of [true, false]) {
    test(`state database rejects ${targetExists ? "existing-target" : "dangling"} file links before opening (project known: ${projectKnown})`, () => {
      const root = mkdtempSync(join(tmpdir(), "dev-state-database-link-"));
      const project = join(root, "project");
      const stateHome = join(root, "external-state");
      const target = join(project, "target.db");
      let store;
      try {
        mkdirSync(project);
        mkdirSync(stateHome);
        if (targetExists) {
          const initial = new DatabaseSync(target);
          try { initial.exec("CREATE TABLE sentinel(value TEXT); INSERT INTO sentinel VALUES ('preserve');"); }
          finally { initial.close(); }
        }
        const original = targetExists ? readFileSync(target) : null;
        const projectFiles = readdirSync(project);
        symlinkSync(target, join(stateHome, "dev-state.db"), "file");
        assert.throws(() => {
          store = new StateStore({ stateHome, projectRoot: projectKnown ? project : null });
        }, (error) => error instanceof DevStateError && error.code === "STATE_DATABASE_LINK");
        assert.deepEqual(readdirSync(project), projectFiles);
        if (targetExists) assert.deepEqual(readFileSync(target), original);
        else assert.equal(existsSync(target), false);
        assert.deepEqual(readdirSync(stateHome), ["dev-state.db"]);
      } finally { store?.close(); rmSync(root, { recursive: true, force: true }); }
    });
  }
}

for (const suffix of ["", "-wal", "-shm", "-journal"]) {
  const aliases = suffix ? ["symlink", "dangling", "hardlink"] : ["hardlink"];
  for (const alias of aliases) {
    for (const projectKnown of [true, false]) {
      test(`SQLite ${suffix || "main"} rejects ${alias} before writes (project known: ${projectKnown})`, () => {
        const root = mkdtempSync(join(tmpdir(), "dev-state-storage-alias-"));
        const project = join(root, "project");
        const stateHome = join(root, "external-state");
        const databasePath = join(stateHome, "dev-state.db");
        const target = join(project, "preserve.bin");
        let store;
        try {
          mkdirSync(project);
          mkdirSync(stateHome);
          if (suffix) {
            const initial = new StateStore({ stateHome, projectRoot: project });
            initial.close();
          }
          if (alias !== "dangling") writeFileSync(target, suffix ? "preserve project bytes" : "");
          const original = alias === "dangling" ? null : readFileSync(target);
          const originalDatabase = suffix ? readFileSync(databasePath) : null;
          const aliasedPath = `${databasePath}${suffix}`;
          if (alias === "hardlink") linkSync(target, aliasedPath);
          else symlinkSync(target, aliasedPath, "file");
          const projectFiles = readdirSync(project);
          const stateFiles = readdirSync(stateHome);
          assert.throws(() => {
            store = new StateStore({ stateHome, projectRoot: projectKnown ? project : null });
          }, (error) => error instanceof DevStateError && error.code === (
            alias === "hardlink" ? "STATE_DATABASE_HARDLINK" : "STATE_DATABASE_LINK"
          ));
          assert.deepEqual(readdirSync(project), projectFiles);
          assert.deepEqual(readdirSync(stateHome), stateFiles);
          if (original) assert.deepEqual(readFileSync(target), original);
          else assert.equal(existsSync(target), false);
          if (originalDatabase) assert.deepEqual(readFileSync(databasePath), originalDatabase);
        } finally { store?.close(); rmSync(root, { recursive: true, force: true }); }
      });
    }
  }
  test(`SQLite ${suffix || "main"} rejects non-file storage leaves before opening`, () => {
    const root = mkdtempSync(join(tmpdir(), "dev-state-storage-type-"));
    const stateHome = join(root, "state");
    let store;
    try {
      mkdirSync(stateHome);
      mkdirSync(join(stateHome, `dev-state.db${suffix}`));
      assert.throws(() => { store = new StateStore({ stateHome }); },
        (error) => error instanceof DevStateError && error.code === "STATE_DATABASE_FILE");
      assert.deepEqual(readdirSync(stateHome), [`dev-state.db${suffix}`]);
    } finally { store?.close(); rmSync(root, { recursive: true, force: true }); }
  });
}

test("workspace resolution rechecks hard-linked database identity before writing", () => {
  const root = mkdtempSync(join(tmpdir(), "dev-state-recheck-"));
  const stateHome = join(root, "state");
  const project = join(root, "project");
  const target = join(project, "aliased.db");
  let store;
  try {
    mkdirSync(project);
    store = new StateStore({ stateHome });
    linkSync(store.databasePath, target);
    const original = readFileSync(target);
    assert.throws(() => store.resolveWorkspace({ project_path: project }),
      (error) => error instanceof DevStateError && error.code === "STATE_DATABASE_HARDLINK");
    assert.deepEqual(readFileSync(target), original);
    assert.equal(store.db.prepare("SELECT count(*) AS count FROM workspaces").get().count, 0);
  } finally { store?.close(); rmSync(root, { recursive: true, force: true }); }
});

test("workspace resolution rechecks SQLite companion aliases before writing", () => {
  const root = mkdtempSync(join(tmpdir(), "dev-state-sidecar-recheck-"));
  const stateHome = join(root, "state");
  const project = join(root, "project");
  const target = join(project, "preserve.bin");
  let store;
  try {
    mkdirSync(project);
    writeFileSync(target, "preserve project bytes");
    store = new StateStore({ stateHome });
    symlinkSync(target, `${store.databasePath}-journal`, "file");
    const original = readFileSync(target);
    assert.throws(() => store.resolveWorkspace({ project_path: project }),
      (error) => error instanceof DevStateError && error.code === "STATE_DATABASE_LINK");
    assert.deepEqual(readFileSync(target), original);
    assert.equal(store.db.prepare("SELECT count(*) AS count FROM workspaces").get().count, 0);
  } finally { store?.close(); rmSync(root, { recursive: true, force: true }); }
});

test("ordinary external WAL files allow simultaneous connections and reopening", () => {
  const root = mkdtempSync(join(tmpdir(), "dev-state-wal-regular-"));
  const stateHome = join(root, "state");
  const project = join(root, "project");
  let store;
  let peer;
  try {
    mkdirSync(project);
    store = new StateStore({ stateHome, projectRoot: project });
    assert.equal(existsSync(`${store.databasePath}-wal`), true);
    assert.equal(existsSync(`${store.databasePath}-shm`), true);
    peer = new StateStore({ stateHome, projectRoot: project });
    const workspace = peer.resolveWorkspace({ project_path: project });
    assert.equal(store.resolveWorkspace({ project_path: project }).workspace_id, workspace.workspace_id);
    peer.close();
    peer = undefined;
    store.close();
    store = undefined;
    assert.equal(existsSync(join(stateHome, "dev-state.db-wal")), false);
    assert.equal(existsSync(join(stateHome, "dev-state.db-shm")), false);
    store = new StateStore({ stateHome, projectRoot: project });
    assert.equal(store.resolveWorkspace({ project_path: project }).workspace_id, workspace.workspace_id);
    assert.deepEqual(readdirSync(project), []);
  } finally { peer?.close(); store?.close(); rmSync(root, { recursive: true, force: true }); }
});

test("regular external databases reopen with existing state intact", () => {
  const root = mkdtempSync(join(tmpdir(), "dev-state-database-regular-"));
  const stateHome = join(root, "external-state");
  const project = join(root, "project");
  let store;
  try {
    mkdirSync(project);
    store = new StateStore({ stateHome, projectRoot: project });
    const workspace = store.resolveWorkspace({ project_path: project });
    const common = { workspace_id: workspace.workspace_id, change_id: "CHG-PRESERVE", actor: "test", source: "test" };
    const original = store.changeGetOrCreate({ ...common, payload: { objective: "preserve state" } }).change;
    store.close();
    store = new StateStore({ stateHome, projectRoot: project });
    assert.equal(store.resolveWorkspace({ project_path: project }).workspace_id, workspace.workspace_id);
    assert.deepEqual(store.changeGet(common), original);
  } finally { store?.close(); rmSync(root, { recursive: true, force: true }); }
});

test("workspace, CHG, LCV and audit state stay external", () => {
  const fx = fixture();
  try {
    assert.ok(fx.workspace.workspace_id.startsWith("WS-"));
    assert.ok(fx.store.databasePath.startsWith(fx.stateHome));
    assert.equal(existsSync(fx.project), false);

    const change = fx.store.changeGetOrCreate({ ...fx.common, payload: { objective: "deliver" } });
    assert.equal(change.created, true);
    assert.equal(change.change.version, 1);
    assert.equal(fx.store.changeGet(fx.common).object_id, "CHG-001");
    assert.match(change.change.state_uri, /^devstate:\/\/workspace\/WS-/);

    const lcv = fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-001", expected_version: 0, status: "Current", payload: { route: ["dev-req"] },
    });
    assert.equal(lcv.version, 1);
    assert.deepEqual(fx.store.lifecycleGet(fx.common).payload.route, ["dev-req"]);
    assert.equal(fx.store.auditList(fx.common).length, 2);
    assert.equal(existsSync(fx.project), false);
  } finally { fx.close(); }
});

test("8.1 lifecycle write rejects invalid route topology before persistence", () => {
  const fx = fixture();
  try {
    const base = {
      ...fx.common, lifecycle_id: "LCV-STRICT", expected_version: 0, status: "Current",
    };
    assert.throws(
      () => fx.store.lifecyclePut({
        ...base, payload: { protocol_version: "DEV-SUITE-8.1", route: [
          { node_id: "a", stage: "G1", skill: "dev-req", applicability: "Applicable",
            dependencies: ["missing"], entry_conditions: [], expected_outputs: ["REQ"], stop_conditions: [] },
        ] },
      }),
      (error) => error instanceof DevStateError && error.code === "INVALID_ROUTE",
    );
    assert.equal(fx.store.lifecycleGet(fx.common), null);
    assert.throws(
      () => fx.store.lifecyclePut({
        ...base, payload: { route: [routeNode("requirements", "G1", "dev-req")] },
      }),
      (error) => error instanceof DevStateError && error.code === "INVALID_ROUTE",
    );
    assert.throws(
      () => fx.store.lifecyclePut({
        ...base, payload: { protocol_version: "DEV-SUITE-8.1",
          route: [routeNode("build", "G4", "dev-impl")] },
      }),
      (error) => error instanceof DevStateError && error.code === "INVALID_ROUTE",
    );
    assert.throws(
      () => fx.store.lifecyclePut({
        ...base, payload: { protocol_version: "DEV-SUITE-8.1",
          route: [routeNode("probe", "G3", "dev-impl", [], {
            route_kind: "design-probe", design_refs: ["DVAL-001@v1"],
            expected_outputs: ["probe-evidence"],
          })] },
      }),
      (error) => error instanceof DevStateError && error.code === "INVALID_ROUTE",
    );
    const route = [
      routeNode("probe", "G3", "dev-impl", [], {
        route_kind: "design-probe", design_refs: ["DVAL-001@v1", "DEC-X"],
        expected_outputs: ["probe-evidence"],
      }),
      routeNode("validate", "G3", "dev-val", ["probe"], {
        route_kind: "design-validation", design_refs: ["DVAL-001@v2", "DEC-X"],
        expected_outputs: ["EVD", "RUN"],
      }),
    ];
    const save = () => fx.store.lifecyclePut({
      ...base, payload: { protocol_version: "DEV-SUITE-8.1", route },
    });
    assert.throws(save, (error) => error instanceof DevStateError && error.code === "INVALID_ROUTE");
    route[1].design_refs = ["DVAL-001@v1"];
    const valid = save();
    assert.equal(valid.version, 1);
  } finally { fx.close(); }
});

test("8.1 CHG write rejects LCV-owned route fields", () => {
  const fx = fixture();
  try {
    assert.throws(
      () => fx.store.changeGetOrCreate({
        ...fx.common, payload: { protocol_version: "DEV-SUITE-8.1", route: [] },
      }),
      (error) => error instanceof DevStateError && error.code === "INVALID_ARGUMENT",
    );
    assert.equal(fx.store.changeGet(fx.common), null);
  } finally { fx.close(); }
});

test("older CHG summaries preserve stage labels but cannot introduce an invalid design node", () => {
  const fx = fixture();
  try {
    const protocol_version = "DEV-SUITE-8.0";
    const { change } = fx.store.changeGetOrCreate({
      ...fx.common, payload: { protocol_version, route: ["G3"] },
    });
    for (const node of ["dev-dsn", { skill: "dev-dsn", stage: "G4" }, { skill: "dev-lld", stage: "G3" }]) {
      assert.throws(() => fx.store.changePut({
        ...fx.common, status: "Active", expected_version: change.version,
        payload: { protocol_version, route: [node] },
      }), { code: "INVALID_ARGUMENT" });
    }
    assert.deepEqual(fx.store.changeGet(fx.common), change);
    assert.equal(fx.store.auditList(fx.common).length, 1);
  } finally { fx.close(); }
});

test("dev-dsn can execute G2 or G3 alone, or both as distinct work items", () => {
  const fx = fixture();
  try {
    for (const protocol_version of ["DEV-SUITE-8.0", "DEV-SUITE-8.1"]) {
      for (const stages of [["G2"], ["G3"], ["G2", "G3"]]) {
        const common = { ...fx.common, change_id: `CHG-${protocol_version}-${stages.join("-")}` };
        const route = stages.map((stage, index) => routeNode(stage, stage, "dev-dsn", stages.slice(0, index)));
        const lcv = fx.store.lifecyclePut({
          ...common, lifecycle_id: "LCV-DESIGN", expected_version: 0, status: "Current",
          payload: { protocol_version, route },
        });
        assert.deepEqual(lcv.payload.route, route);
        for (const node_id of stages) {
          const work = { ...common, work_item_id: `WIT-${node_id}`, agent_id: "designer" };
          const prepared = fx.store.workPrepare({
            ...work, skill: "dev-dsn", lifecycle_route_ref: lcv.state_uri, route_version: lcv.version,
            node_id, expected_version: 0,
          });
          const running = fx.store.workClaim({ ...work, expected_version: prepared.version });
          const completed = fx.store.workComplete({
            ...work, input_fingerprint: running.payload.input_fingerprint,
            status: "Completed", expected_version: running.version,
          });
          assert.equal(completed.payload.node_id, node_id);
          assert.equal(completed.status, "Completed");
        }
      }
    }
  } finally { fx.close(); }
});

function designReplay(fx, route, common = fx.common, protocol_version = "DEV-SUITE-8.1") {
  const previous = fx.store.lifecycleGet(common);
  const lcv = fx.store.lifecyclePut({
    ...common, lifecycle_id: previous ? previous.object_id + "-next" : "LCV-DESIGN",
    supersedes_lifecycle_id: previous?.object_id, supersedes_expected_version: previous?.version,
    expected_version: 0, status: "Current", payload: { protocol_version, route },
  });
  return (node_id, input_versions = [], id = node_id) => {
    const work = { ...common, work_item_id: "WIT-" + id, agent_id: node_id };
    const prepared = fx.store.workPrepare({
      ...work, skill: route.find((node) => node.node_id === node_id).skill,
      lifecycle_route_ref: lcv.state_uri, route_version: lcv.version, node_id, input_versions, expected_version: 0,
    });
    return () => {
      const running = fx.store.workClaim({ ...work, expected_version: prepared.version });
      const claim = { ...work, input_fingerprint: running.payload.input_fingerprint };
      return {
        bind: () => fx.store.agentRunBind({ ...claim, claim_version: running.version, expected_version: 0 }),
        finish: (outputs, status = "Completed") =>
          fx.store.workComplete({ ...claim, expected_version: running.version, outputs, status }),
      };
    };
  };
}

test("dev-dsn binds each G3 module to G2 and joins only the declared completed modules", () => {
  const fx = fixture();
  try {
    const route = [
      routeNode("requirements", "G1", "dev-req"),
      routeNode("tests", "G1", "dev-test", ["requirements"]),
      routeNode("arch", "G2", "dev-dsn", ["requirements"], { expected_outputs: ["DEC", "MOD"] }),
      routeNode("records", "G3", "dev-dsn", ["arch"], { expected_outputs: ["DET-records", "API"] }),
      routeNode("metrics", "G3", "dev-dsn", ["arch"], { expected_outputs: ["DET-metrics"] }),
      routeNode("summary", "G3", "dev-dsn", ["records", "metrics"]),
      routeNode("independent", "G3", "dev-dsn", ["requirements"]),
    ];
    for (const protocol of ["DEV-SUITE-8.0", "DEV-SUITE-8.1"]) {
      const common = { ...fx.common, change_id: "CHG-" + protocol };
      const prepare = designReplay(fx, route, common, protocol);
      const base = ["DEC-core@v2", "MOD-records@v1"];
      const records = prepare("records", ["AC-1@v1", ...base]);
      const arch = prepare("arch")();
      const tests = prepare("tests")();
      assert.throws(records, { code: "STALE_INPUT" });
      prepare("independent")().finish(["DET-other@v1"]);
      arch.finish([...base, "notes.md"]);
      for (const [index, refs] of [
        [], [base[0]], ["DEC-core", base[1]], ["DEC-core@v1", base[1]], [...base, "DEC-core@v1"],
      ].entries()) {
        assert.throws(prepare("records", refs, "wrong-" + index), { code: "STALE_INPUT" });
      }
      const first = records();
      const second = prepare("metrics", base)();
      const refs = ["DET-records@v1", "API-list@v3", "DET-metrics@v1"];
      const summary = prepare("summary", refs);
      first.finish(refs.slice(0, 2));
      assert.throws(summary, { code: "STALE_INPUT" });
      assert.equal(fx.store.workGet({ ...common, work_item_id: "WIT-metrics" }).status, "Running");
      second.finish(refs.slice(2));
      assert.throws(prepare("summary", [refs[0], refs[2]], "no-api"), { code: "STALE_INPUT" });
      assert.equal(summary().finish(["DET-all@v1"]).status, "Completed");
      assert.equal(tests.finish(["TC-1@v1"]).status, "Completed");
    }
  } finally { fx.close(); }
});

test("dev-dsn rechecks latest versions on claim, run binding and success including upstream G3 inputs", () => {
  const fx = fixture();
  try {
    const prepare = designReplay(fx, [
      routeNode("arch", "G2", "dev-dsn", [], { expected_outputs: ["DEC"] }),
      routeNode("module", "G3", "dev-dsn", ["arch"], { expected_outputs: ["DET"] }),
      routeNode("consumer", "G3", "dev-dsn", ["module"]),
    ]);
    const original = ["DEC-core@v1"];
    const updated = ["DEC-core@v2"];
    const detail = ["DET-module@v1"];
    prepare("arch")().finish(original);
    prepare("module", original)().finish(detail);
    const pending = prepare("module", original, "pending");
    const active = prepare("consumer", detail)();
    active.bind();
    prepare("arch", [], "revision")().finish(updated);
    const before = fx.store.auditList(fx.common);
    assert.throws(pending, { code: "STALE_INPUT" });
    assert.throws(active.bind, { code: "STALE_INPUT" });
    assert.throws(() => active.finish(["DET-final@v1"]), { code: "STALE_INPUT" });
    assert.deepEqual(fx.store.auditList(fx.common), before);
    assert.equal(active.finish([], "Blocked").status, "Blocked");
    assert.equal(fx.store.agentRunList(fx.common)[0].status, "Blocked");
    assert.throws(prepare("consumer", [...updated, ...detail], "stale"), { code: "STALE_INPUT" });
    prepare("module", updated, "rework")().finish(["DET-module@v2"]);
    assert.throws(prepare("consumer", detail, "old"), { code: "STALE_INPUT" });
    const fresh = prepare("consumer", ["DET-module@v2"], "fresh")();
    assert.equal(fresh.finish(["DET-final@v2"]).status, "Completed");
  } finally { fx.close(); }
});

test("dev-dsn rejects incomplete source records and invalidated or superseded registered versions", () => {
  const fx = fixture();
  try {
    const prepare = designReplay(fx, [
      routeNode("arch", "G2", "dev-dsn", [], { expected_outputs: ["DEC", "MOD-records"] }),
      routeNode("skip", "G2", "dev-dsn", [], { applicability: "NotApplicable", applicability_reason: "out of scope" }),
      routeNode("records", "G3", "dev-dsn", ["arch", "skip"]),
    ]);
    const refs = ["DEC-core@v1", "MOD-records@v1"];
    const claim = prepare("records", refs);
    for (const [index, outputs] of [
      [], ["REQ-1@v1"], [refs[0]], [refs[0], "MOD-other@v1"], [refs[0], "MOD-records@v0"],
    ].entries()) {
      const bad = prepare("arch", [], "bad-" + index)();
      assert.throws(() => bad.finish(outputs), { code: "INVALID_ARGUMENT" });
      assert.equal(bad.finish([], "Blocked").status, "Blocked");
      assert.throws(claim, { code: "STALE_INPUT" });
    }
    const artifact = { ...fx.common, artifact_id: "DEC-core", artifact_type: "DEC", status: "Accepted" };
    fx.store.artifactPut({ ...artifact, expected_version: 0 });
    prepare("arch")().finish(refs);
    const active = claim();
    fx.store.artifactPut({ ...artifact, expected_version: 1 });
    assert.throws(() => active.finish([]), { code: "STALE_INPUT" });
    assert.equal(active.finish([], "Cancelled").status, "Cancelled");
    fx.store.artifactPut({ ...artifact, expected_version: 2, status: "Stale" });
    const stale = ["DEC-core@v3", refs[1]];
    prepare("arch", [], "stale")().finish(stale);
    assert.throws(prepare("records", stale, "retry"), { code: "STALE_INPUT" });
  } finally { fx.close(); }
});

test("dev-dsn checks declared module outputs before completion without requiring an extra G2", () => {
  const fx = fixture();
  try {
    const detail = routeNode("detail", "G3", "dev-dsn", [], { expected_outputs: ["DET-007", "DET-008", "API"] });
    const prepare = designReplay(fx, [detail]);
    const work = prepare("detail")();
    const refs = ["DET-007@v1", "DET-008@v2", "API-import@v3"];
    for (const bad of [refs.slice(1), ["DET-007", ...refs.slice(1)], [...refs, "DET-008@v1"],
      ["DET-007@v1", "DET-008@v2", "list.md"], ["DET-007@v1", "DET-008@v2", "API-import@v0"]]) {
      assert.throws(() => work.finish(bad), { code: "INVALID_ARGUMENT" });
    }
    assert.equal(work.finish(refs).status, "Completed");
  } finally { fx.close(); }
});

test("dev-dsn scopes completions by change and source closure across route revisions", () => {
  const fx = fixture();
  try {
    const arch = routeNode("arch", "G2", "dev-dsn");
    const detail = routeNode("detail", "G3", "dev-dsn", ["arch"]);
    const refs = ["FLOW-create@v1"];
    const prepare = designReplay(fx, [arch, detail]);
    designReplay(fx, [arch, detail], { ...fx.common, change_id: "CHG-OTHER" })("arch")().finish(refs);
    const claim = prepare("detail", refs);
    assert.throws(claim, { code: "STALE_INPUT" });
    prepare("arch")().finish(refs);
    prepare("arch", [], "failed")().finish(["FLOW-create@v2"], "Failed");
    assert.throws(prepare("detail", [], "missing"), { code: "STALE_INPUT" });
    designReplay(fx, [arch, detail, routeNode("tests", "G1", "dev-test")]);
    assert.equal(claim().finish(["DET-1@v1"]).status, "Completed");
    const next = designReplay(fx, [{ ...arch, entry_conditions: ["new scope"] }, detail]);
    assert.throws(next("detail", refs, "new"), { code: "STALE_INPUT" });
    next("arch", [], "new-arch")().finish(["FLOW-create@v2"]);
    const restored = designReplay(fx, [arch, detail]);
    assert.throws(restored("detail", refs, "restored"), { code: "STALE_INPUT" });
  } finally { fx.close(); }
});

test("G1 test drafts and technical design are independent, later test refinement can consume both", () => {
  const fx = fixture();
  try {
    for (const protocol_version of ["DEV-SUITE-8.0", "DEV-SUITE-8.1"]) {
      for (const stage of ["G2", "G3"]) {
        const req = routeNode("requirements", "G1", "dev-req");
        const design = routeNode("design", stage, "dev-dsn", ["requirements"]);
        const draft = routeNode("draft", "G1", "dev-test", ["requirements"]);
        const contract = routeNode("contract", "G3", "dev-fia", ["design"]);
        const refine = routeNode("refine", "G3", "dev-test", ["draft", "contract"]);
        const put = () => fx.store.lifecyclePut({
          ...fx.common, change_id: `CHG-PARALLEL-${protocol_version}-${stage}`,
          lifecycle_id: "LCV-PARALLEL", expected_version: 0, status: "Current",
          payload: { protocol_version, route: [req, draft, design, contract, refine] },
        });
        for (const [node, dependency] of [[draft, "design"], [draft, "contract"], [design, "draft"]]) {
          node.dependencies.push(dependency);
          assert.throws(put, { code: "INVALID_ROUTE", message: /G1 dev-test.*dev-dsn/ });
          node.dependencies.pop();
        }
        assert.equal(put().version, 1);
      }
    }
  } finally { fx.close(); }
});

const routeCases = JSON.parse(readFileSync(new URL("../../dev-orch/tests/route-cases.json", import.meta.url), "utf8"));
for (const item of routeCases.cases) {
  test("shared lifecycle route: " + item.name, () => {
    const fx = fixture();
    try {
      const route = item.use.map((id) => {
        const node = routeCases.nodes[id];
        return routeNode(id, node.stage, node.skill, [], { ...node, ...item.override?.[id] });
      });
      const put = () => fx.store.lifecyclePut({
        ...fx.common, lifecycle_id: "LCV-SHARED", status: "Current", expected_version: 0,
        payload: { protocol_version: item.protocol ?? "DEV-SUITE-8.1", route },
      });
      if (item.valid) assert.equal(put().version, 1);
      else assert.throws(put, { code: "INVALID_ROUTE" });
    } finally { fx.close(); }
  });
}

function frontendRoute() {
  return [
    routeNode("draft", "G3", "dev-fia"),
    routeNode("impl", "G4", "dev-impl", [], { expected_outputs: ["IMP"] }),
    routeNode("check", "G4", "dev-fia", ["draft", "impl"]),
    routeNode("review", "G4", "dev-cr", ["impl"]),
  ];
}

test("G3 FIA runs independently of implementation and both feed the G4 document check", () => {
  const fx = fixture();
  try {
    const [draft, impl, check, review] = frontendRoute();
    const automation = { ...impl, expected_outputs: ["IMP(kind=test-automation)", "BUILD"] };
    for (const protocol_version of ["DEV-SUITE-8.0", "DEV-SUITE-8.1"]) {
      const put = (route, change_id = "CHG-INVALID") => fx.store.lifecyclePut({
        ...fx.common, change_id, lifecycle_id: "LCV-FIA", expected_version: 0, status: "Current",
        payload: { protocol_version, route },
      });
      for (const route of [
        [{ ...draft, stage: "G1" }],
        [draft, impl, review],
        [draft, impl, review, { ...check, dependencies: ["draft"] }],
        [draft, impl, review, { ...check, dependencies: ["impl"] }],
        [draft, impl, review, { ...check, applicability: "NotApplicable", applicability_reason: "skip" }],
        [{ ...draft, dependencies: ["review"] }, impl, check, review],
        [draft, { ...impl, dependencies: ["draft"] }, check, review],
        [draft, impl, check, review, { ...draft, node_id: "uncovered" }],
        [draft, automation, check, review],
      ]) assert.throws(() => put(route), { code: "INVALID_ROUTE", message: /dev-fia/ });
      assert.equal(put([draft], `CHG-ONLY-${protocol_version}`).version, 1);
      assert.equal(put([draft, automation, review], `CHG-AUT-${protocol_version}`).version, 1);
      assert.equal(put(frontendRoute(), `CHG-PAIR-${protocol_version}`).version, 1);
    }
    assert.equal(fx.store.lifecycleGet({ ...fx.common, change_id: "CHG-INVALID" }), null);
  } finally { fx.close(); }
});

test("FIA reconciliation binds completed draft and implementation outputs and records the checked version", () => {
  const fx = fixture();
  try {
    const route = frontendRoute();
    const lcv = fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-FIA", expected_version: 0, status: "Current",
      payload: { protocol_version: "DEV-SUITE-8.1", route },
    });
    const prepare = (node_id, id, refs = []) => {
      const work = { ...fx.common, work_item_id: "WIT-" + id, agent_id: node_id };
      const prepared = fx.store.workPrepare({
        ...work, node_id, skill: route.find((node) => node.node_id === node_id).skill,
        input_versions: ["API-records@v1", ...refs], expected_version: 0,
        lifecycle_route_ref: lcv.state_uri, route_version: lcv.version,
      });
      return () => {
        const running = fx.store.workClaim({ ...work, expected_version: prepared.version });
        return (output, evidence = [], status = "Completed") => fx.store.workComplete({
          ...work, expected_version: running.version, input_fingerprint: running.payload.input_fingerprint,
          outputs: [output], evidence, status,
        });
      };
    };
    const draft = prepare("draft", "draft")();
    const impl = prepare("impl", "impl")();
    const first = prepare("check", "check", ["FIA-records@v1", "IMP-records@v1"]);
    assert.throws(first, { code: "STALE_INPUT" });
    draft("FIA-records@v1");
    assert.throws(first, { code: "STALE_INPUT" });
    impl("IMP-records@v1");
    const check = first();
    assert.throws(() => check("FIA-records@v1"), { code: "INVALID_ARGUMENT" });
    assert.throws(() => check("FIA-other@v1", ["diff@v1"]), { code: "INVALID_ARGUMENT" });
    assert.equal(check("FIA-records@v1", ["diff@v1"]).status, "Completed");
    const old = prepare("check", "old", ["FIA-records@v1", "IMP-records@v1"])();
    prepare("impl", "revision")()("IMP-records@v2");
    const claim = fx.store.workGet({ ...fx.common, work_item_id: "WIT-old" });
    assert.throws(() => fx.store.agentRunBind({
      ...fx.common, work_item_id: claim.object_id, agent_id: "check", claim_version: claim.version,
      expected_version: 0, input_fingerprint: claim.payload.input_fingerprint,
    }), { code: "STALE_INPUT" });
    assert.throws(() => old("FIA-records@v1", ["diff@v1"]), { code: "STALE_INPUT" });
    assert.equal(old(null, [], "Cancelled").status, "Cancelled");
    const update = prepare("check", "updated", ["FIA-records@v1", "IMP-records@v2"])();
    assert.deepEqual(update("FIA-records@v2", ["diff@v2"]).payload.outputs, ["FIA-records@v2"]);
    assert.throws(prepare("check", "superseded", ["FIA-records@v1", "IMP-records@v2"]), { code: "STALE_INPUT" });
    const drift = prepare("check", "drift", ["FIA-records@v2", "IMP-records@v2"])();
    assert.throws(() => drift("FIA-records@v1", ["diff@v2"]), { code: "INVALID_ARGUMENT" });
    assert.equal(drift("FIA-records@v2", ["unexpected-error-code"], "Blocked").status, "Blocked");
    prepare("impl", "correction")()("IMP-records@v3");
    const verified = prepare("check", "verified", ["FIA-records@v2", "IMP-records@v3"])();
    assert.equal(verified("FIA-records@v2", ["diff@v3"]).status, "Completed");
  } finally { fx.close(); }
});

test("adding G2 to an active G3 invalidates the design binding but preserves parallel test work", () => {
  const fx = fixture();
  try {
    const protocol_version = "DEV-SUITE-8.1";
    const detail = routeNode("detail", "G3", "dev-dsn");
    const tests = routeNode("tests", "G1", "dev-test");
    const first = fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-DIRECT", expected_version: 0, status: "Current",
      payload: { protocol_version, route: [detail, tests] },
    });
    const start = ({ node_id, skill }) => {
      const work = { ...fx.common, work_item_id: "WIT-" + node_id, agent_id: skill };
      const prepared = fx.store.workPrepare({
        ...work, node_id, skill, lifecycle_route_ref: first.state_uri, route_version: first.version, expected_version: 0,
      });
      const running = fx.store.workClaim({ ...work, expected_version: prepared.version });
      return { ...work, input_fingerprint: running.payload.input_fingerprint, expected_version: running.version };
    };
    const designWork = start(detail);
    const testWork = start(tests);
    fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-ARCH", expected_version: 0, status: "Current",
      supersedes_lifecycle_id: first.object_id, supersedes_expected_version: first.version,
      payload: { protocol_version, route: [
        routeNode("architecture", "G2", "dev-dsn"), { ...detail, dependencies: ["architecture"] }, tests,
      ] },
    });
    assert.throws(() => fx.store.workComplete({ ...designWork, status: "Completed" }), { code: "STALE_ROUTE" });
    assert.equal(fx.store.workComplete({ ...designWork, status: "Cancelled" }).status, "Cancelled");
    assert.equal(fx.store.workComplete({ ...testWork, status: "Completed" }).status, "Completed");
  } finally { fx.close(); }
});

test("new lifecycle routes reject retired skills and removed stages before persistence", () => {
  const fx = fixture();
  try {
    for (const protocol of [undefined, "DEV-SUITE-7.0", "DEV-SUITE-7.1", "DEV-SUITE-8.0", "DEV-SUITE-8.1"]) {
      for (const [skill, stage] of [
        ["dev-lc", "G0"], ["dev-rel", "G6"], ["dev-ops", "G7"], ["dev-orch", "G0"],
        ["dev-unknown", "G1"], ["dev-req", "G6"], ["dev-req", "G7"],
        ["dev-hld", "G2"], ["dev-lld", "G3"],
        ["dev-dsn", "G0"], ["dev-dsn", "G1"], ["dev-dsn", "G4"], ["dev-dsn", "G5"],
      ]) {
        const node = {
          node_id: "removed", skill, ...(protocol === undefined && stage !== "G6" && stage !== "G7" ? {} : { stage }),
          applicability: "Applicable", dependencies: [], entry_conditions: [], expected_outputs: [], stop_conditions: [],
        };
        assert.throws(() => fx.store.lifecyclePut({
          ...fx.common, lifecycle_id: "LCV-REMOVED", expected_version: 0, status: "Current",
          payload: { ...(protocol === undefined ? {} : { protocol_version: protocol }), route: [node] },
        }), (error) => error instanceof DevStateError && error.code === "INVALID_ROUTE");
        assert.equal(fx.store.lifecycleGet(fx.common), null);
        assert.equal(fx.store.auditList(fx.common).length, 0);
      }
    }
    for (const skill of ["dev-lc", "dev-rel", "dev-ops", "dev-hld", "dev-lld"]) {
      for (const route of [[skill], skill, { skill }]) {
        assert.throws(() => fx.store.lifecyclePut({
          ...fx.common, lifecycle_id: "LCV-REMOVED", expected_version: 0, status: "Current", payload: { route },
        }), { code: "INVALID_ROUTE" });
      }
    }
  } finally { fx.close(); }
});

test("dev-dsn needs an explicit design stage even on simplified routes", () => {
  const fx = fixture();
  try {
    const base = { ...fx.common, lifecycle_id: "LCV-SHORT", expected_version: 0, status: "Current" };
    const node = { node_id: "short", dependencies: [] };
    for (const route of [["dev-dsn"], [{ ...node, skill: "dev-dsn" }], "dev-dsn", { ...node, skill: "dev-dsn" }]) {
      assert.throws(() => fx.store.lifecyclePut({ ...base, payload: { route } }), { code: "INVALID_ROUTE" });
    }
    const current = fx.store.lifecyclePut({ ...base, payload: { route: [node] } });
    assert.throws(() => fx.store.workPrepare({
      ...fx.common, work_item_id: "WIT-SHORT", skill: "dev-dsn", expected_version: 0,
      lifecycle_route_ref: current.state_uri, route_version: current.version, node_id: node.node_id,
    }), { code: "STALE_ROUTE" });
    assert.equal(fx.store.auditList(fx.common).length, 1);
  } finally { fx.close(); }
});

test("retired design names cannot be assigned to new changes, views or handoffs", () => {
  const fx = fixture();
  try {
    for (const skill of ["dev-hld", "dev-lld"]) {
      for (const protocol_version of ["DEV-SUITE-7.1", "DEV-SUITE-8.0", "DEV-SUITE-8.1"]) {
        const common = { ...fx.common, expected_version: 0 };
        for (const route of [[skill], [{ skill }], skill, { skill }]) {
          assert.throws(() => fx.store.changeGetOrCreate({
            ...common, payload: { protocol_version, route },
          }), { code: "INVALID_ARGUMENT" });
        }
        assert.throws(() => fx.store.lifecyclePut({
          ...common, lifecycle_id: "LCV-DESIGN", status: "Current",
          payload: { protocol_version, next_responsibility: skill },
        }), { code: "INVALID_ARGUMENT" });
        for (const [from, to] of [[skill, "dev-impl"], ["dev-req", skill]]) {
          assert.throws(() => fx.store.handoffPrepare({
            ...common, handoff_id: "HOF-DESIGN", protocol_version, from, to, reason: "design",
          }), { code: "INVALID_ARGUMENT" });
        }
      }
      assert.throws(() => fx.store.artifactPut({
        ...fx.common, actor: skill, artifact_id: "DET-001", artifact_type: "DET", status: "Draft", expected_version: 0,
      }), { code: "INVALID_ARGUMENT" });
      assert.throws(() => fx.store.artifactPut({
        ...fx.common, payload: { owner: skill }, artifact_id: "DET-001", artifact_type: "DET", status: "Draft", expected_version: 0,
      }), { code: "INVALID_ARGUMENT" });
    }
    assert.deepEqual(fx.store.auditList(fx.common), []);
  } finally { fx.close(); }
});

test("retired design handoffs remain readable and can be superseded without accepting them", () => {
  const fx = fixture();
  try {
    const old = fx.store.putObject({
      ...fx.common, object_type: "HOF", object_id: "HOF-DESIGN", expected_version: 0, status: "Prepared",
      payload: { protocol_version: "DEV-SUITE-8.1", from: "dev-hld", to: "dev-lld", reason: "architecture ready" },
    });
    const handoff = { ...fx.common, handoff_id: old.object_id, expected_version: old.version };
    assert.throws(() => fx.store.handoffAcknowledge({
      ...handoff, acknowledged_by: "designer",
    }), { code: "INVALID_ARGUMENT" });
    assert.throws(() => fx.store.handoffTransition({
      ...handoff, accepted_by: "designer", reason: "ready",
    }, "Accepted"), { code: "INVALID_ARGUMENT" });
    assert.deepEqual(fx.store.handoffGet(handoff), old);
    fx.store.handoffSupersede({ ...handoff, superseded_by: "dev-orch", reason: "replanned" });
    assert.equal(fx.store.handoffGet(handoff).status, "Superseded");
    assert.deepEqual(fx.store.auditList(fx.common).at(-1).snapshot, old);
  } finally { fx.close(); }
});

test("non-design professional skills remain executable with simplified route bindings", () => {
  const fx = fixture();
  try {
    for (const skill of ["dev-ctx", "dev-fix", "dev-req", "dev-fia", "dev-impl", "dev-cr", "dev-test", "dev-val"]) {
      fx.common.change_id = `CHG-${skill}`;
      const binding = prepareRoute(fx, skill);
      const prepared = fx.store.workPrepare({ ...fx.common, ...binding, skill, work_item_id: `WIT-${skill}`, expected_version: 0 });
      const running = fx.store.workClaim({ ...fx.common, work_item_id: prepared.object_id, agent_id: "specialist", expected_version: 1 });
      assert.equal(running.status, "Running");
    }
  } finally { fx.close(); }
});

test("retired historical routes stay readable but cannot prepare claim or complete work", () => {
  for (const [skill, stage, dependency] of [
    ["dev-fix", "G4"], ["dev-lc", "G0"], ["dev-rel", "G6"], ["dev-ops", "G7"],
    ["dev-req", "G6"], ["dev-test", "G1", ["dev-rel", "G6"]],
    ["dev-fia", "G1"], ["dev-fia", "G4"], ["dev-fia", "G4", ["dev-fia", "G3"]],
    ["dev-hld", "G2"], ["dev-lld", "G3"], ["dev-dsn", "G4"],
    ["dev-dsn", "G3", ["dev-hld", "G2"]], ["dev-impl", "G4", ["dev-lld", "G3"]],
  ]) {
    const fx = fixture();
    try {
      // Seed pre-upgrade snapshots directly; public writes must reject these routes.
      const route = [{ node_id: "legacy", skill, stage, dependencies: dependency ? ["retired"] : [] }];
      if (dependency) route.push({ node_id: "retired", skill: dependency[0], stage: dependency[1], dependencies: [] });
      fx.store.putObject({
        ...fx.common, object_type: "LCV", object_id: "LCV-HISTORICAL", status: "Current", expected_version: 0,
        payload: { protocol_version: "DEV-SUITE-7.1", route },
      });
      const binding = { lifecycle_route_ref: "LCV-HISTORICAL@v1", route_version: 1, node_id: "legacy" };
      const before = fx.store.auditList(fx.common);
      assert.deepEqual(before[0].snapshot.payload.route, route);
      assert.throws(() => fx.store.workPrepare({
        ...fx.common, ...binding, skill, work_item_id: "WIT-NEW", expected_version: 0,
      }), (error) => error instanceof DevStateError && error.code === "STALE_ROUTE");
      assert.deepEqual(fx.store.auditList(fx.common), before);
      for (const fingerprint of [undefined, "old-fingerprint"]) {
        const workId = fingerprint === undefined ? "WIT-OLD" : "WIT-FINGERPRINT";
        const payload = {
          ...binding, skill, input_fingerprint: "old-input", agent_id: "old-agent", attempt: 0,
          ...(fingerprint === undefined ? {} : { route_fingerprint: fingerprint }),
        };
        fx.store.putObject({ ...fx.common, object_type: "WIT", object_id: workId, status: "Prepared", payload, expected_version: 0 });
        assert.throws(() => fx.store.workClaim({ ...fx.common, work_item_id: workId, agent_id: "old-agent", expected_version: 1 }),
          (error) => error instanceof DevStateError && error.code === "STALE_ROUTE");
        const running = fx.store.putObject({ ...fx.common, object_type: "WIT", object_id: workId, status: "Running", payload, expected_version: 1 });
        assert.throws(() => fx.store.agentRunBind({
          ...fx.common, work_item_id: workId, agent_id: "old-agent", input_fingerprint: "old-input",
          run_id: `RUN-${workId}`, expected_version: 0, claim_version: running.version,
        }), (error) => error instanceof DevStateError && error.code === "STALE_ROUTE");
        const completion = { ...fx.common, work_item_id: workId, agent_id: "old-agent", input_fingerprint: "old-input", expected_version: 2 };
        assert.throws(() => fx.store.workComplete({ ...completion, status: "Completed" }),
          (error) => error instanceof DevStateError && error.code === "STALE_ROUTE");
        assert.equal(fx.store.workComplete({ ...completion, status: "Cancelled" }).status, "Cancelled");
      }
      assert.deepEqual(fx.store.lifecycleGet(fx.common).payload.route, route);
      assert.deepEqual(fx.store.auditList(fx.common).at(-1), before[0]);
      assert.equal(fx.store.handoffList(fx.common).length, 0);
    } finally { fx.close(); }
  }
});

test("G3-only dev-dsn can replace a historical 8.1 route without rewriting its snapshots", () => {
  const fx = fixture();
  try {
    const protocol_version = "DEV-SUITE-8.1";
    const old = fx.store.putObject({
      ...fx.common, object_type: "LCV", object_id: "LCV-OLD", expected_version: 0, status: "Current",
      payload: { protocol_version, next_responsibility: "dev-lld", route: [
        routeNode("architecture", "G2", "dev-hld"),
        routeNode("detail", "G3", "dev-lld", ["architecture"]),
      ] },
    });
    assert.deepEqual(fx.store.lifecycleGet(fx.common), old);
    const next = fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-NEW", expected_version: 0, status: "Current",
      supersedes_lifecycle_id: old.object_id, supersedes_expected_version: old.version,
      payload: { protocol_version, next_responsibility: "dev-dsn", route: [routeNode("detail", "G3", "dev-dsn")] },
    });
    assert.deepEqual(fx.store.lifecycleGet(fx.common), next);
    const events = fx.store.auditList(fx.common);
    assert.deepEqual(events[1].snapshot.payload.route, old.payload.route);
    assert.deepEqual(events[2].snapshot, old);
  } finally { fx.close(); }
});

test("remote fingerprint alone does not merge independent clones", () => {
  const root = mkdtempSync(join(tmpdir(), "dev-state-workspace-"));
  const store = new StateStore({ stateHome: join(root, "state") });
  try {
    const first = store.resolveWorkspace({ project_path: join(root, "clone-a"), remote_fingerprint: "remote:abc" });
    const second = store.resolveWorkspace({ project_path: join(root, "clone-b"), remote_fingerprint: "remote:abc" });
    assert.notEqual(first.workspace_id, second.workspace_id);
    const rebound = store.resolveWorkspace({
      project_path: join(root, "clone-a-moved"), remote_fingerprint: "remote:abc", workspace_id: first.workspace_id,
    });
    assert.equal(rebound.workspace_id, first.workspace_id);
  } finally { store.close(); rmSync(root, { recursive: true, force: true }); }
});

test("newer database schemas are never downgraded", () => {
  const root = mkdtempSync(join(tmpdir(), "dev-state-schema-"));
  const database = new DatabaseSync(join(root, "dev-state.db"));
  database.exec("PRAGMA user_version = 2");
  database.close();
  try {
    assert.throws(
      () => new StateStore({ stateHome: root }),
      (error) => error instanceof DevStateError && error.code === "UNSUPPORTED_SCHEMA",
    );
  } finally { rmSync(root, { recursive: true, force: true }); }
});

test("optimistic versions reject stale updates", () => {
  const fx = fixture();
  try {
    fx.store.lifecyclePut({ ...fx.common, lifecycle_id: "LCV-001", expected_version: 0, status: "Current", payload: {} });
    assert.throws(
      () => fx.store.lifecyclePut({
        ...fx.common, lifecycle_id: "LCV-001", expected_version: 0, status: "Superseded", payload: { stale: true },
      }),
      (error) => error instanceof DevStateError && error.code === "VERSION_CONFLICT" && error.details.current.version === 1,
    );
  } finally { fx.close(); }
});

test("superseding an existing LCV cannot rewrite its snapshot payload", () => {
  const fx = fixture();
  try {
    fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-001", expected_version: 0, status: "Current", payload: { route_version: 1 },
    });
    const superseded = fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-001", expected_version: 1, status: "Superseded", payload: { route_version: 999 },
    });
    assert.equal(superseded.status, "Superseded");
    assert.deepEqual(superseded.payload, { route_version: 1 });
  } finally { fx.close(); }
});

test("CHG and LCV reject statuses outside their lifecycle contracts", () => {
  const fx = fixture();
  try {
    assert.throws(
      () => fx.store.changeGetOrCreate({ ...fx.common, status: "Archived", payload: {} }),
      (error) => error instanceof DevStateError && error.code === "INVALID_ARGUMENT",
    );
    assert.throws(
      () => fx.store.lifecyclePut({
        ...fx.common, lifecycle_id: "LCV-001", expected_version: 0, status: "Active", payload: {},
      }),
      (error) => error instanceof DevStateError && error.code === "INVALID_ARGUMENT",
    );
  } finally { fx.close(); }
});

test("LCV replacement preserves immutable identities and one Current view", () => {
  const fx = fixture();
  try {
    const first = fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-001", expected_version: 0, status: "Current", payload: { route_version: 1 },
    });
    const second = fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-002", expected_version: 0, status: "Current", payload: { route_version: 2 },
      supersedes_lifecycle_id: "LCV-001", supersedes_expected_version: first.version,
    });
    assert.equal(second.object_id, "LCV-002");
    assert.equal(fx.store.lifecycleGet(fx.common).object_id, "LCV-002");
    const old = fx.store.getObject({ ...fx.common, object_type: "LCV", object_id: "LCV-001" });
    assert.equal(old.status, "Superseded");
    assert.equal(old.payload.superseded_by, "LCV-002@v1");
    assert.deepEqual(second.payload.supersedes, [first.state_uri]);
  } finally { fx.close(); }
});

test("CHG transitions follow the lifecycle and reject reopening a terminal change", () => {
  const fx = fixture();
  try {
    const draft = fx.store.changeGetOrCreate({ ...fx.common, payload: { objective: "deliver" } }).change;
    const active = fx.store.changePut({ ...fx.common, expected_version: draft.version, status: "Active", payload: draft.payload });
    const completed = fx.store.changePut({
      ...fx.common, expected_version: active.version, status: "Completed",
      payload: { ...active.payload, completion: { confirmed_by: "project-owner" } },
    });
    assert.equal(completed.status, "Completed");
    assert.throws(
      () => fx.store.changePut({ ...fx.common, expected_version: completed.version, status: "Active", payload: completed.payload }),
      (error) => error instanceof DevStateError && error.code === "INVALID_TRANSITION",
    );
  } finally { fx.close(); }
});

test("WIT claim and completion enforce agent and input identity", () => {
  const fx = fixture();
  try {
    const route = prepareRoute(fx, "dev-dsn", "G3-dsn", "G3");
    const prepared = fx.store.workPrepare({
      ...fx.common, work_item_id: "WIT-001", skill: "dev-dsn", input_versions: ["REQ-001@v2"],
      ...route, expected_version: 0, owned_paths: [], owned_artifacts: ["DET-001"], expected_outputs: ["DET"],
    });
    assert.equal(prepared.status, "Prepared");
    const running = fx.store.workClaim({ ...fx.common, work_item_id: "WIT-001", agent_id: "agent-1", expected_version: 1 });
    assert.equal(running.payload.attempt, 1);
    assert.throws(
      () => fx.store.workComplete({
        ...fx.common, work_item_id: "WIT-001", agent_id: "agent-2", input_fingerprint: running.payload.input_fingerprint,
        status: "Completed", expected_version: 2,
      }),
      (error) => error instanceof DevStateError && error.code === "AGENT_MISMATCH",
    );
    const completed = fx.store.workComplete({
      ...fx.common, work_item_id: "WIT-001", agent_id: "agent-1", input_fingerprint: running.payload.input_fingerprint,
      status: "Completed", outputs: ["DET-001@v1"], evidence: [], expected_version: 2,
    });
    assert.equal(completed.status, "Completed");
    assert.deepEqual(completed.payload.outputs, ["DET-001@v1"]);
  } finally { fx.close(); }
});

test("durable recovery can read WIT and validated Agent run bindings", () => {
  const fx = fixture();
  try {
    const route = prepareRoute(fx, "dev-cr", "G4-cr");
    fx.store.workPrepare({
      ...fx.common, work_item_id: "WIT-RECOVER", skill: "dev-cr", input_versions: ["IMP-001@v1"],
      ...route, expected_version: 0, owned_paths: [], owned_artifacts: ["REV-001"], expected_outputs: ["REV"],
    });
    const running = fx.store.workClaim({
      ...fx.common, work_item_id: "WIT-RECOVER", agent_id: "review-agent", expected_version: 1,
    });
    assert.throws(
      () => fx.store.agentRunBind({
        ...fx.common, run_id: "RUN-BAD", work_item_id: "WIT-RECOVER", agent_id: "other-agent",
        input_fingerprint: running.payload.input_fingerprint, expected_version: 0, claim_version: running.version,
      }),
      (error) => error instanceof DevStateError && error.code === "AGENT_MISMATCH",
    );
    const bound = fx.store.agentRunBind({
      ...fx.common, run_id: "RUN-RECOVER", work_item_id: "WIT-RECOVER", agent_id: "review-agent",
      input_fingerprint: running.payload.input_fingerprint, expected_version: 0, claim_version: running.version, details: { host: "local" },
    });
    assert.equal(bound.payload.work_item_id, "WIT-RECOVER");
    assert.equal(fx.store.workGet({ ...fx.common, work_item_id: "WIT-RECOVER" }).status, "Running");
    assert.deepEqual(fx.store.workList({ ...fx.common, status: "Running" }).map((item) => item.object_id), ["WIT-RECOVER"]);
    assert.deepEqual(
      fx.store.agentRunList({ ...fx.common, work_item_id: "WIT-RECOVER" }).map((item) => item.object_id),
      ["RUN-RECOVER"],
    );
  } finally { fx.close(); }
});

test("WIT prepare is create-only and never reopens terminal work", () => {
  const fx = fixture();
  try {
    const route = prepareRoute(fx, "dev-dsn", "G3-dsn", "G3");
    fx.store.workPrepare({
      ...fx.common, work_item_id: "WIT-CREATE-ONLY", skill: "dev-dsn", input_versions: ["REQ-001@v2"],
      ...route, expected_version: 0, owned_paths: [], owned_artifacts: ["DET-001"], expected_outputs: ["DET"],
    });
    const running = fx.store.workClaim({
      ...fx.common, work_item_id: "WIT-CREATE-ONLY", agent_id: "agent-1", expected_version: 1,
    });
    const completed = fx.store.workComplete({
      ...fx.common, work_item_id: "WIT-CREATE-ONLY", agent_id: "agent-1",
      input_fingerprint: running.payload.input_fingerprint, status: "Completed",
      outputs: ["DET-001@v1"], evidence: ["test"], result: { ok: true }, expected_version: 2,
    });
    assert.throws(
      () => fx.store.workPrepare({
        ...fx.common, work_item_id: "WIT-CREATE-ONLY", skill: "dev-dsn", input_versions: ["REQ-001@v3"],
        ...route, expected_version: completed.version, owned_paths: [], owned_artifacts: ["DET-002"], expected_outputs: ["DET"],
      }),
      (error) => error instanceof DevStateError && error.code === "INVALID_TRANSITION",
    );
    const current = fx.store.workGet({ ...fx.common, work_item_id: "WIT-CREATE-ONLY" });
    assert.equal(current.status, "Completed");
    assert.equal(current.payload.attempt, 1);
    assert.deepEqual(current.payload.outputs, ["DET-001@v1"]);
  } finally { fx.close(); }
});

test("WIT cancellation closes stale Prepared and Blocked work without rewriting prior results", () => {
  const fx = fixture();
  try {
    const route = prepareRoute(fx, "dev-req", "old-node");
    const prepared = fx.store.workPrepare({
      ...fx.common, ...route, work_item_id: "WIT-CANCEL-PREPARED", skill: "dev-req",
      input_versions: ["REQ-001@v1"], expected_version: 0,
    });
    fx.store.workPrepare({
      ...fx.common, ...route, work_item_id: "WIT-CANCEL-BLOCKED", skill: "dev-req",
      input_versions: ["REQ-001@v1"], expected_version: 0,
    });
    const running = fx.store.workClaim({ ...fx.common, work_item_id: "WIT-CANCEL-BLOCKED", agent_id: "req-agent", expected_version: 1 });
    fx.store.agentRunBind({
      ...fx.common, run_id: "RUN-CANCEL-BLOCKED", work_item_id: running.object_id, agent_id: "req-agent",
      input_fingerprint: running.payload.input_fingerprint, expected_version: 0, claim_version: running.version,
    });
    const blocked = fx.store.workComplete({
      ...fx.common, work_item_id: running.object_id, agent_id: "req-agent", expected_version: running.version,
      input_fingerprint: running.payload.input_fingerprint, status: "Blocked", outputs: ["REQ-draft@v1"],
      evidence: ["missing-input"], result: { reason: "needs clarification" },
    });
    fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-CANCEL-REPLACEMENT", expected_version: 0, status: "Current",
      payload: { route: [{ node_id: "new-node", skill: "dev-req", dependencies: [] }] },
      supersedes_lifecycle_id: route.lifecycle_route_ref.split("@")[0], supersedes_expected_version: 1,
    });
    const runsBefore = fx.store.agentRunList(fx.common);
    const auditBefore = fx.store.auditList(fx.common).length;
    for (const work of [prepared, blocked]) {
      assert.throws(() => fx.store.workClaim({ ...fx.common, work_item_id: work.object_id, agent_id: "req-agent", expected_version: work.version }),
        (error) => error instanceof DevStateError && error.code === "STALE_ROUTE");
      const cancelled = fx.store.workCancel({
        ...fx.common, work_item_id: work.object_id, expected_version: work.version, reason: "route replaced",
      });
      assert.equal(cancelled.status, "Cancelled");
      assert.equal(cancelled.version, work.version + 1);
      assert.deepEqual(cancelled.payload, {
        ...work.payload, completed_at: "2026-08-20T00:00:00.000Z",
        cancellation: { cancelled_by: "dev-orch", cancelled_at: "2026-08-20T00:00:00.000Z", reason: "route replaced" },
      });
      assert.throws(() => fx.store.workClaim({ ...fx.common, work_item_id: work.object_id, agent_id: "req-agent", expected_version: cancelled.version }),
        (error) => error instanceof DevStateError && error.code === "INVALID_TRANSITION");
    }
    assert.deepEqual(fx.store.agentRunList(fx.common), runsBefore);
    assert.equal(fx.store.auditList(fx.common).length, auditBefore + 2);
  } finally { fx.close(); }
});

test("WIT cancellation requires a current version and a recorded reason", () => {
  const fx = fixture();
  try {
    const route = prepareRoute(fx, "dev-req");
    const prepared = fx.store.workPrepare({
      ...fx.common, ...route, work_item_id: "WIT-CANCEL-GUARD", skill: "dev-req", input_versions: [], expected_version: 0,
    });
    const audit = fx.store.auditList(fx.common);
    for (const reason of [undefined, "", "  "]) {
      assert.throws(() => fx.store.workCancel({ ...fx.common, work_item_id: prepared.object_id, expected_version: 1, reason }),
        (error) => error instanceof DevStateError && error.code === "INVALID_ARGUMENT");
    }
    assert.throws(() => fx.store.workCancel({ ...fx.common, work_item_id: prepared.object_id, expected_version: 0, reason: "withdrawn" }),
      (error) => error instanceof DevStateError && error.code === "VERSION_CONFLICT");
    assert.deepEqual(fx.store.workGet({ ...fx.common, work_item_id: prepared.object_id }), prepared);
    assert.deepEqual(fx.store.auditList(fx.common), audit);
    const cancelled = fx.store.workCancel({ ...fx.common, work_item_id: prepared.object_id, expected_version: 1, reason: "withdrawn" });
    assert.throws(() => fx.store.workCancel({ ...fx.common, work_item_id: prepared.object_id, expected_version: cancelled.version, reason: "again" }),
      (error) => error instanceof DevStateError && error.code === "INVALID_TRANSITION");
  } finally { fx.close(); }
});

test("WIT cancellation cannot bypass Running ownership or rewrite final outcomes", () => {
  const fx = fixture();
  try {
    const route = prepareRoute(fx, "dev-req");
    for (const status of ["Completed", "Failed", "Cancelled"]) {
      const id = `WIT-CANCEL-${status}`;
      fx.store.workPrepare({ ...fx.common, ...route, work_item_id: id, skill: "dev-req", input_versions: [], expected_version: 0 });
      const running = fx.store.workClaim({ ...fx.common, work_item_id: id, agent_id: "req-agent", expected_version: 1 });
      fx.store.agentRunBind({
        ...fx.common, run_id: `RUN-CANCEL-${status}`, work_item_id: id, agent_id: "req-agent",
        input_fingerprint: running.payload.input_fingerprint, expected_version: 0, claim_version: running.version,
      });
      const audit = fx.store.auditList(fx.common);
      assert.throws(() => fx.store.workCancel({ ...fx.common, work_item_id: id, expected_version: running.version, reason: "stop" }),
        (error) => error instanceof DevStateError && error.code === "INVALID_TRANSITION");
      assert.deepEqual(fx.store.auditList(fx.common), audit);
      assert.equal(fx.store.agentRunList({ ...fx.common, work_item_id: id })[0].status, "Running");
      const terminal = fx.store.workComplete({
        ...fx.common, work_item_id: id, expected_version: running.version, agent_id: "req-agent",
        input_fingerprint: running.payload.input_fingerprint, status,
      });
      assert.throws(() => fx.store.workCancel({ ...fx.common, work_item_id: id, expected_version: terminal.version, reason: "rewrite" }),
        (error) => error instanceof DevStateError && error.code === "INVALID_TRANSITION");
      assert.equal(fx.store.workGet({ ...fx.common, work_item_id: id }).status, status);
      assert.equal(fx.store.agentRunList({ ...fx.common, work_item_id: id })[0].status, status);
    }
  } finally { fx.close(); }
});

test("WIT cancellation rejects a pending task with an inconsistent active run", () => {
  const fx = fixture();
  try {
    const route = prepareRoute(fx, "dev-req");
    const work = fx.store.workPrepare({ ...fx.common, ...route, work_item_id: "WIT-CANCEL-INCONSISTENT", skill: "dev-req", input_versions: [], expected_version: 0 });
    fx.store.putObject({
      ...fx.common, object_type: "AGENT_RUN", object_id: "RUN-INCONSISTENT", expected_version: 0, status: "Running",
      payload: { work_item_id: work.object_id, agent_id: "unknown-agent", input_fingerprint: "historical" },
    });
    const audit = fx.store.auditList(fx.common);
    assert.throws(() => fx.store.workCancel({ ...fx.common, work_item_id: work.object_id, expected_version: work.version, reason: "stop" }),
      (error) => error instanceof DevStateError && error.code === "INVALID_TRANSITION");
    assert.deepEqual(fx.store.workGet({ ...fx.common, work_item_id: work.object_id }), work);
    assert.deepEqual(fx.store.auditList(fx.common), audit);
  } finally { fx.close(); }
});

test("WIT prepare requires a Current lifecycle route", () => {
  const fx = fixture();
  try {
    assert.throws(
      () => fx.store.workPrepare({
        ...fx.common, work_item_id: "WIT-NO-LCV", skill: "dev-dsn", input_versions: ["REQ-001@v2"],
        expected_version: 0, owned_paths: [], owned_artifacts: [], expected_outputs: [],
      }),
      (error) => error instanceof DevStateError && error.code === "INVALID_ARGUMENT",
    );
  } finally { fx.close(); }
});
test("WIT route binding is required for Current LCV and rejects stale route identity", () => {
  const fx = fixture();
  try {
    const lcv = fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-ROUTE", expected_version: 0, status: "Current",
      payload: { protocol_version: "DEV-SUITE-8.1", route: [routeNode("G3-dsn", "G3", "dev-dsn")] },
    });
    assert.throws(
      () => fx.store.workPrepare({
        ...fx.common, work_item_id: "WIT-NO-ROUTE", skill: "dev-dsn", input_versions: ["REQ-001@v2"],
        expected_version: 0, owned_paths: [], owned_artifacts: [], expected_outputs: [],
      }),
      (error) => error instanceof DevStateError && error.code === "INVALID_ARGUMENT",
    );
    assert.throws(
      () => fx.store.workPrepare({
        ...fx.common, work_item_id: "WIT-STALE-ROUTE", skill: "dev-dsn", input_versions: ["REQ-001@v2"],
        lifecycle_route_ref: "LCV-ROUTE@v1", route_version: lcv.version + 1, node_id: "G3-dsn",
        expected_version: 0, owned_paths: [], owned_artifacts: [], expected_outputs: [],
      }),
      (error) => error instanceof DevStateError && error.code === "STALE_ROUTE",
    );
    const prepared = fx.store.workPrepare({
      ...fx.common, work_item_id: "WIT-ROUTE", skill: "dev-dsn", input_versions: ["REQ-001@v2"],
      lifecycle_route_ref: "LCV-ROUTE@v1", route_version: lcv.version, node_id: "G3-dsn",
      expected_version: 0, owned_paths: [], owned_artifacts: [], expected_outputs: [],
    });
    assert.equal(prepared.payload.lifecycle_route_ref, "LCV-ROUTE@v1");
    assert.equal(prepared.payload.route_version, 1);
    assert.equal(prepared.payload.node_id, "G3-dsn");
  } finally { fx.close(); }
});

test("WIT claim and successful completion reject superseded route bindings", () => {
  const fx = fixture();
  try {
    const first = fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-OLD", expected_version: 0, status: "Current",
      payload: { route: [{ node_id: "G4-impl", skill: "dev-impl", dependencies: [] }] },
    });
    fx.store.workPrepare({
      ...fx.common, work_item_id: "WIT-STALE-CLAIM", skill: "dev-impl", input_versions: ["DET-001@v1"],
      lifecycle_route_ref: "LCV-OLD@v1", route_version: first.version, node_id: "G4-impl",
      expected_version: 0, owned_paths: [], owned_artifacts: [], expected_outputs: [],
    });
    fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-NEW", expected_version: 0, status: "Current",
      payload: { route: [{ node_id: "G4-impl-v2", skill: "dev-impl", dependencies: [] }] },
      supersedes_lifecycle_id: "LCV-OLD", supersedes_expected_version: first.version,
    });
    assert.throws(
      () => fx.store.workClaim({
        ...fx.common, work_item_id: "WIT-STALE-CLAIM", agent_id: "impl-agent", expected_version: 1,
      }),
      (error) => error instanceof DevStateError && error.code === "STALE_ROUTE",
    );
  } finally { fx.close(); }
});

test("WIT Completed rejects stale route while Cancelled can close cleanup state", () => {
  const fx = fixture();
  try {
    const first = fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-COMPLETE-OLD", expected_version: 0, status: "Current",
      payload: { route: [{ node_id: "G4-impl", skill: "dev-impl", dependencies: [] }] },
    });
    fx.store.workPrepare({
      ...fx.common, work_item_id: "WIT-STALE-COMPLETE", skill: "dev-impl", input_versions: ["DET-001@v1"],
      lifecycle_route_ref: "LCV-COMPLETE-OLD@v1", route_version: first.version, node_id: "G4-impl",
      expected_version: 0, owned_paths: [], owned_artifacts: [], expected_outputs: [],
    });
    const running = fx.store.workClaim({
      ...fx.common, work_item_id: "WIT-STALE-COMPLETE", agent_id: "impl-agent", expected_version: 1,
    });
    fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-COMPLETE-NEW", expected_version: 0, status: "Current",
      payload: { route: [{ node_id: "G4-impl-v2", skill: "dev-impl", dependencies: [] }] },
      supersedes_lifecycle_id: "LCV-COMPLETE-OLD", supersedes_expected_version: first.version,
    });
    assert.throws(
      () => fx.store.workComplete({
        ...fx.common, work_item_id: "WIT-STALE-COMPLETE", agent_id: "impl-agent",
        input_fingerprint: running.payload.input_fingerprint, status: "Completed", expected_version: 2,
      }),
      (error) => error instanceof DevStateError && error.code === "STALE_ROUTE",
    );
    const cancelled = fx.store.workComplete({
      ...fx.common, work_item_id: "WIT-STALE-COMPLETE", agent_id: "impl-agent",
      input_fingerprint: running.payload.input_fingerprint, status: "Cancelled", expected_version: 2,
      evidence: ["route superseded"], result: { reason: "stale route cleanup" },
    });
    assert.equal(cancelled.status, "Cancelled");
  } finally { fx.close(); }
});
test("legacy WIT without route binding cannot be claimed or completed", () => {
  const fx = fixture();
  try {
    prepareRoute(fx, "dev-impl", "G4-impl");
    fx.store.putObject({
      ...fx.common, object_type: "WIT", object_id: "WIT-LEGACY-PREPARED",
      status: "Prepared", expected_version: 0, payload: { skill: "dev-impl", attempt: 0 },
    });
    assert.throws(
      () => fx.store.workClaim({
        ...fx.common, work_item_id: "WIT-LEGACY-PREPARED", agent_id: "impl-agent", expected_version: 1,
      }),
      (error) => error instanceof DevStateError && error.code === "STALE_ROUTE",
    );
    fx.store.putObject({
      ...fx.common, object_type: "WIT", object_id: "WIT-LEGACY-RUNNING",
      status: "Running", expected_version: 0,
      payload: { skill: "dev-impl", agent_id: "impl-agent", input_fingerprint: "legacy-input" },
    });
    assert.throws(
      () => fx.store.workComplete({
        ...fx.common, work_item_id: "WIT-LEGACY-RUNNING", agent_id: "impl-agent",
        input_fingerprint: "legacy-input", status: "Completed", expected_version: 1,
      }),
      (error) => error instanceof DevStateError && error.code === "STALE_ROUTE",
    );
    const cancelled = fx.store.workComplete({
      ...fx.common, work_item_id: "WIT-LEGACY-RUNNING", agent_id: "impl-agent",
      input_fingerprint: "legacy-input", status: "Cancelled", expected_version: 1,
      evidence: ["legacy WIT requires replanning"],
    });
    assert.equal(cancelled.status, "Cancelled");
  } finally { fx.close(); }
});
test("WIT completion atomically closes matching running Agent runs", () => {
  const fx = fixture();
  try {
    const route = prepareRoute(fx, "dev-impl", "G4-impl");
    fx.store.workPrepare({
      ...fx.common, work_item_id: "WIT-RUN-CLOSE", skill: "dev-impl", input_versions: ["DET-001@v1"],
      ...route, expected_version: 0, owned_paths: [], owned_artifacts: ["IMP-001"], expected_outputs: ["IMP"],
    });
    const running = fx.store.workClaim({
      ...fx.common, work_item_id: "WIT-RUN-CLOSE", agent_id: "impl-agent", expected_version: 1,
    });
    fx.store.agentRunBind({
      ...fx.common, run_id: "RUN-CLOSE", work_item_id: "WIT-RUN-CLOSE", agent_id: "impl-agent",
      input_fingerprint: running.payload.input_fingerprint, expected_version: 0, claim_version: running.version, details: { host: "local" },
    });
    fx.store.workComplete({
      ...fx.common, work_item_id: "WIT-RUN-CLOSE", agent_id: "impl-agent",
      input_fingerprint: running.payload.input_fingerprint, status: "Completed",
      outputs: ["IMP-001@v1"], evidence: ["test"], expected_version: 2,
    });
    const runs = fx.store.agentRunList({ ...fx.common, work_item_id: "WIT-RUN-CLOSE" });
    assert.equal(runs.length, 1);
    assert.equal(runs[0].status, "Completed");
    assert.equal(runs[0].payload.work_status, "Completed");
    assert.equal(fx.store.agentRunList({ ...fx.common, status: "Running" }).length, 0);
    assert.throws(
      () => fx.store.agentRunBind({
        ...fx.common, run_id: "RUN-LATE", work_item_id: "WIT-RUN-CLOSE", agent_id: "impl-agent",
        input_fingerprint: running.payload.input_fingerprint, expected_version: 0, claim_version: running.version,
      }),
      (error) => error instanceof DevStateError && error.code === "INVALID_TRANSITION",
    );
  } finally { fx.close(); }
});
test("invalidation updates targets atomically", () => {
  const fx = fixture();
  try {
    fx.store.lifecyclePut({ ...fx.common, lifecycle_id: "LCV-001", expected_version: 0, status: "Current", payload: { route: [] } });
    fx.store.artifactPut({
      ...fx.common, artifact_id: "DET-001", artifact_type: "DET", expected_version: 0, status: "Accepted", payload: {},
    });
    const result = fx.store.applyInvalidation({
      ...fx.common, invalidation_id: "INV-001", expected_version: 0, reason: "REQ changed",
      targets: [
        { object_type: "LCV", object_id: "LCV-001", expected_version: 1, new_status: "Superseded", reason: "route changed" },
        { object_type: "ARTIFACT", object_id: "DET-001", expected_version: 1, new_status: "Expired", reason: "input changed" },
      ],
    });
    assert.equal(result.targets[0].status, "Superseded");
    assert.equal(result.targets[1].status, "Expired");
    assert.equal(result.invalidation.status, "Applied");
  } finally { fx.close(); }
});

test("invalidation cannot bypass lifecycle status contracts", () => {
  const fx = fixture();
  try {
    fx.store.lifecyclePut({ ...fx.common, lifecycle_id: "LCV-001", expected_version: 0, status: "Current", payload: {} });
    assert.throws(
      () => fx.store.applyInvalidation({
        ...fx.common, invalidation_id: "INV-INVALID", expected_version: 0, reason: "bad route",
        targets: [{ object_type: "LCV", object_id: "LCV-001", expected_version: 1, new_status: "NeedsReview", reason: "invalid" }],
      }),
      (error) => error instanceof DevStateError && error.code === "INVALID_ARGUMENT",
    );
    assert.equal(fx.store.lifecycleGet(fx.common).version, 1);
    assert.equal(fx.store.lifecycleGet(fx.common).status, "Current");
  } finally { fx.close(); }
});

test("invalidation cannot reopen terminal changes and rolls back the whole batch", () => {
  const fx = fixture();
  try {
    const change = fx.store.changeGetOrCreate({ ...fx.common, status: "Completed", payload: {} }).change;
    const lcv = fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-ROLLBACK", expected_version: 0, status: "Current", payload: {},
    });
    const audit = fx.store.auditList(fx.common);
    assert.throws(() => fx.store.applyInvalidation({
      ...fx.common, invalidation_id: "INV-REOPEN", expected_version: 0, reason: "changed inputs",
      targets: [
        { object_type: "LCV", object_id: lcv.object_id, expected_version: lcv.version, new_status: "Superseded", reason: "old route" },
        { object_type: "CHG", object_id: change.object_id, expected_version: change.version, new_status: "Active", reason: "reopen" },
      ],
    }), (error) => error instanceof DevStateError && error.code === "INVALID_TRANSITION");
    assert.deepEqual(fx.store.changeGet(fx.common), change);
    assert.deepEqual(fx.store.lifecycleGet(fx.common), lcv);
    assert.deepEqual(fx.store.auditList(fx.common), audit);
    const result = fx.store.applyInvalidation({
      ...fx.common, invalidation_id: "INV-SUPERSEDE", expected_version: 0, reason: "replacement change",
      targets: [{ object_type: "CHG", object_id: change.object_id, expected_version: change.version,
        new_status: "Superseded", reason: "replacement change" }],
    });
    assert.equal(result.targets[0].status, "Superseded");
  } finally { fx.close(); }
});

test("invalidation cannot resurrect a superseded lifecycle view", () => {
  const fx = fixture();
  try {
    fx.store.lifecyclePut({ ...fx.common, lifecycle_id: "LCV-OLD", expected_version: 0, status: "Current", payload: {} });
    const current = fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-NEW", expected_version: 0, status: "Current", payload: {},
      supersedes_lifecycle_id: "LCV-OLD", supersedes_expected_version: 1,
    });
    const audit = fx.store.auditList(fx.common);
    for (const newStatus of ["Current", "Superseded"]) {
      assert.throws(() => fx.store.applyInvalidation({
        ...fx.common, invalidation_id: "INV-RESURRECT", expected_version: 0, reason: "changed inputs",
        targets: [{ object_type: "LCV", object_id: "LCV-OLD", expected_version: 2,
          new_status: newStatus, reason: "old route" }],
      }), (error) => error instanceof DevStateError && error.code === "INVALID_TRANSITION");
      assert.deepEqual(fx.store.lifecycleGet(fx.common), current);
      assert.deepEqual(fx.store.auditList(fx.common), audit);
    }
  } finally { fx.close(); }
});

test("invalidation cannot bypass work ownership or agent run closure", () => {
  const fx = fixture();
  try {
    const binding = prepareRoute(fx, "dev-req");
    fx.store.workPrepare({ ...fx.common, ...binding, work_item_id: "WIT-OWNED", skill: "dev-req", input_versions: [], expected_version: 0 });
    const work = fx.store.workClaim({ ...fx.common, work_item_id: "WIT-OWNED", agent_id: "owner", expected_version: 1 });
    const run = fx.store.agentRunBind({
      ...fx.common, run_id: "RUN-OWNED", work_item_id: "WIT-OWNED", agent_id: "owner",
      input_fingerprint: work.payload.input_fingerprint, expected_version: 0, claim_version: work.version,
    });
    const audit = fx.store.auditList(fx.common);
    for (const target of [work, run]) {
      for (const status of ["Prepared", "Running", "Completed", "Blocked", "Failed", "Cancelled"]) {
        assert.throws(() => fx.store.applyInvalidation({
          ...fx.common, invalidation_id: "INV-OWNER", expected_version: 0, reason: "changed inputs",
          targets: [{ object_type: target.object_type, object_id: target.object_id,
            expected_version: target.version, new_status: status, reason: "changed inputs" }],
        }), (error) => error instanceof DevStateError && error.code === "INVALID_TRANSITION");
      }
    }
    assert.deepEqual(fx.store.workGet({ ...fx.common, work_item_id: work.object_id }), work);
    assert.deepEqual(fx.store.agentRunList(fx.common), [run]);
    assert.deepEqual(fx.store.auditList(fx.common), audit);
    fx.store.workComplete({
      ...fx.common, work_item_id: work.object_id, expected_version: work.version, agent_id: "owner",
      input_fingerprint: work.payload.input_fingerprint, status: "Cancelled",
    });
    assert.equal(fx.store.agentRunList(fx.common)[0].status, "Cancelled");
  } finally { fx.close(); }
});

test("invalidation cannot promote professional artifacts or alter unrelated control objects", () => {
  const fx = fixture();
  try {
    const artifact = fx.store.artifactPut({
      ...fx.common, artifact_id: "REQ-INVALIDATE", artifact_type: "REQ", expected_version: 0, status: "Draft", payload: {},
    });
    const promotion = fx.store.promotionPrepare({
      ...fx.common, promotion_id: "PROM-INVALIDATE", expected_version: 0,
      source_ref: "REQ-INVALIDATE@v1", target_path: join(fx.project, "req.md"),
    });
    const audit = fx.store.auditList(fx.common);
    for (const [target, status] of [[artifact, "Approved"], [artifact, "Ready"], [artifact, "Pass"], [promotion, "Confirmed"]]) {
      assert.throws(() => fx.store.applyInvalidation({
        ...fx.common, invalidation_id: "INV-PROMOTE", expected_version: 0, reason: "changed inputs",
        targets: [{ object_type: target.object_type, object_id: target.object_id,
          expected_version: target.version, new_status: status, reason: "changed inputs" }],
      }), (error) => error instanceof DevStateError && error.code === "INVALID_TRANSITION");
      assert.deepEqual(fx.store.auditList(fx.common), audit);
    }
  } finally { fx.close(); }
});

function prepareHandoff(fx, handoffId = "HOF-001") {
  return fx.store.handoffPrepare({
    ...fx.common, handoff_id: handoffId, from: "dev-dsn", to: "dev-impl", reason: "design ready",
    inputs: ["DET-001@v1"], preserved_behavior: ["existing API remains compatible"], decisions: ["DDEC-001@v1"],
    unresolved: [], invalidated: [], expected_outputs: ["IMP"], entry_conditions: ["DET Baselined"], expected_version: 0,
  });
}

test("decision history survives scoped resolution and reopening across design handoffs", () => {
  const fx = fixture();
  try {
    const question = { key: "query", source: "REQ-001@v1", priority: "P0", owner: "product",
      impact: ["query", "export"], release: "business confirmation" };
    function record(id, from, to, unresolved, decisions, invalidated = []) {
      fx.store.handoffPrepare({
        ...fx.common, handoff_id: id, from, to, reason: "query policy",
        inputs: [question.source], unresolved, decisions, invalidated, expected_version: 0,
      });
      return fx.store.handoffGet({ ...fx.common, handoff_id: id }).payload;
    }
    const first = record("HOF-REQ", "dev-req", "dev-dsn", [question], []);
    const decision = { key: question.key, scope: "query", basis: "LOG-23@v2", owner: "product" };
    const second = record("HOF-DSN", "dev-dsn", "dev-impl",
      [{ ...first.unresolved[0], impact: ["export"] }], [decision]);
    assert.deepEqual(second.decisions, [decision]);
    assert.deepEqual(second.unresolved[0].impact, ["export"]);
    const reopen = record("HOF-RETURN", "dev-impl", "dev-req", [question], [], [decision.basis]);
    assert.deepEqual(reopen.invalidated, [decision.basis]);
    assert.deepEqual(reopen.unresolved, [question]);
    assert.deepEqual(fx.store.handoffGet({ ...fx.common, handoff_id: "HOF-REQ" }).payload.unresolved,
      [question]);
  } finally { fx.close(); }
});

test("HOF acknowledgement and acceptance preserve distinct decision evidence", () => {
  const fx = fixture();
  try {
    const prepared = prepareHandoff(fx);
    assert.equal(prepared.status, "Prepared");
    assert.equal(prepared.payload.protocol_version, "DEV-SUITE-8.1");
    assert.equal(prepared.payload.reason, "design ready");
    assert.deepEqual(prepared.payload.entry_conditions, ["DET Baselined"]);
    assert.equal(fx.store.handoffGet({ ...fx.common, handoff_id: "HOF-001" }).status, "Prepared");
    assert.deepEqual(fx.store.handoffList({ ...fx.common, status: "Prepared" }).map((item) => item.object_id), ["HOF-001"]);

    const acknowledged = fx.store.handoffAcknowledge({
      ...fx.common, handoff_id: "HOF-001", acknowledged_by: "implementation-owner", evidence: ["ack-001"], expected_version: 1,
    });
    assert.equal(acknowledged.status, "Acknowledged");
    assert.equal(acknowledged.payload.acknowledgement.acknowledged_by, "implementation-owner");

    const accepted = fx.store.handoffTransition({
      ...fx.common, handoff_id: "HOF-001", accepted_by: "implementation-owner", reason: "inputs verified",
      evidence: ["review-001"], expected_version: 2,
    }, "Accepted");
    assert.equal(accepted.status, "Accepted");
    assert.equal(accepted.payload.acceptance.accepted_by, "implementation-owner");
    assert.equal(accepted.payload.acceptance.accepted_at, "2026-08-20T00:00:00.000Z");
    assert.equal(accepted.payload.rejection, undefined);
  } finally { fx.close(); }
});

test("handoff prepare cannot reset existing decisions or append audit history", () => {
  for (const status of ["Prepared", "Acknowledged", "Accepted", "Rejected", "Superseded"]) {
    const fx = fixture();
    try {
      let current = prepareHandoff(fx);
      if (status === "Acknowledged") {
        current = fx.store.handoffAcknowledge({
          ...fx.common, handoff_id: "HOF-001", expected_version: current.version,
          acknowledged_by: "owner", evidence: ["receipt"],
        });
      } else if (status === "Accepted" || status === "Rejected") {
        current = fx.store.handoffTransition({
          ...fx.common, handoff_id: "HOF-001", expected_version: current.version,
          accepted_by: "owner", rejected_by: "owner", reason: "decision", evidence: ["review"],
        }, status);
      } else if (status === "Superseded") {
        current = fx.store.handoffSupersede({
          ...fx.common, handoff_id: "HOF-001", expected_version: current.version,
          superseded_by: "owner", reason: "replacement", evidence: ["HOF-002@v1"],
        });
      }
      const audit = fx.store.auditList(fx.common);
      assert.throws(() => fx.store.handoffPrepare({
        ...fx.common, handoff_id: "HOF-001", expected_version: current.version,
        from: "dev-dsn", to: "dev-impl", reason: "reset",
      }), (error) => error instanceof DevStateError && error.code === "INVALID_TRANSITION", status);
      assert.deepEqual(fx.store.handoffGet({ ...fx.common, handoff_id: "HOF-001" }), current);
      assert.deepEqual(fx.store.auditList(fx.common), audit);
      assert.equal(prepareHandoff(fx, "HOF-002").version, 1);
    } finally { fx.close(); }
  }
});

test("handoff prepare preserves supported protocol versions and rejects unsupported ones", () => {
  const fx = fixture();
  try {
    for (const protocol of ["DEV-SUITE-7.0", "DEV-SUITE-7.1", "DEV-SUITE-8.0", "DEV-SUITE-8.1"]) {
      const result = fx.store.handoffPrepare({
        ...fx.common, handoff_id: `HOF-${protocol}`, expected_version: 0,
        from: "dev-dsn", to: "dev-impl", reason: "design ready", protocol_version: protocol,
      });
      assert.equal(result.payload.protocol_version, protocol);
    }
    for (const protocol of ["DEV-SUITE-99.0", "", null]) {
      assert.throws(() => fx.store.handoffPrepare({
        ...fx.common, handoff_id: "HOF-INVALID", expected_version: 0,
        from: "dev-dsn", to: "dev-impl", reason: "design ready", protocol_version: protocol,
      }), (error) => error instanceof DevStateError && error.code === "INVALID_ARGUMENT");
    }
    assert.equal(fx.store.handoffGet({ ...fx.common, handoff_id: "HOF-INVALID" }), null);
  } finally { fx.close(); }
});

test("invalidation cannot reopen or fabricate handoff decisions and rolls back all targets", () => {
  const fx = fixture();
  try {
    prepareHandoff(fx);
    const accepted = fx.store.handoffTransition({
      ...fx.common, handoff_id: "HOF-001", expected_version: 1,
      accepted_by: "owner", reason: "verified", evidence: ["review"],
    }, "Accepted");
    const lcv = fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-HOF", expected_version: 0, status: "Current", payload: {},
    });
    const invalidation = (status) => ({
      ...fx.common, invalidation_id: "INV-HOF", expected_version: 0, reason: "inputs changed",
      targets: [
        { object_type: "LCV", object_id: "LCV-HOF", expected_version: 1, new_status: "Superseded", reason: "route changed" },
        { object_type: "HOF", object_id: "HOF-001", expected_version: 2, new_status: status, reason: "inputs changed" },
      ],
    });
    const audit = fx.store.auditList(fx.common);
    for (const status of ["Prepared", "Acknowledged", "Accepted", "Rejected"]) {
      assert.throws(() => fx.store.applyInvalidation(invalidation(status)),
        (error) => error instanceof DevStateError && error.code === "INVALID_TRANSITION");
      assert.deepEqual(fx.store.handoffGet({ ...fx.common, handoff_id: "HOF-001" }), accepted);
      assert.deepEqual(fx.store.lifecycleGet(fx.common), lcv);
      assert.deepEqual(fx.store.auditList(fx.common), audit);
    }
    const result = fx.store.applyInvalidation(invalidation("Superseded"));
    const handoff = result.targets[1];
    assert.equal(handoff.status, "Superseded");
    assert.deepEqual(handoff.payload.acceptance, accepted.payload.acceptance);
    assert.deepEqual(handoff.payload.supersession, {
      superseded_by: "dev-orch", superseded_at: "2026-08-20T00:00:00.000Z",
      reason: "inputs changed", evidence: ["INV-HOF@v1"],
    });
  } finally { fx.close(); }
});

test("HOF rejection and supersession use their own traceable records", () => {
  const fx = fixture();
  try {
    prepareHandoff(fx, "HOF-REJECT");
    const rejected = fx.store.handoffTransition({
      ...fx.common, handoff_id: "HOF-REJECT", rejected_by: "implementation-owner", reason: "input version stale",
      evidence: ["diff-001"], expected_version: 1,
    }, "Rejected");
    assert.equal(rejected.payload.rejection.rejected_by, "implementation-owner");
    assert.equal(rejected.payload.acceptance, undefined);

    const superseded = fx.store.handoffSupersede({
      ...fx.common, handoff_id: "HOF-REJECT", superseded_by: "lifecycle-owner", reason: "replacement HOF-002",
      evidence: ["HOF-002@v1"], expected_version: 2,
    });
    assert.equal(superseded.status, "Superseded");
    assert.equal(superseded.payload.supersession.superseded_by, "lifecycle-owner");
  } finally { fx.close(); }
});

test("CHG archival preserves terminal lifecycle status and rejects active changes", () => {
  const fx = fixture();
  try {
    fx.store.changeGetOrCreate({ ...fx.common, status: "Active", payload: {} });
    assert.throws(
      () => fx.store.archiveChange({ ...fx.common, archived_by: "lifecycle-owner", reason: "premature", expected_version: 1 }),
      (error) => error instanceof DevStateError && error.code === "INVALID_TRANSITION",
    );

    const terminalCommon = { ...fx.common, change_id: "CHG-TERMINAL" };
    const terminalDraft = fx.store.changeGetOrCreate({ ...terminalCommon, payload: {} }).change;
    const terminalActive = fx.store.changePut({ ...terminalCommon, status: "Active", payload: {}, expected_version: terminalDraft.version });
    fx.store.changePut({
      ...terminalCommon, status: "Completed", payload: { completion: { confirmed_by: "owner" } }, expected_version: terminalActive.version,
    });
    const archived = fx.store.archiveChange({
      ...terminalCommon, archived_by: "lifecycle-owner", reason: "retention policy", expected_version: 3,
    });
    assert.equal(archived.status, "Completed");
    assert.equal(archived.payload.archival.archived_by, "lifecycle-owner");
    assert.equal(archived.payload.archival.reason, "retention policy");
  } finally { fx.close(); }
});

test("promotion records intent and confirmation without writing the target", () => {
  const fx = fixture();
  try {
    const target = join(fx.project, "docs", "design.md");
    const prepared = fx.store.promotionPrepare({
      ...fx.common, promotion_id: "PROM-001", source_ref: "DET-001@v3", target_path: target,
      expected_hash: "sha256:abc", expected_version: 0,
    });
    assert.equal(prepared.payload.writes_project, false);
    assert.equal(existsSync(target), false);
    const confirmed = fx.store.promotionConfirm({
      ...fx.common, promotion_id: "PROM-001", actual_path: target, actual_hash: "sha256:abc",
      confirmed_by: "design-owner", expected_version: 1,
    });
    assert.equal(confirmed.status, "Confirmed");
    assert.equal(existsSync(target), false);
  } finally { fx.close(); }
});

test("promotion confirmation rejects a different target", () => {
  const fx = fixture();
  try {
    const target = join(fx.project, "docs", "design.md");
    fx.store.promotionPrepare({
      ...fx.common, promotion_id: "PROM-002", source_ref: "DET-001@v3", target_path: target,
      expected_hash: "sha256:abc", expected_version: 0,
    });
    assert.throws(
      () => fx.store.promotionConfirm({
        ...fx.common, promotion_id: "PROM-002", actual_path: join(fx.project, "other.md"), actual_hash: "sha256:abc",
        confirmed_by: "design-owner", expected_version: 1,
      }),
      (error) => error instanceof DevStateError && error.code === "PROMOTION_MISMATCH",
    );
  } finally { fx.close(); }
});

test("WIT survives unrelated LCV revisions but rejects dependency changes", () => {
  const fx = fixture();
  try {
    const protocol_version = "DEV-SUITE-8.1";
    const route = [
      routeNode("design", "G3", "dev-dsn", [], { expected_outputs: ["DET"] }),
      routeNode("build", "G4", "dev-impl", ["design"], { expected_outputs: ["IMP"] }),
      routeNode("review", "G4", "dev-cr", ["build"]),
    ];
    const first = fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-FINGERPRINT-1", expected_version: 0, status: "Current",
      payload: { protocol_version, summary: "first", route },
    });
    const prepared = fx.store.workPrepare({
      ...fx.common, work_item_id: "WIT-FINGERPRINT", skill: "dev-impl", input_versions: ["DET-1@v1"],
      lifecycle_route_ref: "LCV-FINGERPRINT-1@v1", route_version: first.version, node_id: "build",
      expected_version: 0,
    });
    assert.match(prepared.payload.route_fingerprint, /^[a-f0-9]{64}$/);
    const second = fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-FINGERPRINT-2", expected_version: 0, status: "Current",
      payload: { protocol_version, summary: "clarified", route: [...route.slice(0, 2), { ...route[2], expected_outputs: ["REV"] }] },
      supersedes_lifecycle_id: first.object_id, supersedes_expected_version: first.version,
    });
    const running = fx.store.workClaim({
      ...fx.common, work_item_id: "WIT-FINGERPRINT", agent_id: "impl-agent", expected_version: 1,
    });
    assert.equal(running.status, "Running");
    fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-FINGERPRINT-3", expected_version: 0, status: "Current",
      payload: { protocol_version, route: [{ ...route[0], expected_outputs: ["DET", "DVAL"] }, route[1], route[2]] },
      supersedes_lifecycle_id: second.object_id, supersedes_expected_version: second.version,
    });
    assert.throws(() => fx.store.workComplete({
      ...fx.common, work_item_id: "WIT-FINGERPRINT", agent_id: "impl-agent",
      input_fingerprint: running.payload.input_fingerprint, status: "Completed", expected_version: 2,
    }), (error) => error instanceof DevStateError && error.code === "STALE_ROUTE");
    assert.equal(fx.store.workGet({ ...fx.common, work_item_id: "WIT-FINGERPRINT" }).status, "Running");
  } finally { fx.close(); }
});

test("WIT completes after a metadata-only lifecycle revision", () => {
  const fx = fixture();
  try {
    const route = [{ node_id: "build", skill: "dev-impl", dependencies: [] }];
    const first = fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-META-1", expected_version: 0, status: "Current", payload: { route, summary: "first" },
    });
    fx.store.workPrepare({
      ...fx.common, work_item_id: "WIT-META", skill: "dev-impl", input_versions: ["DET-1@v1"],
      lifecycle_route_ref: "LCV-META-1@v1", route_version: first.version, node_id: "build", expected_version: 0,
    });
    const running = fx.store.workClaim({
      ...fx.common, work_item_id: "WIT-META", agent_id: "impl-agent", expected_version: 1,
    });
    fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-META-2", expected_version: 0, status: "Current",
      payload: { route, summary: "clarified" },
      supersedes_lifecycle_id: first.object_id, supersedes_expected_version: first.version,
    });
    const completed = fx.store.workComplete({
      ...fx.common, work_item_id: "WIT-META", agent_id: "impl-agent",
      input_fingerprint: running.payload.input_fingerprint, status: "Completed", expected_version: 2,
      outputs: ["IMP-1"], evidence: ["test"],
    });
    assert.equal(completed.status, "Completed");
  } finally { fx.close(); }
});

test("artifact lists filter before limiting and page beyond 200 objects with tied timestamps", () => {
  const fx = fixture();
  try {
    const req = fx.store.artifactPut({
      ...fx.common, artifact_id: "REQ-OLD", artifact_type: "REQ", expected_version: 0, status: "Ready", payload: {},
    });
    for (let index = 0; index < 205; index += 1) {
      fx.store.artifactPut({
        ...fx.common, artifact_id: `IMP-${String(index).padStart(3, "0")}`, artifact_type: "IMP",
        expected_version: 0, status: "Draft", payload: {},
      });
    }
    assert.deepEqual(fx.store.artifactList({ ...fx.common, artifact_type: "req", limit: 1 }), [req]);
    assert.deepEqual(fx.store.artifactList({ ...fx.common, artifact_type: "REQ", status: "Draft", limit: 1 }), []);
    const ids = [];
    let after;
    for (let pageNumber = 0; pageNumber < 4; pageNumber += 1) {
      const page = fx.store.artifactList({ ...fx.common, limit: 100, ...(after ? { after } : {}) });
      ids.push(...page.map((item) => item.object_id));
      if (page.length < 100) break;
      const last = page.at(-1);
      after = { updated_at: last.updated_at, object_type: last.object_type, object_id: last.object_id };
    }
    assert.equal(ids.length, 206);
    assert.equal(new Set(ids).size, 206);
    assert.equal(ids.at(-1), req.object_id);
    for (const invalidAfter of [null, [], {}, { updated_at: req.updated_at, object_type: "ARTIFACT" }]) {
      assert.throws(() => fx.store.artifactList({ ...fx.common, after: invalidAfter }),
        (error) => error instanceof DevStateError && error.code === "INVALID_ARGUMENT");
    }
  } finally { fx.close(); }
});

test("work list pagination advances across timestamps without losing tied records", () => {
  const fx = fixture();
  try {
    const binding = prepareRoute(fx, "dev-req");
    for (const [id, timestamp] of [
      ["WIT-OLD", "2026-08-19T00:00:00.000Z"],
      ["WIT-A", "2026-08-20T00:00:00.000Z"],
      ["WIT-B", "2026-08-20T00:00:00.000Z"],
    ]) {
      fx.store.clock = () => timestamp;
      fx.store.workPrepare({ ...fx.common, ...binding, work_item_id: id, skill: "dev-req", input_versions: [], expected_version: 0 });
    }
    const ids = [];
    let after;
    for (let index = 0; index < 4; index += 1) {
      const page = fx.store.workList({ ...fx.common, status: "Prepared", limit: 1, ...(after ? { after } : {}) });
      if (!page.length) break;
      ids.push(page[0].object_id);
      const last = page[0];
      after = { updated_at: last.updated_at, object_type: last.object_type, object_id: last.object_id };
    }
    assert.deepEqual(ids, ["WIT-A", "WIT-B", "WIT-OLD"]);
  } finally { fx.close(); }
});

test("agent run lists filter by work and agent before limiting", () => {
  const fx = fixture();
  try {
    const binding = prepareRoute(fx, "dev-req");
    const runs = [];
    for (const suffix of ["OLD", "NEW"]) {
      const workItemId = `WIT-${suffix}`;
      const agentId = `agent-${suffix}`;
      fx.store.workPrepare({ ...fx.common, ...binding, work_item_id: workItemId, skill: "dev-req", input_versions: [], expected_version: 0 });
      const work = fx.store.workClaim({ ...fx.common, work_item_id: workItemId, agent_id: agentId, expected_version: 1 });
      runs.push(fx.store.agentRunBind({
        ...fx.common, run_id: `RUN-${suffix}`, work_item_id: workItemId, agent_id: agentId,
        input_fingerprint: work.payload.input_fingerprint, expected_version: 0, claim_version: work.version,
      }));
    }
    for (const [index, suffix] of ["OLD", "NEW"].entries()) {
      assert.deepEqual(fx.store.agentRunList({ ...fx.common, work_item_id: `WIT-${suffix}`, limit: 1 }), [runs[index]]);
      assert.deepEqual(fx.store.agentRunList({ ...fx.common, agent_id: `agent-${suffix}`, status: "Running", limit: 1 }), [runs[index]]);
    }
    assert.deepEqual(fx.store.agentRunList({ ...fx.common, work_item_id: "WIT-OLD", agent_id: "agent-NEW", limit: 1 }), []);
    const first = fx.store.agentRunList({ ...fx.common, limit: 1 })[0];
    const after = { updated_at: first.updated_at, object_type: first.object_type, object_id: first.object_id };
    const second = fx.store.agentRunList({ ...fx.common, limit: 1, after });
    assert.equal(second.length, 1);
    assert.notEqual(second[0].object_id, first.object_id);
  } finally { fx.close(); }
});

test("artifactGet reads exact historical versions beyond auditList window", () => {
  const fx = fixture();
  try {
    let current;
    for (let version = 0; version < 502; version += 1) {
      current = fx.store.artifactPut({
        ...fx.common, artifact_id: "DET-HISTORY", artifact_type: "DET",
        expected_version: version, status: "Draft", payload: { revision: version + 1 },
      });
    }
    assert.equal(current.version, 502);
    assert.equal(fx.store.artifactGet({ ...fx.common, artifact_id: "DET-HISTORY" }).version, 502);
    const first = fx.store.artifactGet({ ...fx.common, artifact_id: "DET-HISTORY", version: 1 });
    assert.equal(first.payload.revision, 1);
    assert.equal(first.state_uri.endsWith("@v1"), true);
    assert.equal(fx.store.artifactGet({ ...fx.common, artifact_id: "DET-HISTORY", version: 503 }), null);
    assert.equal(fx.store.artifactGet({ ...fx.common, artifact_id: "missing", version: 1 }), null);
    assert.throws(() => fx.store.artifactGet({ ...fx.common, artifact_id: "DET-HISTORY", version: 0 }),
      (error) => error instanceof DevStateError && error.code === "INVALID_ARGUMENT");
  } finally { fx.close(); }
});

test("legacy route-bound WIT retains strict version checking", () => {
  const fx = fixture();
  try {
    const first = fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-LEGACY-BOUND-1", expected_version: 0, status: "Current",
      payload: { route: [{ node_id: "build", skill: "dev-impl", dependencies: [] }], summary: "old" },
    });
    fx.store.putObject({
      ...fx.common, object_type: "WIT", object_id: "WIT-LEGACY-BOUND",
      expected_version: 0, status: "Prepared",
      payload: {
        skill: "dev-impl", lifecycle_route_ref: "LCV-LEGACY-BOUND-1@v1",
        route_version: first.version, node_id: "build", attempt: 0,
      },
    });
    fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-LEGACY-BOUND-2", expected_version: 0, status: "Current",
      payload: { route: [{ node_id: "build", skill: "dev-impl", dependencies: [] }], summary: "new" },
      supersedes_lifecycle_id: first.object_id, supersedes_expected_version: first.version,
    });
    assert.throws(() => fx.store.workClaim({
      ...fx.common, work_item_id: "WIT-LEGACY-BOUND", agent_id: "impl-agent", expected_version: 1,
    }), (error) => error instanceof DevStateError && error.code === "STALE_ROUTE");
  } finally { fx.close(); }
});

test("dev-fix formal diagnosis is restricted to G0 before persistence", () => {
  for (const protocol_version of ["DEV-SUITE-8.0", "DEV-SUITE-8.1"]) {
    const fx = fixture();
    try {
      const write = (stage) => fx.store.lifecyclePut({
        ...fx.common, lifecycle_id: "LCV-FIX", expected_version: 0, status: "Current",
        payload: { protocol_version, route: [{
          node_id: "diagnosis", skill: "dev-fix", stage, applicability: "Applicable",
          dependencies: [], entry_conditions: [], expected_outputs: [], stop_conditions: [],
        }] },
      });
      for (const stage of ["G1", "G2", "G3", "G4", "G5"]) {
        assert.throws(() => write(stage), { code: "INVALID_ROUTE" });
      }
      assert.equal(fx.store.auditList(fx.common).length, 0);
      assert.equal(write("G0").version, 1);
    } finally { fx.close(); }
  }
});
