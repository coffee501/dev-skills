import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { StateStore } from "../server/state-store.mjs";
import { DevStateMcpServer } from "../server/dev-state-server.mjs";

function fixture() {
  const root = mkdtempSync(join(tmpdir(), "dev-state-execution-"));
  const store = new StateStore({ stateHome: join(root, "state"), projectRoot: join(root, "project") });
  const workspace = store.resolveWorkspace({ project_path: join(root, "project") });
  const common = { workspace_id: workspace.workspace_id, change_id: "CHG-EXECUTION", actor: "dev-orch", source: "test" };
  const node = (applicability = "Applicable") => ({
    node_id: "tests", stage: "G1", skill: "dev-test", applicability,
    ...(applicability === "NotApplicable" ? { applicability_reason: "excluded by owner" } : {}),
    dependencies: [], entry_conditions: [], expected_outputs: [], stop_conditions: [],
  });
  const lifecycle = store.lifecyclePut({
    ...common, lifecycle_id: "LCV-EXECUTION", expected_version: 0, status: "Current",
    payload: { protocol_version: "DEV-SUITE-8.1", route: [node()] },
  });
  return {
    store, common,
    prepare(id = "WIT-EXECUTION") {
      return store.workPrepare({
        ...common, work_item_id: id, skill: "dev-test", input_versions: ["REQ-001@v1"],
        lifecycle_route_ref: lifecycle.state_uri, route_version: lifecycle.version, node_id: "tests", expected_version: 0,
      });
    },
    exclude() {
      return store.lifecyclePut({
        ...common, lifecycle_id: "LCV-EXCLUDED", expected_version: 0, status: "Current",
        supersedes_lifecycle_id: lifecycle.object_id, supersedes_expected_version: lifecycle.version,
        payload: { protocol_version: "DEV-SUITE-8.1", route: [node("NotApplicable")] },
      });
    },
    close() { store.close(); rmSync(root, { recursive: true, force: true }); },
  };
}

function claim(fx, work) {
  return fx.store.workClaim({ ...fx.common, work_item_id: work.object_id, expected_version: work.version, agent_id: "same-agent" });
}

function binding(fx, work, runId) {
  return {
    ...fx.common, work_item_id: work.object_id, run_id: runId, agent_id: "same-agent",
    input_fingerprint: work.payload.input_fingerprint, claim_version: work.version, expected_version: 0,
  };
}

function completion(fx, work, status) {
  return {
    ...fx.common, work_item_id: work.object_id, expected_version: work.version,
    agent_id: "same-agent", input_fingerprint: work.payload.input_fingerprint, status,
  };
}

test("MCP rejects a delayed prior-claim run binding after same-agent retry", async () => {
  const fx = fixture();
  try {
    const server = new DevStateMcpServer(fx.store);
    const call = async (name, args) => (await server.handle({ method: "tools/call", params: { name, arguments: args } })).structuredContent;
    const first = await call("work_claim", { ...fx.common, work_item_id: fx.prepare().object_id, expected_version: 1, agent_id: "same-agent" });
    const delayed = binding(fx, first, "RUN-DELAYED");
    const blocked = await call("work_complete", completion(fx, first, "Blocked"));
    const second = await call("work_claim", { ...fx.common, work_item_id: first.object_id, expected_version: blocked.version, agent_id: "same-agent" });
    const auditBefore = fx.store.auditList(fx.common);
    await assert.rejects(call("agent_run_bind", delayed), { code: "STALE_CLAIM" });
    assert.deepEqual(fx.store.agentRunList(fx.common), []);
    assert.deepEqual(fx.store.auditList(fx.common), auditBefore);
    await assert.rejects(call("work_complete", completion(fx, first, "Completed")), { code: "VERSION_CONFLICT" });
    const currentRun = await call("agent_run_bind", binding(fx, second, "RUN-CURRENT"));
    assert.equal(currentRun.payload.claim_version, second.version);
    assert.equal(currentRun.payload.attempt, 2);
    await call("work_complete", completion(fx, second, "Completed"));
    assert.equal(fx.store.agentRunList(fx.common)[0].status, "Completed");
    const listed = await server.handle({ method: "tools/list" });
    const tool = listed.tools.find((item) => item.name === "agent_run_bind");
    assert.ok(tool.inputSchema.required.includes("claim_version"));
    assert.deepEqual(tool.inputSchema.properties.claim_version, { type: "integer", minimum: 1 });
  } finally { fx.close(); }
});

test("run binding requires a positive claim version and preserves state on rejection", () => {
  const fx = fixture();
  try {
    const running = claim(fx, fx.prepare());
    const args = binding(fx, running, "RUN-INVALID");
    for (const claimVersion of [undefined, 0, -1, "2", 2.5]) {
      assert.throws(() => fx.store.agentRunBind({ ...args, claim_version: claimVersion }), { code: "INVALID_ARGUMENT" });
    }
    assert.throws(() => fx.store.agentRunBind({ ...args, claim_version: running.version + 1 }), { code: "STALE_CLAIM" });
    assert.deepEqual(fx.store.agentRunList(fx.common), []);
  } finally { fx.close(); }
});

