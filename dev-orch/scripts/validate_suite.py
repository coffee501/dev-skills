#!/usr/bin/env python3
"""Validate the structure and cross-skill contracts of the Dev Skill suite."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path


SUITE_ROOT = Path(__file__).resolve().parents[2]
EXPECTED_LIFECYCLE_SKILLS = {
    "dev-ctx", "dev-fix", "dev-req", "dev-dsn", "dev-impl", "dev-cr",
    "dev-fia", "dev-test", "dev-val",
}
EXPECTED_SKILLS = EXPECTED_LIFECYCLE_SKILLS | {"dev-spec"}
CONTROL_SKILLS = {"dev-orch"}
EXECUTION_SKILLS = {"dev-impl", "dev-val"}
EXPLICIT_ONLY_SKILLS = EXECUTION_SKILLS | {"dev-ctx"}
RETIRED_COMPONENTS = {"dev-hld", "dev-lld", "dev-lc", "dev-lifecycle", "dev-rel", "dev-ops", "dev-biz"}
EXPECTED_ROUTE_STAGES = {"G0", "G1", "G2", "G3", "G4", "G5"}
COMMON_FIELDS = {
    "protocol_version", "id", "type", "change", "version", "status", "owner",
    "sources", "applies_to", "risks", "evidence", "updated_at",
}
EXPECTED_CASES = {
    "local-design-decision", "brownfield-feature-change", "low-risk-defect-fix", "high-risk-data-migration",
    "test-automation-loop", "validation-failure-feedback-loop",
    "handoff-rejection-and-rework", "standalone-skill-use", "frontend-interface-alignment", "existing-contract-direct",
}
EXPECTED_ORCHESTRATION_CASES = {
    "single-stage-direct-route", "brownfield-end-to-end", "migration-development-readiness",
    "handoff-rejection-replan", "input-version-invalidation", "depth-limit-fallback",
    "external-state-unavailable", "promotion-boundary", "frontend-consumer-alignment",
    "codex-session-coordinate", "codex-native-unavailable", "missing-lifecycle-route", "business-understanding-direct",
    "technical-guide-direct", "verified-observation-direct", "business-discovery-direct",
    "feature-context-direct", "business-question-direct", "rule-specification-direct",
    "design-architecture-only", "design-detail-only", "design-local-decision",
    "existing-contract-direct",
}


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"unable to load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _state_tool_names(plugin_name: str, operations: set[str]) -> set[str]:
    plugin_server = re.sub(r"[^A-Za-z0-9_-]", "_", f"plugin_{plugin_name}_dev_state")
    return {
        f"mcp__{server}__{operation}"
        for server in ("dev_state", plugin_server)
        for operation in operations
    }


def _skill_description(frontmatter: str) -> str:
    match = re.search(r"(?m)^description:[ \t]*(.+)$", frontmatter)
    return match.group(1).strip().strip('"') if match else ""


def _guidance(text: str) -> str:
    """Ignore comments, fenced examples and typesetting in guidance checks."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"(?ms)^[ \t]*(`{3}|~~~).*?^[ \t]*\1[ \t]*$", "", text)
    return re.sub(r"[\s*`]", "", text)


def _check_guidance(root: Path) -> list[str]:
    errors = []
    # Catch explicit conflicts. Evaluate broader intent with the paired trials
    # in tests/forward-evaluation.md, not a canonical sentence or outline.
    test_path = root / "dev-test/SKILL.md"
    test = _guidance(test_path.read_text(encoding="utf-8")) if test_path.is_file() else ""
    actions = r"(?:测试设计|设计测试|测试场景|场景草案|TSC|TC)"
    denial = r"(?:禁止|不得|不允许|不能|不应|不)"
    starts = r"(?:从|在|于|自)?G1(?:阶段)?(?:启动|开始|起草|开展|设计|建立|进行)"
    has_start = any(re.search(actions, sentence) and re.search(r"(?<!无)G1(?!\d)", sentence)
                    for sentence in re.split(r"[。！？；]", test))
    if not has_start or re.search(
        rf"{denial}(?:{actions}{starts}|{starts}{actions})|{actions}{denial}{starts}", test
    ):
        errors.append("dev-test: missing or conflicting G1 test design guidance")
    for path in ("dev-impl/references/implementation-unit.md", "dev-cr/references/review-checklist.md",
                 "dev-test/references/delivery.md", "dev-val/references/validation-workflow.md"):
        if not (root / path).is_file():
            errors.append(f"missing guidance: {path}")
            continue
        text = _guidance((root / path).read_text(encoding="utf-8"))
        for rule in re.split(r"[。！？]", text):
            if "版本" in rule and re.search(r"不(?:应|得)?(?:仅|只)(?:将依赖|影响依赖|阻塞依赖)", rule):
                errors.append(f"{path}: version gaps must stay scoped to dependent work")
                break
    return errors


