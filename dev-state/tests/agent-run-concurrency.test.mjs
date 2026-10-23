import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { StateStore } from "../server/state-store.mjs";

function fixture() {
  const root = mkdtempSync(join(tmpdir(), "dev-state-run-race-"));
  const stores = [];
  try {
    const stateHome = join(root, "external-state");
    const binding = new StateStore({ stateHome });
    stores.push(binding);
    const completion = new StateStore({ stateHome });
    stores.push(completion);
    // A synchronous peer cannot wait for this stack to release its lock.
    completion.db.exec("PRAGMA busy_timeout = 0");
    const workspace = binding.resolveWorkspace({ project_path: join(root, "project") });
    const common = {
      workspace_id: workspace.workspace_id, change_id: "CHG-RACE", actor: "dev-orch", source: "test",
    };
    const lifecycle = binding.lifecyclePut({
      ...common, lifecycle_id: "LCV-RACE", expected_version: 0, status: "Current",
      payload: { route: [{ node_id: "review", skill: "dev-cr", dependencies: [] }] },
    });
    binding.workPrepare({
      ...common, work_item_id: "WIT-RACE", expected_version: 0, skill: "dev-cr",
      lifecycle_route_ref: `${lifecycle.object_id}@v${lifecycle.version}`,
      route_version: lifecycle.version, node_id: "review", input_versions: ["IMP-001@v1"],
    });
    const running = binding.workClaim({
      ...common, work_item_id: "WIT-RACE", expected_version: 1, agent_id: "review-agent",
    });
    return {
      binding, completion, common, running,
      close() {
        try { for (const store of stores) store.close(); }
        finally { rmSync(root, { recursive: true, force: true }); }
      },
    };
  } catch (error) {
    try { for (const store of stores) store.close(); }
    finally { rmSync(root, { recursive: true, force: true }); }
    throw error;
  }
}

// Pause after the real SQLite read has produced the WIT snapshot. This models
// another connection completing work at precisely the read/write race boundary,
// without sleeps, worker timing assumptions, or production scheduling hooks.
function afterWorkRead(store, workItemId, action) {
  const prepare = store.db.prepare;
  let fired = false;
  store.db.prepare = function (sql, ...args) {
    const statement = prepare.call(this, sql, ...args);
    if (/SELECT \* FROM objects WHERE/.test(sql)) {
      const get = statement.get;
      statement.get = function (...bindings) {
        const row = get.apply(this, bindings);
        if (!fired && bindings[2] === "WIT" && bindings[3] === workItemId) {
          fired = true;
          action();
        }
        return row;
      };
    }
    return statement;
  };
  return {
    get fired() { return fired; },
    restore() { store.db.prepare = prepare; },
  };
}

for (const outcome of ["Completed", "Blocked-cancel", "Blocked-retry"]) {
  test(`agent run bind and concurrent ${outcome} completion leave no orphan Running run`, () => {
    const fx = fixture();
    let checkpoint;
    try {
      const status = outcome === "Completed" ? "Completed" : "Blocked";
      const completeInput = {
        ...fx.common, work_item_id: fx.running.object_id, expected_version: fx.running.version,
        agent_id: "review-agent", input_fingerprint: fx.running.payload.input_fingerprint,
        status, result: { reason: "concurrent completion" },
      };
      let completed;
      checkpoint = afterWorkRead(fx.binding, fx.running.object_id, () => {
        try { completed = fx.completion.workComplete(completeInput); }
        catch (error) {
          // SQLITE_BUSY means binding holds the write lock. The competing
          // operation retries after that transaction has committed.
          if (error.errcode !== 5) throw error;
        }
      });
      try {
        fx.binding.agentRunBind({
          ...fx.common, run_id: "RUN-RACE", work_item_id: fx.running.object_id, expected_version: 0,
          agent_id: "review-agent", input_fingerprint: fx.running.payload.input_fingerprint, claim_version: fx.running.version,
        });
      } catch (error) {
        // A completion that wins the ordering may legitimately reject binding.
        if (!completed || error.code !== "INVALID_TRANSITION") throw error;
      } finally { checkpoint.restore(); }
      assert.ok(checkpoint.fired, "the competing completion must run after the WIT database read");
      completed ||= fx.completion.workComplete(completeInput);
      assert.equal(fx.completion.workGet({ ...fx.common, work_item_id: fx.running.object_id }).status, status);
      const runs = fx.completion.agentRunList({ ...fx.common, work_item_id: fx.running.object_id });
      assert.deepEqual(runs.filter((run) => run.status === "Running"), [],
        `${status} work must not retain an orphan Running agent run`);
      for (const run of runs) assert.equal(run.status, status);

      if (outcome === "Blocked-cancel") {
        const cancelled = fx.completion.workCancel({
          ...fx.common, work_item_id: completed.object_id, expected_version: completed.version,
          reason: "withdraw blocked work",
        });
        assert.equal(cancelled.status, "Cancelled");
      } else if (outcome === "Blocked-retry") {
        const retry = fx.completion.workClaim({
          ...fx.common, work_item_id: completed.object_id, expected_version: completed.version, agent_id: "retry-agent",
        });
        fx.completion.agentRunBind({
          ...fx.common, run_id: "RUN-RETRY", work_item_id: retry.object_id, expected_version: 0,
          agent_id: "retry-agent", input_fingerprint: retry.payload.input_fingerprint, claim_version: retry.version,
        });
        assert.equal(fx.completion.workComplete({
          ...fx.common, work_item_id: retry.object_id, expected_version: retry.version,
          agent_id: "retry-agent", input_fingerprint: retry.payload.input_fingerprint, status: "Completed",
        }).status, "Completed");
        assert.deepEqual(fx.completion.agentRunList({
          ...fx.common, work_item_id: retry.object_id, status: "Running",
        }), []);
      }
    } finally {
      checkpoint?.restore();
      fx.close();
    }
  });
}
