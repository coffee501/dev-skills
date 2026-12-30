import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { createInterface } from "node:readline";
import test from "node:test";

function startServer() {
  const stateHome = mkdtempSync(join(tmpdir(), "dev-state-mcp-"));
  const child = spawn(process.execPath, ["--disable-warning=ExperimentalWarning", resolve("dev-state/server/dev-state-server.mjs")], {
    cwd: resolve("."), env: { ...process.env, DEV_SKILLS_STATE_HOME: stateHome }, stdio: ["pipe", "pipe", "pipe"],
  });
  const lines = createInterface({ input: child.stdout, crlfDelay: Infinity });
  const queue = [];
  const waiters = [];
  lines.on("line", (line) => {
    const value = JSON.parse(line);
    const waiter = waiters.shift();
    if (waiter) waiter.resolve(value); else queue.push(value);
  });
  function receive() {
    if (queue.length) return Promise.resolve(queue.shift());
    return new Promise((resolvePromise, reject) => {
      const timer = setTimeout(() => reject(new Error("MCP response timeout")), 5000);
      waiters.push({ resolve: (value) => { clearTimeout(timer); resolvePromise(value); } });
    });
  }
  async function request(id, method, params = {}) {
    child.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", id, method, params })}\n`);
    return receive();
  }
  async function close() {
    child.stdin.end();
    await new Promise((resolvePromise) => child.once("exit", resolvePromise));
    rmSync(stateHome, { recursive: true, force: true });
  }
  return { child, request, close, stateHome };
}

test("MCP server initializes and exposes external-state tools", async () => {
  const server = startServer();
  try {
    const initialized = await server.request(1, "initialize", { protocolVersion: "2025-06-18" });
    assert.equal(initialized.result.serverInfo.name, "dev-state");
    const listed = await server.request(2, "tools/list");
    const names = new Set(listed.result.tools.map((tool) => tool.name));
    for (const name of [
      "workspace_resolve", "change_get", "change_put", "work_prepare", "handoff_prepare", "handoff_get", "handoff_list", "handoff_acknowledge",
      "work_get", "work_list", "agent_run_bind", "agent_run_list",
      "handoff_accept", "handoff_reject", "handoff_supersede", "promotion_prepare", "audit_list", "artifact_get",
    ]) assert.ok(names.has(name));
    const workPrepare = listed.result.tools.find((tool) => tool.name === "work_prepare");
    for (const field of ["lifecycle_route_ref", "route_version", "node_id"]) {
      assert.ok(workPrepare.inputSchema.required.includes(field));
      assert.ok(workPrepare.inputSchema.properties[field]);
    }
    const handoffPrepare = listed.result.tools.find((tool) => tool.name === "handoff_prepare");
    assert.deepEqual(handoffPrepare.inputSchema.properties.protocol_version.enum,
      ["DEV-SUITE-7.0", "DEV-SUITE-7.1", "DEV-SUITE-8.0", "DEV-SUITE-8.1"]);
    for (const name of ["artifact_list", "work_list", "agent_run_list", "handoff_list"]) {
      const after = listed.result.tools.find((tool) => tool.name === name).inputSchema.properties.after;
      assert.deepEqual(after, {
        type: "object", additionalProperties: false,
        properties: { updated_at: { type: "string" }, object_type: { type: "string" }, object_id: { type: "string" } },
        required: ["updated_at", "object_type", "object_id"],
      });
    }
    const resolved = await server.request(3, "tools/call", {
      name: "workspace_resolve", arguments: { project_path: resolve("."), display_name: "dev-skills" },
    });
    assert.ok(resolved.result.structuredContent.workspace_id.startsWith("WS-"));
  } finally { await server.close(); }
});

test("MCP object results preserve structured content and matching JSON text", async () => {
  const server = startServer();
  try {
    const response = await server.request(1, "tools/call", { name: "state_info" });
    assert.equal(response.error, undefined);
    assert.ok(response.result.structuredContent);
    assert.equal(typeof response.result.structuredContent, "object");
    assert.equal(Array.isArray(response.result.structuredContent), false);
    assert.deepEqual(response.result.content, [{ type: "text", text: JSON.stringify(response.result.structuredContent) }]);
  } finally { await server.close(); }
});