def validate_suite(root: Path = SUITE_ROOT) -> list[str]:
    errors: list[str] = []
    for name in sorted(RETIRED_COMPONENTS):
        for relative in (
            name, f".claude/skills/{name}", f".agents/skills/{name}", f".codex/skills/{name}",
            f".claude/commands/{name}.md",
            f".claude/agents/{name}.md", f".codex/agents/{name}.toml",
        ):
            if (root / relative).exists():
                errors.append(f"retired component path must remain absent: {relative}")
    version_path = root / "VERSION"
    try:
        suite_version = version_path.read_text(encoding="utf-8").strip()
        if not re.fullmatch(r"\d+\.\d+\.\d+", suite_version):
            errors.append("VERSION must contain a semantic version")
    except OSError as exc:
        suite_version = ""
        errors.append(f"unable to read VERSION: {exc}")
    found = {path.name for path in root.glob("dev-*") if (path / "SKILL.md").is_file()}
    if found != EXPECTED_SKILLS:
        errors.append(f"skill set mismatch: expected {sorted(EXPECTED_SKILLS)}, found {sorted(found)}")

    required_contract_surfaces = {
        ".github/workflows/validate.yml",
        "VERSION",
        "scripts/validate_all.py",
        "dev-orch/scripts/validate_artifact_envelope.py",
        "dev-orch/AGENT.md",
        "dev-orch/references/capability-routing.md",
        "dev-orch/references/outline.md",
        ".codex/agents/dev-orch.toml",
        ".claude/agents/dev-specialist.md",
        ".agents/skills/dev-ctx/SKILL.md",
        ".agents/skills/dev-ctx/agents/openai.yaml",
        ".agents/skills/dev-spec/SKILL.md",
        ".agents/skills/dev-orch/SKILL.md",
        ".agents/skills/dev-orch/agents/openai.yaml",
        "dev-orch/references/rule-impact.md",
        "dev-orch/references/rule-reconciliation.md",
        "dev-orch/scripts/check_rule_coordination.py",
        "dev-spec/references/rule-library.md",
        "dev-spec/references/business-knowledge.md",
        "dev-spec/scripts/prepare_rule_bundle.py",
        "dev-spec/references/prepare-bundle.md",
        "dev-spec/scripts/validate_rule_increment.py",
        "dev-spec/scripts/archive_rule_increment.py",
        "dev-spec/scripts/validate_rule_impact.py",
        "dev-spec/scripts/validate_rule_merge.py",
        "dev-spec/scripts/validate_release_mappings.py",
        "dev-spec/tests/test_skill_contract.py",
        "dev-spec/tests/test_rule_increment.py",
        "dev-spec/tests/test_archive_increment.py",
        "dev-spec/tests/test_rule_impact.py",
        "dev-spec/tests/test_rule_merge.py",
        "dev-spec/tests/test_release_mappings.py",
        "dev-ctx/tests/test_skill_contract.py",
        "dev-req/tests/test_skill_contract.py",
        "dev-dsn/tests/test_skill_contract.py",
        "dev-dsn/tests/test_design_evidence.py",
        "dev-dsn/scripts/check_design.py",
        ".agents/skills/dev-dsn/SKILL.md",
        "dev-dsn/references/architecture.md",
        "dev-dsn/references/architecture-outline.md",
        "dev-dsn/references/outline.md",
        "dev-impl/scripts/validate_implementation_artifact.py",
        "dev-impl/tests/test_skill_contract.py",
        "dev-req/references/outline.md",
        "dev-ctx/references/technical-knowledge.md",
        "dev-ctx/references/consumer-views.md",
        "dev-ctx/references/outline.md",
        "dev-ctx/references/business-analysis.md",
        "dev-ctx/references/completeness.md",
        "dev-fia/references/outline.md",
        "dev-cr/references/outline.md",
        "dev-impl/references/outline.md",
        "dev-val/references/outline.md",
        "dev-test/references/output-contracts.md",
        "dev-test/scripts/validate_test_artifact.py",
        "dev-test/tests/test_skill_contract.py",
    }
    for relative in sorted(required_contract_surfaces):
        if not (root / relative).is_file():
            errors.append(f"missing contract validation surface: {relative}")

    runner_path = root / "scripts" / "validate_all.py"
    if runner_path.is_file():
        runner_text = runner_path.read_text(encoding="utf-8")
        for token in (
            "dev-req/scripts/validate.ps1", "dev-state/tests/state-store.test.mjs",
            "dev-state/tests/mcp-server.test.mjs", "Node.js 22.5",
        ):
            if token not in runner_text:
                errors.append(f"complete validation runner missing {token}")

    workflow_path = root / ".github" / "workflows" / "validate.yml"
    if workflow_path.is_file():
        workflow_text = workflow_path.read_text(encoding="utf-8")
        for token in ("ubuntu-latest", "windows-latest", "python scripts/validate_all.py"):
            if token not in workflow_text:
                errors.append(f"validation workflow missing {token}")

    link_pattern = re.compile(r"\[[^\]]+\]\(([^)#]+)(?:#[^)]+)?\)")
    skill_descriptions: dict[str, str] = {}
    for skill_name in sorted(EXPECTED_SKILLS & found):
        skill_root = root / skill_name
        skill = (skill_root / "SKILL.md").read_text(encoding="utf-8")
        if len(skill.splitlines()) > 500:
            errors.append(f"{skill_name}: SKILL.md exceeds 500 lines")
        match = re.match(r"\A---\n(?P<body>.*?)\n---\n", skill, re.DOTALL)
        if match is None:
            errors.append(f"{skill_name}: invalid frontmatter")
        else:
            keys = sorted(re.findall(r"(?m)^([A-Za-z0-9_-]+):", match.group("body")))
            if keys != ["description", "name"]:
                errors.append(f"{skill_name}: frontmatter must contain only name and description")
            if not re.search(rf"(?m)^name:\s*{re.escape(skill_name)}\s*$", match.group("body")):
                errors.append(f"{skill_name}: frontmatter name mismatch")
            description = _skill_description(match.group("body"))
            if description:
                skill_descriptions[skill_name] = description
            else:
                errors.append(f"{skill_name}: frontmatter description is missing")
        manifest_path = skill_root / "agents" / "openai.yaml"
        if not manifest_path.is_file():
            errors.append(f"{skill_name}: missing agents/openai.yaml")
        else:
            manifest = manifest_path.read_text(encoding="utf-8")
            if not re.search(r'(?m)^\s*display_name:\s*"[^\"]+"\s*$', manifest):
                errors.append(f"{skill_name}: display_name is missing")
            short = re.search(r'(?m)^\s*short_description:\s*"([^\"]+)"\s*$', manifest)
            if short is None or not 25 <= len(short.group(1)) <= 64:
                errors.append(f"{skill_name}: short_description must contain 25-64 characters")
            if f"${skill_name}" not in manifest:
                errors.append(f"{skill_name}: default_prompt must mention ${skill_name}")
            policy = re.search(r"allow_implicit_invocation:\s*(true|false)", manifest)
            if policy is None:
                errors.append(f"{skill_name}: implicit invocation policy must be explicit")
            else:
                expected_policy = "false" if skill_name in EXPLICIT_ONLY_SKILLS else "true"
                if policy.group(1) != expected_policy:
                    errors.append(f"{skill_name}: Codex invocation policy must be {expected_policy}")
        if skill_name in EXPECTED_LIFECYCLE_SKILLS and not re.search(
            r"协议[^。！？]*(?:不可用|缺失|缺少|无法|未加载|不可访问)|(?:无|无法|缺少|缺失)[^。！？]*协议", _guidance(skill)
        ):
            errors.append(f"{skill_name}: standalone fallback is missing")

    for name in sorted(found | CONTROL_SKILLS):
        for path in (root / name).rglob("*.md"):
            runtime = "tests" not in path.relative_to(root / name).parts
            text = path.read_text(encoding="utf-8")
            if runtime:
                for directory in set(re.findall(r"\btests[/\\](examples|archive)[/\\]", text)):
                    errors.append(f"{path.relative_to(root)}: runtime guidance imports tests/{directory}")
            for target in link_pattern.findall(text):
                if re.match(r"^[a-z][a-z0-9+.-]*:", target):
                    continue
                resolved = (path.parent / target).resolve()
                if not resolved.exists():
                    errors.append(f"broken link: {path.relative_to(root)} -> {target}")
                elif not resolved.is_relative_to(root.resolve()):
                    errors.append(f"link escapes suite: {path.relative_to(root)} -> {target}")
                elif runtime and "tests" in resolved.relative_to(root.resolve()).parts:
                    errors.append(f"{path.relative_to(root)}: runtime link to test fixture {target}")

    plugin_path = root / ".claude-plugin" / "plugin.json"
    plugin = {}
    try:
        plugin = json.loads(plugin_path.read_text(encoding="utf-8"))
        if plugin.get("name") != "dev-skills":
            errors.append("Claude plugin name must remain dev-skills")
        expected_skill_entries = {f"./.claude/skills/{name}" for name in EXPECTED_SKILLS | {"dev-orch"}}
        actual_skill_entries = set(plugin.get("skills", []))
        if actual_skill_entries != expected_skill_entries:
            errors.append("Claude plugin skill registry does not match the suite")
        if set(plugin.get("agents", [])) != {
            "./.claude/agents/dev-orch.md", "./.claude/agents/dev-specialist.md",
        }:
            errors.append("Claude plugin must register dev-orch and dev-specialist agents")
        if plugin.get("version") != suite_version:
            errors.append("Claude plugin version must match VERSION")
        mcp = plugin.get("mcpServers", {}).get("dev_state", {})
        if mcp.get("command") != "node":
            errors.append("Claude plugin dev_state MCP must use the bundled Node server")
        if "${CLAUDE_PLUGIN_ROOT}/dev-state/server/dev-state-server.mjs" not in mcp.get("args", []):
            errors.append("Claude plugin dev_state MCP server path is invalid")
        if mcp.get("cwd") != "${CLAUDE_PLUGIN_ROOT}":
            errors.append("Claude plugin dev_state MCP must run from CLAUDE_PLUGIN_ROOT")
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"unable to read Claude plugin manifest: {exc}")

    marketplace_path = root / ".claude-plugin" / "marketplace.json"
    try:
        marketplace = json.loads(marketplace_path.read_text(encoding="utf-8"))
        entries = [item for item in marketplace.get("plugins", []) if item.get("name") == "dev-skills"]
        if len(entries) != 1:
            errors.append("Claude marketplace must register exactly one dev-skills plugin")
        elif entries[0].get("source") != "./" or entries[0].get("version") != suite_version:
            errors.append("Claude marketplace dev-skills entry must use source ./ and match VERSION")
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"unable to read Claude marketplace manifest: {exc}")

    for skill_name in sorted(EXPECTED_SKILLS):
        adapter_path = root / ".claude" / "skills" / skill_name / "SKILL.md"
        if not adapter_path.is_file():
            errors.append(f"{skill_name}: missing Claude Code skill adapter")
            continue
        adapter = adapter_path.read_text(encoding="utf-8")
        if not re.search(rf"(?m)^name:\s*{re.escape(skill_name)}\s*$", adapter):
            errors.append(f"{skill_name}: Claude adapter name mismatch")
        frontmatter = re.match(r"\A---\n(?P<body>.*?)\n---\n", adapter, re.DOTALL)
        description = _skill_description(frontmatter.group("body")) if frontmatter else ""
        if not description or description != skill_descriptions.get(skill_name):
            errors.append(f"{skill_name}: Claude adapter description must match the core")
        expected_disabled = "true" if skill_name in EXPLICIT_ONLY_SKILLS else "false"
        if not re.search(rf"(?m)^disable-model-invocation:\s*{expected_disabled}\s*$", adapter):
            errors.append(f"{skill_name}: Claude invocation policy mismatch")
        expected_core = f"../../../{skill_name}/SKILL.md"
        if expected_core not in adapter:
            errors.append(f"{skill_name}: Claude adapter does not reference its core")

    agent_path = root / ".claude" / "agents" / "dev-orch.md"
    if not agent_path.is_file():
        errors.append("Claude Code dev-orch agent is missing")
    else:
        agent = agent_path.read_text(encoding="utf-8")
        required_agent_tokens = {
            "name: dev-orch", "model: inherit", "effort: high", "Skill", "Agent",
            "CHG", "HOF", "LCV", "WIT", "Prepared", "Accepted",
            "workspace_resolve",
            "../../dev-orch/AGENT.md", "${CLAUDE_PLUGIN_ROOT}/dev-orch/AGENT.md",
        }
        for token in sorted(required_agent_tokens):
            if token not in agent:
                errors.append(f"Claude Code dev-orch agent missing {token}")
        tools = re.search(r"(?m)^tools:\s*(.+)$", agent)
        if tools is None:
            errors.append("Claude Code dev-orch agent must declare a tool allowlist")
        else:
            allowed = {item.strip() for item in tools.group(1).split(",")}
            state_operations = {
                "state_info", "workspace_resolve", "change_get", "lifecycle_get",
                "change_get_or_create", "change_put", "lifecycle_put", "handoff_prepare",
                "handoff_get", "handoff_list", "handoff_acknowledge", "handoff_accept",
                "handoff_reject", "handoff_supersede", "invalidation_apply", "change_archive",
                "artifact_list", "artifact_get", "work_prepare", "work_get", "work_list",
                "work_claim", "work_complete", "work_cancel", "agent_run_bind",
                "agent_run_list", "audit_list",
            }
            expected_agent_tools = {
                "Read", "Glob", "Grep", "Skill", "Agent", "SendMessage", "TaskStop",
            } | _state_tool_names(plugin.get("name", "dev-skills"), state_operations)
            if allowed != expected_agent_tools:
                errors.append("Claude Code dev-orch agent tool allowlist is invalid")
            forbidden_state_tools = _state_tool_names(plugin.get("name", "dev-skills"), {
                "artifact_put", "promotion_prepare", "promotion_confirm",
            })
            if any("*" in name for name in allowed) or allowed & forbidden_state_tools:
                errors.append("Claude Code dev-orch agent must not receive specialist or promotion mutation tools")
        if not re.search(r"(?m)^disallowedTools:\s*.*\bWrite\b.*\bEdit\b.*\bBash\b", agent):
            errors.append("Claude Code dev-orch agent must deny direct mutation tools")

    specialist_path = root / ".claude" / "agents" / "dev-specialist.md"
    if specialist_path.is_file():
        specialist = specialist_path.read_text(encoding="utf-8")
        tools = re.search(r"(?m)^tools:\s*(.+)$", specialist)
        expected_specialist_tools = {
            "Read", "Glob", "Grep", "Skill", "Write", "Edit", "Bash",
        } | _state_tool_names(plugin.get("name", "dev-skills"), {
            "state_info", "workspace_resolve", "artifact_get", "artifact_put",
            "promotion_prepare", "promotion_confirm",
        })
        if tools is None or {item.strip() for item in tools.group(1).split(",")} != expected_specialist_tools:
            errors.append("Claude Code dev-specialist agent tool allowlist is invalid")

    command_path = root / ".claude" / "skills" / "dev-orch" / "SKILL.md"
    if not command_path.is_file():
        errors.append("Claude Code dev-orch slash command is missing")
    else:
        command = command_path.read_text(encoding="utf-8")
        required_command_tokens = {
            "name: dev-orch", "disable-model-invocation: true", "context: fork",
            "agent: dev-orch", "background: false", "$ARGUMENTS",
            "/dev-skills:dev-orch",
            "../../../dev-orch/AGENT.md",
        }
        for token in sorted(required_command_tokens):
            if token not in command:
                errors.append(f"Claude Code dev-orch command missing {token}")

    readme = root / "README.md"
    if not readme.is_file():
        errors.append("suite README.md is missing")
    else:
        readme_text = readme.read_text(encoding="utf-8")
        for skill_name in sorted(EXPECTED_SKILLS | {"dev-orch"}):
            if not re.search(rf"(?<![a-z0-9-]){re.escape(skill_name)}(?![a-z0-9-])", readme_text):
                errors.append(f"README.md missing module {skill_name}")
        for token in (
            "REQ", "AC", "TSC", "TC", "IMP(kind=test-automation)", "GATE",
            suite_version, "scripts/validate_all.py", "dev-cr/tests", "dev-impl/tests", "dev-test/tests", "dev-val/tests",
        ):
            if token not in readme_text:
                errors.append(f"README.md missing test lifecycle rule: {token}")
        for target in link_pattern.findall(readme_text):
            if re.match(r"^[a-z][a-z0-9+.-]*:", target):
                continue
            resolved = (root / target).resolve()
            if not resolved.exists():
                errors.append(f"broken link: README.md -> {target}")
            elif not resolved.is_relative_to(root.resolve()):
                errors.append(f"link escapes suite: README.md -> {target}")

    artifact_contract = (root / "dev-orch" / "references" / "artifact-contract.md").read_text(encoding="utf-8")
    for token in (
        "DEV-SUITE-8.0", "DEV-SUITE-8.1", "dev-cr", "REV", "dev-fia", "FIA", "dev-orch", "WIT",
        "TSC", "TC", "Draft", "IMP(kind=test-automation)", "GATE", "BUILD",
    ):
        if token not in artifact_contract:
            errors.append(f"artifact contract missing {token}")

    lifecycle_contract = (root / "dev-orch" / "references" / "lifecycle-state-model.md").read_text(encoding="utf-8")
    for token in (
        "G1", "REQ", "RULE", "AC", "G5", "GATE", "AUT", "Ready", "IMP(kind=test-automation)",
        "BUILD", "Passed", "REV", "Approved", "Prepared", "Acknowledged", "Accepted", "Rejected", "Superseded",
    ):
        if token not in lifecycle_contract:
            errors.append(f"lifecycle contract missing test lifecycle rule: {token}")

    orchestration_interface = root / "dev-orch" / "references" / "orchestration-interface.md"
    if not orchestration_interface.is_file():
        errors.append("lifecycle-orchestration interface is missing")
    else:
        interface_text = orchestration_interface.read_text(encoding="utf-8")
        for token in (
            "lifecycle_route_ref", "route_change_request", "coordination_status: Completed",
            "node_id", "dev-cr",
            "capability_isolation: prompt-only",
        ):
            if token not in interface_text:
                errors.append(f"lifecycle-orchestration interface missing {token}")

    orchestrator_agent = (root / "dev-orch" / "AGENT.md").read_text(encoding="utf-8")
    for token in ("capability-routing.md", "outline.md", "CHG", "handoff-contract.md", "dev-cr", "CompensatingControls",
                  "session-coordinate", "durable-coordinate", "lifecycle_route_ref", "route_change_request", "coordination_status: Completed", "orchestration-interface.md"):
        if token not in orchestrator_agent:
            errors.append(f"dev-orch missing governance or execution boundary: {token}")

    launcher = (root / ".agents" / "skills" / "dev-orch" / "SKILL.md").read_text(encoding="utf-8")
    if "../../../dev-orch/AGENT.md" not in launcher or len(launcher.splitlines()) > 20:
        errors.append("Codex dev-orch launcher must remain thin and reference AGENT.md")
    if (root / "dev-orch" / "SKILL.md").exists() or (root / "dev-orch" / "agents" / "openai.yaml").exists():
        errors.append("dev-orch agent core must not contain a Skill entry")
    launcher_metadata = (root / ".agents" / "skills" / "dev-orch" / "agents" / "openai.yaml").read_text(encoding="utf-8")
    for target in link_pattern.findall(launcher):
        resolved = (root / ".agents" / "skills" / "dev-orch" / target).resolve()
        if not resolved.is_file() or not resolved.is_relative_to(root.resolve()):
            errors.append(f"broken Codex dev-orch launcher link: {target}")
    if "allow_implicit_invocation: false" not in launcher_metadata:
        errors.append("Codex dev-orch launcher must require explicit invocation")
    codex_agent = (root / ".codex" / "agents" / "dev-orch.toml").read_text(encoding="utf-8")
    for token in ('name = "dev-orch"', "developer_instructions", "dev-orch/AGENT.md"):
        if token not in codex_agent:
            errors.append(f"Codex dev-orch agent missing {token}")

    errors.extend(_check_guidance(root))
    for relative, identifiers in {
        "dev-test/SKILL.md": ("IMP(kind=test-automation)", "AUT", "Ready"),
        "dev-impl/SKILL.md": ("IMP", "BUILD", "references/implementation-unit.md"),
        "dev-impl/references/outline.md": ("IMP", "BUILD"),
        "dev-impl/references/implementation-unit.md": ("IMP", "BUILD", "review_refs", "exit_code"),
        "dev-val/SKILL.md": ("G5", "GATE", "confirmation_record"),
    }.items():
        path = root / relative
        text = _guidance(path.read_text(encoding="utf-8")) if path.is_file() else ""
        for token in identifiers:
            if token not in text:
                errors.append(f"{relative}: missing protocol identifier {token}")
    for skill_name in ("dev-cr", "dev-impl", "dev-val"):
        if "references/outline.md" not in (root / skill_name / "SKILL.md").read_text(encoding="utf-8"):
            errors.append(f"{skill_name}: user-facing outline link is missing")

    complexity_contract = root / "dev-orch" / "references" / "complexity-governance.md"
    if not complexity_contract.is_file():
        errors.append("complexity and decomposition governance contract is missing")
    else:
        complexity_text = complexity_contract.read_text(encoding="utf-8")
        for token in ("DET", "IMP", "TC", "WIT"):
            if token not in _guidance(complexity_text):
                errors.append(f"complexity governance missing scope: {token}")
        complexity_consumers = {"dev-orch", "dev-dsn", "dev-impl", "dev-cr", "dev-test"}
        for skill_name in sorted(complexity_consumers):
            skill_path = (root / "dev-orch" / "AGENT.md") if skill_name == "dev-orch" else (root / skill_name / "SKILL.md")
            skill_text = skill_path.read_text(encoding="utf-8")
            if "complexity-governance.md" not in skill_text:
                errors.append(f"{skill_name}: complexity governance link is missing")

    external_contract = root / "dev-orch" / "references" / "external-state-contract.md"
    if not external_contract.is_file():
        errors.append("external state contract is missing")
    else:
        external_text = external_contract.read_text(encoding="utf-8")
        for token in (
            "DEV_SKILLS_STATE_HOME", "CLAUDE_PLUGIN_DATA", "WIT", "expected_version",
            "promotion_prepare", "session-coordinate", "state_persistence: none",
            "lifecycle_id", "LCV-*",
        ):
            if token not in external_text:
                errors.append(f"external state contract missing {token}")

    platform_mapping = root / "dev-orch" / "references" / "platform-mapping.md"
    if not platform_mapping.is_file():
        errors.append("dev-orch platform mapping is missing")
    else:
        mapping_text = platform_mapping.read_text(encoding="utf-8")
        for token in (
            "$dev-orch", "spawn_agent", "followup_task", "send_message", "list_agents",
            "interrupt_agent", "wait_agent", "session-coordinate", "durable-coordinate",
            "/dev-skills:dev-orch", "Agent", "SendMessage", "TaskStop",
            "lifecycle_route_status: missing",
        ):
            if token not in mapping_text:
                errors.append(f"dev-orch platform mapping missing {token}")

    state_files = [
        root / "dev-state" / "server" / "state-store.mjs",
        root / "dev-state" / "server" / "dev-state-server.mjs",
        root / "dev-state" / "tests" / "state-store.test.mjs",
        root / "dev-state" / "tests" / "mcp-server.test.mjs",
    ]
    for path in state_files:
        if not path.is_file():
            errors.append(f"external state component missing: {path.relative_to(root)}")
    state_store_path = root / "dev-state" / "server" / "state-store.mjs"
    if state_store_path.is_file():
        state_store = state_store_path.read_text(encoding="utf-8")
        for registry, expected in {
            "CHANGE_STATUSES": {"Draft", "Active", "Completed", "Cancelled", "Superseded"},
            "LIFECYCLE_STATUSES": {"Current", "Superseded"},
            "ROUTE_SKILLS": EXPECTED_LIFECYCLE_SKILLS,
            "ROUTE_STAGES": EXPECTED_ROUTE_STAGES,
        }.items():
            declaration = re.search(
                rf"\bconst\s+{registry}\s*=\s*new Set\(\s*(\[[\s\S]*?\])\s*\)", state_store
            )
            members = set(re.findall(r"""["']([^"']+)["']""", declaration[1])) if declaration else set()
            if members != expected:
                errors.append(f"external state {registry} does not match the suite protocol")
        for token in (
            "changePut", "CHANGE_TRANSITIONS", "handoffAcknowledge", "accepted_by", "rejected_by", "handoffSupersede",
            "supersedes_lifecycle_id",
            "changeGet", "handoffGet", "handoffList", "workGet", "workList", "agentRunList",
        ):
            if token not in state_store:
                errors.append(f"external state lifecycle enforcement missing {token}")

    gate_contract = root / "dev-val" / "references" / "output-contracts.md"
    if gate_contract.is_file():
        gate_text = gate_contract.read_text(encoding="utf-8")
        for token in ("confirmation_record", "null", "confirmed_by", "confirmed_at", "scope", "basis"):
            if token not in gate_text:
                errors.append(f"GATE confirmation contract missing {token}")

    review_contract = root / "dev-cr" / "references" / "output-contracts.md"
    review_validator = root / "dev-cr" / "scripts" / "validate_review_artifact.py"
    if review_contract.is_file() and review_validator.is_file():
        review_text = review_contract.read_text(encoding="utf-8")
        review_validator_text = review_validator.read_text(encoding="utf-8")
        for token in ("reviewer", "implementation_actors", "independence", "CompensatingControls", "NotEstablished"):
            if token not in review_text or token not in review_validator_text:
                errors.append(f"REV independence contract missing {token}")
    for forbidden in (root / ".dev-state", root / ".dev-lifecycle", root / "dev-state.db"):
        if forbidden.exists():
            errors.append(f"project-local intermediate state is forbidden: {forbidden.relative_to(root)}")

    validator_specs = [
        ("envelope", root / "dev-orch" / "scripts" / "validate_artifact_envelope.py", "COMMON_FIELDS"),
        ("dev_val", root / "dev-val" / "scripts" / "validate_artifact.py", "COMMON_FIELDS"),
        ("dev_cr", root / "dev-cr" / "scripts" / "validate_review_artifact.py", "COMMON"),
        ("dev_fia", root / "dev-fia" / "scripts" / "validate_fia_artifact.py", "COMMON"),
        ("dev_impl", root / "dev-impl" / "scripts" / "validate_implementation_artifact.py", "COMMON"),
        ("dev_orch_lifecycle", root / "dev-orch" / "scripts" / "validate_lifecycle_artifact.py", "COMMON"),
        ("dev_test", root / "dev-test" / "scripts" / "validate_test_artifact.py", "COMMON"),
    ]
    for name, path, field_name in validator_specs:
        if not path.is_file():
            errors.append(f"missing validator: {path.relative_to(root)}")
            continue
        module = _load(name, path)
        if name == "dev_orch_lifecycle":
            for registry, expected in (("ROUTE_SKILLS", EXPECTED_LIFECYCLE_SKILLS), ("ROUTE_STAGES", EXPECTED_ROUTE_STAGES)):
                python_registry = getattr(module, registry, set())
                if python_registry != expected:
                    errors.append(f"lifecycle validator {registry} does not match current suite capabilities")
        actual = set(getattr(module, field_name, set()))
        missing = sorted(COMMON_FIELDS - actual)
        if missing:
            errors.append(f"{name}: validator missing shared fields: {', '.join(missing)}")
        if name == "dev_fia":
            if getattr(module, "PROTOCOL", None) != "DEV-SUITE-8.0":
                errors.append("dev_fia: new FIA artifacts must use DEV-SUITE-8.0")
            supported = set(getattr(module, "SUPPORTED_PROTOCOLS", set()))
            if not {"DEV-SUITE-7.1", "DEV-SUITE-8.0", "DEV-SUITE-8.1"}.issubset(supported):
                errors.append("dev_fia: validator must preserve DEV-SUITE-7.1 and accept DEV-SUITE-8.0/8.1")
        else:
            supported = set(getattr(module, "SUPPORTED_PROTOCOLS", set()))
            if not {"DEV-SUITE-7.0", "DEV-SUITE-7.1", "DEV-SUITE-8.0", "DEV-SUITE-8.1"}.issubset(supported):
                errors.append(f"{name}: validator must preserve DEV-SUITE-7.x and accept DEV-SUITE-8.0/8.1")

    cases_path = root / "dev-orch" / "tests" / "end-to-end-cases.json"
    try:
        document = json.loads(cases_path.read_text(encoding="utf-8"))
        if document.get("schema_version") != 1 or len(document.get("cases", [])) < 8:
            errors.append("end-to-end behavior cases are incomplete")
        case_ids = {case.get("id") for case in document.get("cases", [])}
        missing_cases = sorted(EXPECTED_CASES - case_ids)
        if missing_cases:
            errors.append("end-to-end behavior cases missing: " + ", ".join(missing_cases))
        for case in document.get("cases", []):
            unknown = set(case.get("route", [])) - EXPECTED_SKILLS
            if unknown:
                errors.append(f"{case.get('id')}: unknown route skills: {sorted(unknown)}")
            if len(case.get("invariants", [])) < 2:
                errors.append(f"{case.get('id')}: needs at least two invariants")
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"unable to read end-to-end cases: {exc}")

    orchestration_path = root / "dev-orch" / "tests" / "orchestration-cases.json"
    try:
        document = json.loads(orchestration_path.read_text(encoding="utf-8"))
        cases = document.get("cases", [])
        if document.get("schema_version") != 1 or len(cases) < 8:
            errors.append("orchestration behavior cases are incomplete")
        case_ids = {case.get("id") for case in cases}
        missing_cases = sorted(EXPECTED_ORCHESTRATION_CASES - case_ids)
        if missing_cases:
            errors.append("orchestration behavior cases missing: " + ", ".join(missing_cases))
        for case in cases:
            mode = case.get("mode")
            if mode not in {"direct", "route-only", "session-coordinate", "durable-coordinate"}:
                errors.append(f"{case.get('id')}: invalid orchestration mode")
            route = set(case.get("route", []))
            unknown = route - EXPECTED_SKILLS
            if unknown:
                errors.append(f"{case.get('id')}: unknown orchestration skills: {sorted(unknown)}")
            if route & CONTROL_SKILLS:
                errors.append(f"{case.get('id')}: execution route must not dispatch control skills")
            if mode != "direct" and route & (EXPECTED_SKILLS - EXPECTED_LIFECYCLE_SKILLS):
                errors.append(f"{case.get('id')}: direct-only skills must stay outside lifecycle routes")
            if mode == "direct":
                if case.get("lifecycle_route_ref") is not None:
                    errors.append("direct specialist execution must not require a formal lifecycle route")
            elif case.get("id") == "missing-lifecycle-route":
                if case.get("lifecycle_route_ref") is not None or case.get("lifecycle_route_status") != "missing" or case.get("route"):
                    errors.append("missing lifecycle route must stop without an execution task graph")
            elif not isinstance(case.get("lifecycle_route_ref"), str) or not case.get("lifecycle_route_ref"):
                errors.append(f"{case.get('id')}: lifecycle_route_ref is required")
            if not isinstance(case.get("route_change_requested"), bool):
                errors.append(f"{case.get('id')}: route_change_requested must be boolean")
            for group in case.get("parallel_groups", []):
                if len(group) < 2 or not set(group).issubset(route):
                    errors.append(f"{case.get('id')}: invalid parallel group {group}")
            if not isinstance(case.get("requires_explicit_authorization"), bool):
                errors.append(f"{case.get('id')}: authorization flag must be boolean")
            if len(case.get("invariants", [])) < 2:
                errors.append(f"{case.get('id')}: needs at least two orchestration invariants")
        indexed = {case.get("id"): case for case in cases}
        for case_id, skill in (
            ("single-stage-direct-route", "dev-test"),
            ("design-architecture-only", "dev-dsn"),
            ("design-detail-only", "dev-dsn"),
            ("existing-contract-direct", "dev-fia"),
            ("technical-guide-direct", "dev-ctx"),
            ("verified-observation-direct", "dev-spec"),
            ("business-understanding-direct", "dev-spec"),
            ("business-discovery-direct", "dev-ctx"),
            ("feature-context-direct", "dev-ctx"),
            ("business-question-direct", "dev-ctx"),
            ("rule-specification-direct", "dev-spec"),
        ):
            case = indexed.get(case_id, {})
            if case.get("mode") != "direct" or case.get("route") != [skill]:
                errors.append(f"{case_id}: must execute {skill} directly")
        migration_route = indexed.get("migration-development-readiness", {}).get("route", [])
        if not migration_route or migration_route[-1] != "dev-val":
            errors.append("migration development route must stop at dev-val")
        if indexed.get("depth-limit-fallback", {}).get("mode") != "session-coordinate":
            errors.append("dev-orch must keep authorized work moving at the spawn limit")
        if indexed.get("external-state-unavailable", {}).get("mode") != "route-only":
            errors.append("dev-orch must use route-only when durable state is required but unavailable")
        if indexed.get("codex-session-coordinate", {}).get("mode") != "session-coordinate":
            errors.append("Codex native agents must support non-durable session coordination")
        if indexed.get("codex-native-unavailable", {}).get("mode") != "session-coordinate":
            errors.append("Codex must keep authorized work moving when native agents are unavailable")
        if indexed.get("missing-lifecycle-route", {}).get("mode") != "route-only":
            errors.append("missing lifecycle route must use route-only mode")
        if not indexed.get("promotion-boundary", {}).get("requires_explicit_authorization"):
            errors.append("promotion must preserve explicit project-write authorization")
        if not indexed.get("handoff-rejection-replan", {}).get("route_change_requested"):
            errors.append("handoff rejection must trigger route recalculation")
        if not indexed.get("input-version-invalidation", {}).get("route_change_requested"):
            errors.append("input invalidation must trigger route recalculation")
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"unable to read orchestration cases: {exc}")
    return errors


def main() -> int:
    errors = validate_suite()
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(f"Dev Skill suite validation passed: {len(EXPECTED_SKILLS)} professional skills, 1 orchestrator agent, protocol DEV-SUITE-8.1 (8.0 compatible)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