for (const priorStatus of ["Running", "Completed"]) {
  test(`run identity cannot be rebound from ${priorStatus} to another work item`, () => {
    const fx = fixture();
    try {
      const first = claim(fx, fx.prepare("WIT-FIRST"));
      const original = fx.store.agentRunBind(binding(fx, first, "RUN-IMMUTABLE"));
      if (priorStatus === "Completed") fx.store.workComplete(completion(fx, first, "Completed"));
      const second = claim(fx, fx.prepare("WIT-SECOND"));
      const before = fx.store.agentRunList(fx.common);
      const auditBefore = fx.store.auditList(fx.common);
      assert.throws(() => fx.store.agentRunBind({
        ...binding(fx, second, original.object_id), expected_version: priorStatus === "Completed" ? 2 : 1,
      }), { code: "INVALID_TRANSITION" });
      assert.deepEqual(fx.store.agentRunList(fx.common), before);
      assert.deepEqual(fx.store.auditList(fx.common), auditBefore);
    } finally { fx.close(); }
  });
}

for (const runClaim of [undefined, 999]) {
  test(`unverified run claim ${runClaim} prevents success but permits safe cleanup and retry`, () => {
    const fx = fixture();
    try {
      const running = claim(fx, fx.prepare());
      const run = fx.store.putObject({
        ...fx.common, object_type: "AGENT_RUN", object_id: "RUN-UNVERIFIED", expected_version: 0, status: "Running",
        payload: {
          work_item_id: running.object_id, agent_id: "same-agent", input_fingerprint: running.payload.input_fingerprint,
          ...(runClaim === undefined ? {} : { claim_version: runClaim }),
        },
      });
      const auditBefore = fx.store.auditList(fx.common);
      assert.throws(() => fx.store.workComplete(completion(fx, running, "Completed")), { code: "STALE_CLAIM" });
      assert.deepEqual(fx.store.workGet({ ...fx.common, work_item_id: running.object_id }), running);
      assert.deepEqual(fx.store.agentRunList(fx.common), [run]);
      assert.deepEqual(fx.store.auditList(fx.common), auditBefore);
      const blocked = fx.store.workComplete(completion(fx, running, "Blocked"));
      const closed = fx.store.agentRunList(fx.common)[0];
      assert.equal(closed.status, "Blocked");
      assert.equal(closed.payload.claim_version, runClaim);
      assert.equal(closed.payload.claim_cleanup.work_claim_version, running.version);
      const retry = claim(fx, blocked);
      fx.store.agentRunBind(binding(fx, retry, "RUN-VERIFIED"));
      assert.equal(fx.store.workComplete(completion(fx, retry, "Completed")).status, "Completed");
      assert.equal(fx.store.agentRunList({ ...fx.common, status: "Completed" }).length, 1);
    } finally { fx.close(); }
  });
}

test("NotApplicable target cannot create a work item", () => {
  const fx = fixture();
  try {
    const excluded = fx.exclude();
    const auditBefore = fx.store.auditList(fx.common);
    assert.throws(() => fx.store.workPrepare({
      ...fx.common, work_item_id: "WIT-EXCLUDED", skill: "dev-test", input_versions: [], expected_version: 0,
      lifecycle_route_ref: excluded.state_uri, route_version: excluded.version, node_id: "tests",
    }), { code: "STALE_ROUTE" });
    assert.deepEqual(fx.store.workList(fx.common), []);
    assert.deepEqual(fx.store.auditList(fx.common), auditBefore);
  } finally { fx.close(); }
});

test("work prepared before exclusion cannot be claimed and remains cancellable", () => {
  const fx = fixture();
  try {
    const prepared = fx.prepare();
    fx.exclude();
    assert.throws(() => claim(fx, prepared), { code: "STALE_ROUTE" });
    assert.equal(fx.store.workCancel({ ...fx.common, work_item_id: prepared.object_id, expected_version: prepared.version, reason: "excluded" }).status, "Cancelled");
  } finally { fx.close(); }
});

for (const status of ["Blocked", "Failed", "Cancelled"]) {
  test(`exclusion rejects run binding and success while preserving ${status} cleanup`, () => {
    const fx = fixture();
    try {
      const running = claim(fx, fx.prepare());
      fx.store.agentRunBind(binding(fx, running, "RUN-BEFORE-EXCLUSION"));
      fx.exclude();
      assert.throws(() => fx.store.agentRunBind(binding(fx, running, "RUN-AFTER-EXCLUSION")), { code: "STALE_ROUTE" });
      assert.throws(() => fx.store.workComplete(completion(fx, running, "Completed")), { code: "STALE_ROUTE" });
      assert.equal(fx.store.workComplete(completion(fx, running, status)).status, status);
      assert.equal(fx.store.agentRunList(fx.common)[0].status, status);
    } finally { fx.close(); }
  });
}

test("an excluded dependency does not by itself exclude an Applicable target", () => {
  const fx = fixture();
  try {
    const current = fx.store.lifecycleGet(fx.common);
    const next = fx.store.lifecyclePut({
      ...fx.common, lifecycle_id: "LCV-DEPENDENCY", expected_version: 0, status: "Current",
      supersedes_lifecycle_id: current.object_id, supersedes_expected_version: current.version,
      payload: { protocol_version: "DEV-SUITE-8.1", route: [
        { ...current.payload.route[0], node_id: "optional", applicability: "NotApplicable", applicability_reason: "not needed" },
        { ...current.payload.route[0], dependencies: ["optional"] },
      ] },
    });
    const prepared = fx.store.workPrepare({
      ...fx.common, work_item_id: "WIT-TARGET", skill: "dev-test", input_versions: [], expected_version: 0,
      lifecycle_route_ref: next.state_uri, route_version: next.version, node_id: "tests",
    });
    assert.equal(claim(fx, prepared).status, "Running");
  } finally { fx.close(); }
});