test("MCP empty and populated list results retain JSON text without non-object structured content", async () => {
  const server = startServer();
  try {
    const resolved = await server.request(1, "tools/call", {
      name: "workspace_resolve", arguments: { project_path: resolve(".") },
    });
    const common = {
      workspace_id: resolved.result.structuredContent.workspace_id,
      change_id: "CHG-MCP-LIST", actor: "dev-dsn", source: "test",
    };
    const empty = await server.request(2, "tools/call", { name: "artifact_list", arguments: common });
    const put = await server.request(3, "tools/call", { name: "artifact_put", arguments: {
      ...common, artifact_id: "DET-MCP-LIST", artifact_type: "DET", expected_version: 0,
      status: "Draft", payload: { value: 1 },
    } });
    const populated = await server.request(4, "tools/call", { name: "artifact_list", arguments: common });
    assert.equal(empty.error, undefined);
    assert.equal(populated.error, undefined);
    assert.deepEqual(empty.result.content, [{ type: "text", text: "[]" }]);
    assert.deepEqual(populated.result.content, [{ type: "text", text: JSON.stringify([put.result.structuredContent]) }]);
    assert.equal(Object.hasOwn(empty.result, "structuredContent"), false);
    assert.equal(Object.hasOwn(populated.result, "structuredContent"), false);
  } finally { await server.close(); }
});

test("MCP missing objects retain null JSON text without null structured content", async () => {
  const server = startServer();
  try {
    const resolved = await server.request(1, "tools/call", {
      name: "workspace_resolve", arguments: { project_path: resolve(".") },
    });
    const response = await server.request(2, "tools/call", {
      name: "change_get", arguments: {
        workspace_id: resolved.result.structuredContent.workspace_id, change_id: "CHG-MISSING",
      },
    });
    assert.equal(response.error, undefined);
    assert.deepEqual(response.result.content, [{ type: "text", text: "null" }]);
    assert.equal(Object.hasOwn(response.result, "structuredContent"), false);
  } finally { await server.close(); }
});

test("MCP artifact lists accept a cursor to read the next filtered page", async () => {
  const server = startServer();
  try {
    const resolved = await server.request(1, "tools/call", {
      name: "workspace_resolve", arguments: { project_path: resolve(".") },
    });
    const common = {
      workspace_id: resolved.result.structuredContent.workspace_id,
      change_id: "CHG-MCP-PAGES", actor: "dev-dsn", source: "test",
    };
    for (const [index, artifactId] of ["DET-MCP-PAGE-A", "DET-MCP-PAGE-B"].entries()) {
      const response = await server.request(index + 2, "tools/call", { name: "artifact_put", arguments: {
        ...common, artifact_id: artifactId, artifact_type: "DET", expected_version: 0, status: "Draft", payload: {},
      } });
      assert.equal(response.error, undefined);
    }
    const first = await server.request(4, "tools/call", { name: "artifact_list", arguments: {
      ...common, artifact_type: "DET", limit: 1,
    } });
    assert.equal(first.error, undefined);
    const firstPage = JSON.parse(first.result.content[0].text);
    assert.equal(firstPage.length, 1);
    const { updated_at, object_type, object_id } = firstPage[0];
    const second = await server.request(5, "tools/call", { name: "artifact_list", arguments: {
      ...common, artifact_type: "DET", limit: 1, after: { updated_at, object_type, object_id },
    } });
    assert.equal(second.error, undefined);
    const secondPage = JSON.parse(second.result.content[0].text);
    assert.equal(secondPage.length, 1);
    assert.notEqual(secondPage[0].object_id, object_id);
    assert.deepEqual(new Set([object_id, secondPage[0].object_id]), new Set(["DET-MCP-PAGE-A", "DET-MCP-PAGE-B"]));
    assert.equal(Object.hasOwn(first.result, "structuredContent"), false);
    assert.equal(Object.hasOwn(second.result, "structuredContent"), false);
  } finally { await server.close(); }
});

