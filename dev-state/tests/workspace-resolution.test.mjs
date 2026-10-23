import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { DevStateError, StateStore } from "../server/state-store.mjs";

function fixture() {
  const root = mkdtempSync(join(tmpdir(), "dev-state-workspace-resolution-"));
  let tick = 0;
  const store = new StateStore({ stateHome: join(root, "state"), clock: () => `tick-${++tick}` });
  return {
    root, store,
    snapshot() {
      return {
        workspaces: store.db.prepare("SELECT * FROM workspaces ORDER BY workspace_id").all(),
        bindings: store.db.prepare("SELECT * FROM workspace_bindings ORDER BY binding_path").all(),
      };
    },
    close() { store.close(); rmSync(root, { recursive: true, force: true }); },
  };
}

const hasCode = (code) => (error) => error instanceof DevStateError && error.code === code;

test("worktree resolved through a shared Git directory keeps its identity without the Git hint", () => {
  const fx = fixture();
  try {
    const gitCommonDir = join(fx.root, "repository.git");
    const first = fx.store.resolveWorkspace({ project_path: join(fx.root, "worktree-a"), git_common_dir: gitCommonDir });
    const secondPath = join(fx.root, "worktree-b");
    const second = fx.store.resolveWorkspace({ project_path: secondPath, git_common_dir: gitCommonDir });
    assert.equal(second.workspace_id, first.workspace_id);
    const change = fx.store.changeGetOrCreate({
      workspace_id: first.workspace_id, change_id: "CHG-SHARED", actor: "test", source: "test", payload: {},
    }).change;
    const withoutHint = fx.store.resolveWorkspace({ project_path: secondPath });
    assert.equal(withoutHint.workspace_id, first.workspace_id);
    assert.deepEqual(fx.store.changeGet({ workspace_id: withoutHint.workspace_id, change_id: "CHG-SHARED" }), change);
  } finally { fx.close(); }
});

test("adding a Git common directory preserves a project-only identity and records metadata", () => {
  const fx = fixture();
  try {
    const projectPath = join(fx.root, "project");
    const gitCommonDir = join(fx.root, "repository.git");
    const original = fx.store.resolveWorkspace({ project_path: projectPath });
    const enriched = fx.store.resolveWorkspace({
      project_path: projectPath, git_common_dir: gitCommonDir, display_name: "enriched", remote_fingerprint: "remote:shared",
    });
    assert.equal(enriched.workspace_id, original.workspace_id);
    assert.equal(enriched.display_name, "enriched");
    assert.equal(enriched.remote_fingerprint, "remote:shared");
    assert.ok(enriched.git_common_dir);
    const projectLookup = fx.store.resolveWorkspace({ project_path: projectPath });
    assert.equal(projectLookup.workspace_id, original.workspace_id);
    assert.equal(projectLookup.display_name, "enriched");
    const worktreeLookup = fx.store.resolveWorkspace({ project_path: join(fx.root, "another-worktree"), git_common_dir: gitCommonDir });
    assert.equal(worktreeLookup.workspace_id, original.workspace_id);
    assert.equal(worktreeLookup.display_name, "enriched");
    assert.equal(fx.snapshot().workspaces.length, 1);
  } finally { fx.close(); }
});

for (const bindingKind of ["project", "common", "new-common"]) {
test(`an explicit identity conflicting with a known ${bindingKind} path rejects without metadata or binding changes`, () => {
  const fx = fixture();
  try {
    const firstPath = join(fx.root, "first");
    const gitCommonDir = join(fx.root, "first.git");
    fx.store.resolveWorkspace({ project_path: firstPath, git_common_dir: gitCommonDir });
    const second = fx.store.resolveWorkspace({ project_path: join(fx.root, "second") });
    const before = fx.snapshot();
    assert.throws(() => fx.store.resolveWorkspace({
      project_path: bindingKind === "common" ? join(fx.root, "unbound-project") : firstPath,
      git_common_dir: bindingKind === "project" ? undefined : bindingKind === "common" ? gitCommonDir : join(fx.root, "new.git"),
      workspace_id: second.workspace_id,
      display_name: "must not persist", remote_fingerprint: "must not persist",
    }), hasCode("CONFLICT"));
    assert.deepEqual(fx.snapshot(), before);
  } finally { fx.close(); }
});
}

test("conflicting project and Git bindings reject atomically", () => {
  const fx = fixture();
  try {
    const projectPath = join(fx.root, "first");
    const gitCommonDir = join(fx.root, "second.git");
    fx.store.resolveWorkspace({ project_path: projectPath });
    fx.store.resolveWorkspace({ project_path: join(fx.root, "second"), git_common_dir: gitCommonDir });
    const before = fx.snapshot();
    assert.throws(() => fx.store.resolveWorkspace({ project_path: projectPath, git_common_dir: gitCommonDir, display_name: "must not persist" }), hasCode("CONFLICT"));
    assert.deepEqual(fx.snapshot(), before);
  } finally { fx.close(); }
});

test("an existing explicit identity can register a moved project without merging equal remotes", () => {
  const fx = fixture();
  try {
    const first = fx.store.resolveWorkspace({ project_path: join(fx.root, "first"), remote_fingerprint: "remote:shared" });
    const second = fx.store.resolveWorkspace({ project_path: join(fx.root, "second"), remote_fingerprint: "remote:shared" });
    assert.notEqual(second.workspace_id, first.workspace_id);
    const movedPath = join(fx.root, "moved");
    const moved = fx.store.resolveWorkspace({ project_path: movedPath, workspace_id: first.workspace_id });
    assert.equal(moved.workspace_id, first.workspace_id);
    assert.equal(fx.store.resolveWorkspace({ project_path: movedPath }).workspace_id, first.workspace_id);
  } finally { fx.close(); }
});

test("an unknown explicit identity rejects even when its project path is already bound", () => {
  const fx = fixture();
  try {
    const projectPath = join(fx.root, "project");
    fx.store.resolveWorkspace({ project_path: projectPath });
    const before = fx.snapshot();
    assert.throws(() => fx.store.resolveWorkspace({ project_path: projectPath, workspace_id: "WS-FFFFFFFFFFFF" }), hasCode("NOT_FOUND"));
    assert.deepEqual(fx.snapshot(), before);
  } finally { fx.close(); }
});