test("MCP work_cancel closes stale pending work and records cancellation evidence", async () => {
  const server = startServer();
  try {
    const tools = await server.request(1, "tools/list");
    const cancelTool = tools.result.tools.find((tool) => tool.name === "work_cancel");
    assert.ok(cancelTool, "work_cancel must be callable through MCP");
    for (const field of ["workspace_id", "change_id", "work_item_id", "expected_version", "reason", "actor", "source"]) {
      assert.ok(cancelTool.inputSchema.required.includes(field));
    }
    const resolved = await server.request(2, "tools/call", { name: "workspace_resolve", arguments: { project_path: resolve(".") } });
    const common = { workspace_id: resolved.result.structuredContent.workspace_id, change_id: "CHG-CANCEL", actor: "dev-orch", source: "test" };
    const route = await server.request(3, "tools/call", { name: "lifecycle_put", arguments: {
      ...common, lifecycle_id: "LCV-CANCEL-OLD", expected_version: 0, status: "Current",
      payload: { route: [{ node_id: "old", skill: "dev-req", dependencies: [] }] },
    } });
    assert.equal(route.error, undefined);
    const prepared = await server.request(4, "tools/call", { name: "work_prepare", arguments: {
      ...common, work_item_id: "WIT-MCP-CANCEL", skill: "dev-req", input_versions: ["REQ-1@v1"],
      lifecycle_route_ref: "LCV-CANCEL-OLD@v1", route_version: 1, node_id: "old", expected_version: 0,
    } });
    assert.equal(prepared.error, undefined);
    const replacement = await server.request(5, "tools/call", { name: "lifecycle_put", arguments: {
      ...common, lifecycle_id: "LCV-CANCEL-NEW", expected_version: 0, status: "Current",
      supersedes_lifecycle_id: "LCV-CANCEL-OLD", supersedes_expected_version: 1,
      payload: { route: [{ node_id: "new", skill: "dev-req", dependencies: [] }] },
    } });
    assert.equal(replacement.error, undefined);
    const stale = await server.request(6, "tools/call", { name: "work_cancel", arguments: {
      ...common, work_item_id: "WIT-MCP-CANCEL", expected_version: 0, reason: "route replaced",
    } });
    assert.equal(stale.error.data.code, "VERSION_CONFLICT");
    const cancelled = await server.request(7, "tools/call", { name: "work_cancel", arguments: {
      ...common, work_item_id: "WIT-MCP-CANCEL", expected_version: 1, reason: "route replaced",
    } });
    assert.equal(cancelled.error, undefined);
    assert.equal(cancelled.result.structuredContent.status, "Cancelled");
    assert.equal(cancelled.result.structuredContent.payload.attempt, 0);
    assert.equal(cancelled.result.structuredContent.payload.cancellation.reason, "route replaced");
    const audit = await server.request(8, "tools/call", { name: "audit_list", arguments: common });
    const snapshot = JSON.parse(audit.result.content[0].text)[0].snapshot;
    assert.deepEqual(snapshot, cancelled.result.structuredContent);
  } finally { await server.close(); }
});

test("MCP starts FIA alongside two implementations and reconciles only the complete candidate", async () => {
  const server = startServer();
  let id = 0;
  const call = async (name, args) => {
    const response = await server.request(++id, "tools/call", { name, arguments: args });
    if (response.error) return response.error.data.code;
    return response.result.structuredContent;
  };
  try {
    const workspace = await call("workspace_resolve", { project_path: resolve(".") });
    const common = { workspace_id: workspace.workspace_id, change_id: "CHG-FIA", actor: "dev-orch", source: "test" };
    const node = (node_id, skill, dependencies = []) => ({
      node_id, skill, stage: node_id === "draft" ? "G3" : "G4", applicability: "Applicable",
      dependencies, entry_conditions: [], expected_outputs: skill === "dev-impl" ? ["IMP", "BUILD"] : [], stop_conditions: [],
    });
    const route = [
      node("draft", "dev-fia"), node("read", "dev-impl"), node("write", "dev-impl"),
      node("check", "dev-fia", ["draft", "read", "write"]), node("review", "dev-cr", ["read", "write"]),
    ];
    const lifecycle = await call("lifecycle_put", {
      ...common, lifecycle_id: "LCV-FIA", expected_version: 0, status: "Current",
      payload: { protocol_version: "DEV-SUITE-8.1", route },
    });
    assert.equal(lifecycle.version, 1);
    const prepare = async (node_id, inputs = []) => {
      const work = { ...common, work_item_id: "WIT-" + node_id };
      const prepared = await call("work_prepare", {
        ...work, node_id, skill: route.find((item) => item.node_id === node_id).skill, expected_version: 0,
        input_versions: ["API-records@v1", ...inputs], lifecycle_route_ref: lifecycle.state_uri, route_version: lifecycle.version,
      });
      return () => call("work_claim", { ...work, agent_id: node_id, expected_version: prepared.version });
    };
    const complete = (claim, outputs, evidence = []) => call("work_complete", {
      ...common, work_item_id: claim.object_id, expected_version: claim.version, status: "Completed",
      agent_id: claim.payload.agent_id, input_fingerprint: claim.payload.input_fingerprint, outputs, evidence,
    });
    const [draft, read, write] = await Promise.all(["draft", "read", "write"].map(async (key) => (await prepare(key))()));
    const check = await prepare("check", ["FIA-records@v1", "IMP-read@v2", "IMP-write@v1"]);
    await complete(read, ["IMP-read@v2", "BUILD-read@v2"]);
    await complete(draft, ["FIA-records@v1"]);
    assert.equal(await check(), "STALE_INPUT");
    await complete(write, ["IMP-write@v1", "BUILD-write@v1"]);
    const result = await complete(await check(), ["FIA-records@v2"], ["comparison@v1"]);
    assert.equal(result.status, "Completed");
    assert.deepEqual(result.payload.outputs, ["FIA-records@v2"]);
    assert.deepEqual(result.payload.evidence, ["comparison@v1"]);
  } finally { await server.close(); }
});

test("MCP transports claim identity and refuses excluded targets", async () => {
  const server = startServer();
  let id = 0;
  const call = (name, args) => server.request(++id, "tools/call", { name, arguments: args });
  const value = (response) => {
    assert.equal(response.error, undefined);
    return response.result.structuredContent;
  };
  try {
    const workspace = value(await call("workspace_resolve", { project_path: resolve(".") }));
    const common = { workspace_id: workspace.workspace_id, change_id: "CHG-CLAIM", actor: "dev-orch", source: "test" };
    const node = {
      node_id: "test", stage: "G1", skill: "dev-test", applicability: "Applicable",
      dependencies: [], entry_conditions: [], expected_outputs: [], stop_conditions: [],
    };
    const lifecycle = value(await call("lifecycle_put", {
      ...common, lifecycle_id: "LCV-CLAIM", expected_version: 0, status: "Current",
      payload: { protocol_version: "DEV-SUITE-8.1", route: [node] },
    }));
    const prepared = value(await call("work_prepare", {
      ...common, work_item_id: "WIT-CLAIM", skill: "dev-test", input_versions: [], expected_version: 0,
      lifecycle_route_ref: lifecycle.state_uri, route_version: lifecycle.version, node_id: node.node_id,
    }));
    const first = value(await call("work_claim", { ...common, work_item_id: prepared.object_id, expected_version: prepared.version, agent_id: "same-agent" }));
    const completedArgs = {
      ...common, work_item_id: first.object_id, agent_id: "same-agent", input_fingerprint: first.payload.input_fingerprint,
    };
    const blocked = value(await call("work_complete", { ...completedArgs, expected_version: first.version, status: "Blocked" }));
    const retry = value(await call("work_claim", { ...common, work_item_id: first.object_id, expected_version: blocked.version, agent_id: "same-agent" }));
    const bindArgs = { ...completedArgs, run_id: "RUN-CLAIM", expected_version: 0 };
    assert.equal((await call("agent_run_bind", bindArgs)).error.data.code, "INVALID_ARGUMENT");
    assert.equal((await call("agent_run_bind", { ...bindArgs, claim_version: first.version })).error.data.code, "STALE_CLAIM");
    const run = value(await call("agent_run_bind", { ...bindArgs, claim_version: retry.version }));
    assert.equal(run.payload.claim_version, retry.version);
    assert.equal(run.payload.attempt, 2);
    value(await call("work_complete", { ...completedArgs, expected_version: retry.version, status: "Completed" }));
    const excluded = value(await call("lifecycle_put", {
      ...common, lifecycle_id: "LCV-EXCLUDED", expected_version: 0, status: "Current",
      supersedes_lifecycle_id: lifecycle.object_id, supersedes_expected_version: lifecycle.version,
      payload: { protocol_version: "DEV-SUITE-8.1", route: [{ ...node, applicability: "NotApplicable", applicability_reason: "excluded" }] },
    }));
    const rejected = await call("work_prepare", {
      ...common, work_item_id: "WIT-EXCLUDED", skill: "dev-test", input_versions: [], expected_version: 0,
      lifecycle_route_ref: excluded.state_uri, route_version: excluded.version, node_id: node.node_id,
    });
    assert.equal(rejected.error.data.code, "STALE_ROUTE");
  } finally { await server.close(); }
});

test("MCP promotion records specialist preparation and confirmation without writing project files", async () => {
  const server = startServer();
  try {
    const targetPath = join(server.stateHome, "target", "result.md");
    const resolved = await server.request(1, "tools/call", { name: "workspace_resolve", arguments: { project_path: resolve(".") } });
    const common = { workspace_id: resolved.result.structuredContent.workspace_id, change_id: "CHG-PROMOTION", actor: "dev-specialist", source: "test" };
    const prepared = await server.request(2, "tools/call", { name: "promotion_prepare", arguments: {
      ...common, promotion_id: "PROM-MCP", expected_version: 0,
      source_ref: "REQ-1@v1", target_path: targetPath, expected_hash: "sha256:expected",
    } });
    assert.equal(prepared.error, undefined);
    assert.equal(prepared.result.structuredContent.status, "Prepared");
    assert.equal(prepared.result.structuredContent.payload.authorization_required, true);
    const mismatch = await server.request(3, "tools/call", { name: "promotion_confirm", arguments: {
      ...common, promotion_id: "PROM-MCP", expected_version: 1,
      actual_path: targetPath, actual_hash: "sha256:different", confirmed_by: "specialist",
    } });
    assert.equal(mismatch.error.data.code, "PROMOTION_MISMATCH");
    const confirmed = await server.request(4, "tools/call", { name: "promotion_confirm", arguments: {
      ...common, promotion_id: "PROM-MCP", expected_version: 1,
      actual_path: targetPath, actual_hash: "sha256:expected", confirmed_by: "specialist",
      evidence: ["authorized-task-and-file-verification"],
    } });
    assert.equal(confirmed.error, undefined);
    assert.equal(confirmed.result.structuredContent.status, "Confirmed");
    assert.equal(confirmed.result.structuredContent.payload.writes_project, false);
    assert.equal(existsSync(targetPath), false);
  } finally { await server.close(); }
});

test("MCP handoff lifecycle records acknowledgement and acceptance", async () => {
  const server = startServer();
  try {
    const resolved = await server.request(1, "tools/call", {
      name: "workspace_resolve", arguments: { project_path: resolve("."), display_name: "dev-skills" },
    });
    const common = {
      workspace_id: resolved.result.structuredContent.workspace_id, change_id: "CHG-MCP", actor: "dev-orch", source: "test",
    };
    const prepared = await server.request(2, "tools/call", {
      name: "handoff_prepare", arguments: {
        ...common, handoff_id: "HOF-MCP", protocol_version: "DEV-SUITE-8.0",
        from: "dev-dsn", to: "dev-impl", reason: "design ready",
        inputs: ["DET-001@v1"], preserved_behavior: [], decisions: [], unresolved: [], invalidated: [],
        expected_outputs: ["IMP"], entry_conditions: ["DET Baselined"], expected_version: 0,
      },
    });
    assert.equal(prepared.result.structuredContent.status, "Prepared");
    const acknowledged = await server.request(3, "tools/call", {
      name: "handoff_acknowledge", arguments: {
        ...common, handoff_id: "HOF-MCP", acknowledged_by: "implementation-owner", evidence: [], expected_version: 1,
      },
    });
    assert.equal(acknowledged.result.structuredContent.status, "Acknowledged");
    const accepted = await server.request(4, "tools/call", {
      name: "handoff_accept", arguments: {
        ...common, handoff_id: "HOF-MCP", accepted_by: "implementation-owner", reason: "inputs verified",
        evidence: ["review-001"], expected_version: 2,
      },
    });
    assert.equal(accepted.result.structuredContent.payload.acceptance.accepted_by, "implementation-owner");
    assert.equal(accepted.result.structuredContent.payload.protocol_version, "DEV-SUITE-8.0");
    const reset = await server.request(5, "tools/call", {
      name: "handoff_prepare", arguments: {
        ...common, handoff_id: "HOF-MCP", from: "dev-dsn", to: "dev-impl",
        reason: "reset decision", expected_version: 3,
      },
    });
    assert.equal(reset.error.data.code, "INVALID_TRANSITION");
    const current = await server.request(6, "tools/call", {
      name: "handoff_get", arguments: { ...common, handoff_id: "HOF-MCP" },
    });
    assert.deepEqual(current.result.structuredContent, accepted.result.structuredContent);
  } finally { await server.close(); }
});

test("MCP lifecycle views retain LCV identities across atomic replacement", async () => {
  const server = startServer();
  try {
    const resolved = await server.request(1, "tools/call", {
      name: "workspace_resolve", arguments: { project_path: resolve("."), display_name: "dev-skills" },
    });
    const common = {
      workspace_id: resolved.result.structuredContent.workspace_id, change_id: "CHG-LCV", actor: "dev-orch", source: "test",
    };
    const first = await server.request(2, "tools/call", {
      name: "lifecycle_put", arguments: {
        ...common, lifecycle_id: "LCV-MCP-001", expected_version: 0, status: "Current", payload: { route_version: 1 },
      },
    });
    assert.equal(first.result.structuredContent.object_id, "LCV-MCP-001");
    const second = await server.request(3, "tools/call", {
      name: "lifecycle_put", arguments: {
        ...common, lifecycle_id: "LCV-MCP-002", expected_version: 0, status: "Current", payload: { route_version: 2 },
        supersedes_lifecycle_id: "LCV-MCP-001", supersedes_expected_version: 1,
      },
    });
    assert.equal(second.result.structuredContent.object_id, "LCV-MCP-002");
    const current = await server.request(4, "tools/call", { name: "lifecycle_get", arguments: common });
    assert.equal(current.result.structuredContent.object_id, "LCV-MCP-002");
  } finally { await server.close(); }
});

test("MCP tool failures return structured errors", async () => {
  const server = startServer();
  try {
    const response = await server.request(1, "tools/call", { name: "unknown", arguments: {} });
    assert.equal(response.error.code, -32601);
    assert.equal(response.error.data.code, "METHOD_NOT_FOUND");
  } finally { await server.close(); }
});

test("MCP artifact_get returns an exact historical snapshot", async () => {
  const server = startServer();
  try {
    const resolved = await server.request(1, "tools/call", {
      name: "workspace_resolve", arguments: { project_path: resolve("."), display_name: "dev-skills" },
    });
    const common = {
      workspace_id: resolved.result.structuredContent.workspace_id,
      change_id: "CHG-ARTIFACT-HISTORY", actor: "dev-dsn", source: "test",
    };
    await server.request(2, "tools/call", { name: "artifact_put", arguments: {
      ...common, artifact_id: "DET-MCP", artifact_type: "DET", expected_version: 0, status: "Draft", payload: { value: 1 },
    } });
    await server.request(3, "tools/call", { name: "artifact_put", arguments: {
      ...common, artifact_id: "DET-MCP", artifact_type: "DET", expected_version: 1, status: "Accepted", payload: { value: 2 },
    } });
    const historical = await server.request(4, "tools/call", { name: "artifact_get", arguments: {
      workspace_id: common.workspace_id, change_id: common.change_id, artifact_id: "DET-MCP", version: 1,
    } });
    assert.equal(historical.result.structuredContent.version, 1);
    assert.equal(historical.result.structuredContent.payload.value, 1);
  } finally { await server.close(); }
});
