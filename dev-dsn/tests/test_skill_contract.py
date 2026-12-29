"""Check entry points, protocol references and navigation.

Review design decisions against tests/design-review-cases.md. Word order and
example names cannot establish whether a decision is correct.
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SUITE_ROOT = ROOT.parent
REFS = ROOT / "references"
SHARED = SUITE_ROOT / "dev-orch/references"
sys.path.insert(0, str(ROOT / "scripts"))
from check_design import markdown_blocks, sections, table_rows


def guide_text(text):
    """Exclude comments and example blocks, retaining inline protocol identifiers."""
    lines = []
    fence = None
    comment = False
    for line in text.splitlines():
        content = re.sub(r"^(?: {0,3}>[ \t]?)*", "", line).rstrip()
        if fence:
            closing = content.lstrip()
            if closing.startswith(fence) and not closing.strip(fence[0]):
                fence = None
            continue
        if not comment:
            if content.startswith(("    ", "\t")):
                continue
            if marker := re.match(r" {0,3}(`{3,}|~{3,})", content):
                fence = marker[1]
                continue
        if comment:
            _, end, line = line.partition("-->")
            if not end:
                continue
        line = re.sub(r"<!--.*?-->", "", line)
        line, start, _ = line.partition("<!--")
        comment = bool(start)
        lines.append(line)
    return "\n".join(lines)


def link_targets(text):
    # Keep labels containing inline code, but ignore links shown as literal code.
    prose = re.sub(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)", "code", text, flags=re.S)
    return re.findall(r"(?<!!)\[[^\]]+\]\(([^)]+)\)", prose)


def local_links(path):
    text = guide_text(path.read_text(encoding="utf-8"))
    for link in link_targets(text):
        if not re.match(r"^[a-z][a-z0-9+.-]*:", link, re.I):
            name, _, fragment = link.partition("#")
            target = (path.parent / name).resolve() if name else path
            yield target, fragment


def heading_ids(text):
    for kind, value, _, _ in markdown_blocks(text):
        if kind == "heading":
            yield re.sub(r"[^\w -]", "", value[1].lower()).replace(" ", "-")


def numbered_navigation(text):
    text = guide_text(text)
    toc, = sections(text)["目录"]
    links = [link[1:] for link in link_targets(toc) if re.match(r"^#\d+-", link)]
    headings = [key for key in heading_ids(text) if re.match(r"^\d+-", key)]
    return links, headings


def invalid_references(body, registered):
    """Only inspect code spans in the guides' protocol declarations."""
    errors = set()
    for span in re.findall(r"`([^`\n]+)`", body):
        tokens = re.split(r"\s*(?:/|→)\s*", span)
        # Ordinary technology pairs such as HTTP/JSON are not ID groups.
        if not any(token in registered or "-" in token or "@" in token for token in tokens):
            continue
        for token in tokens:
            key, separator, version = token.partition("@")
            prefix, dash, identifier = key.partition("-")
            if not re.fullmatch(r"[A-Z]+", prefix) or (len(tokens) == 1 and not dash and not separator):
                continue
            if prefix not in registered:
                errors.add(token)
            elif dash and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", identifier):
                errors.add(token)
            elif separator and (not dash or not re.fullmatch(r"v[1-9][0-9]*", version)):
                errors.add(token)
    return errors


class DevDesignContractTests(unittest.TestCase):
    def test_one_entry_per_host(self):
        core = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        description = core.split('description: "', 1)[1].split('"', 1)[0]
        for host in (".agents", ".claude"):
            folder = SUITE_ROOT / host / "skills"
            adapter = (folder / "dev-dsn/SKILL.md").read_text(encoding="utf-8")
            self.assertIn("name: dev-dsn", adapter)
            self.assertIn(description, adapter)
            if host == ".claude":
                self.assertIn("${CLAUDE_SKILL_DIR}/../../../dev-dsn/SKILL.md", guide_text(adapter))
            else:
                self.assertIn("../../../dev-dsn/SKILL.md", link_targets(guide_text(adapter)))
            for old in ("dev-hld", "dev-lld"):
                self.assertFalse((folder / old / "SKILL.md").exists())

    def test_reference_guides_reachable_from_skill(self):
        pending = [ROOT / "SKILL.md"]
        visited = set()
        while pending:
            page = pending.pop()
            if page in visited:
                continue
            visited.add(page)
            pending.extend(target for target, _ in local_links(page)
                           if target.is_relative_to(REFS) and target.suffix == ".md")
        # The business-specific example is only for manual review cases.
        example = REFS / "unit-example.md"
        self.assertIn(example, {path for path, _ in local_links(ROOT / "tests/design-review-cases.md")})
        self.assertEqual(set(REFS.glob("*.md")) - visited, {example})

    def test_delivery_guides_link_shared_protocols(self):
        for guide in ("architecture-delivery.md", "delivery.md"):
            targets = {path for path, _ in local_links(REFS / guide)}
            for protocol in ("artifact-contract.md", "handoff-contract.md", "invalidation-rules.md"):
                with self.subTest(guide=guide, protocol=protocol):
                    self.assertIn(SHARED / protocol, targets)

    def test_delivery_references_use_shared_protocol(self):
        contract = (SHARED / "artifact-contract.md").read_text(encoding="utf-8")
        # A design can also cite upstream requirements and downstream evidence.
        registered = {prefix for row in table_rows(contract)
                      if len(row) == 2 and row[0].startswith("`dev-")
                      for prefix in re.findall(r"`([A-Z]+)`", row[1])}
        self.assertTrue(registered)
        for guide, titles in (("delivery.md", ("生命周期协议", "追踪与状态")),
                              ("architecture-delivery.md", ("生命周期接入",))):
            parts = sections(guide_text((REFS / guide).read_text(encoding="utf-8")))
            for title in titles:
                with self.subTest(guide=guide, title=title):
                    body, = parts[title]
                    declarations = re.split(r"^###\s", body, maxsplit=1, flags=re.M)[0]
                    self.assertEqual(invalid_references(declarations, registered), set())

    def test_design_unit_guidance_is_routed_through_outline(self):
        guide = "implementation-unit.md"
        entries = [fragment for target, fragment in local_links(ROOT / "SKILL.md")
                   if target == REFS / guide]
        self.assertEqual(entries, [""])

        outline = sections(guide_text((REFS / "outline.md").read_text(encoding="utf-8")))
        principles, = outline["使用原则"]
        detail, = outline["3. 功能处理逻辑"]
        flow, = outline["4. 执行时序、状态转换与异常处理"]
        self.assertIn(f"[设计单元边界]({guide})", principles)
        self.assertIn(f"[按行为确定设计深度]({guide})", principles)
        self.assertIn(guide, link_targets(detail))
        self.assertIn(guide, link_targets(flow))
        guide_text_body = guide_text((REFS / guide).read_text(encoding="utf-8"))
        toc, = sections(guide_text_body)["目录"]
        for title in ("最小设计模板", "处理流程", "异常、事务与并发", "安全与可观测性", "质量检查"):
            with self.subTest(title=title):
                self.assertIn(f"[{title}]({guide})", detail)
                self.assertIn(f"[{title}](#", toc)

    def test_outline_navigation_follows_numbered_sections(self):
        for name in ("outline.md", "architecture-outline.md", "design-example.md",
                     "architecture-example.md"):
            with self.subTest(outline=name):
                links, headings = numbered_navigation((REFS / name).read_text(encoding="utf-8"))
                self.assertEqual(links, headings)

    def test_examples_follow_shared_change_history(self):
        shared = (SHARED / "document-header.md").read_text(encoding="utf-8")
        template, = sections(shared)["更改记录"]
        columns = next(line for line in template.splitlines() if line.startswith("|"))
        for name in ("design-example.md", "architecture-example.md"):
            with self.subTest(example=name):
                text = (REFS / name).read_text(encoding="utf-8")
                headings = re.findall(r"^## (.+)$", text, re.M)
                self.assertEqual(headings[-1], "更改记录")
                parts = sections(text)
                history, = parts["更改记录"]
                self.assertIn("[更改记录](#更改记录)", parts["目录"][0])
                self.assertIn(columns, history)
                rows = list(table_rows(history))
                self.assertTrue(rows)
                info = dict(table_rows(parts["文档基本信息"][0]))
                self.assertEqual(rows[-1][:2], (info["文档版本"], info["更新日期"]))

    def test_architecture_diagram_guide_maps_conditions_to_the_reference_chapters(self):
        # Check the authoring guide only. A project may combine or reuse diagrams.
        text = guide_text((REFS / "architecture-outline.md").read_text(encoding="utf-8"))
        parts = sections(text)
        guide, = parts["核心图示与生成条件"]
        toc, = parts["目录"]
        self.assertNotIn("#核心图示与生成条件", link_targets(toc))
        chapters, _ = numbered_navigation(text)
        expected = {
            "系统上下文图": 2, "总体架构图": 2, "部署架构图": 2,
            "模块划分与依赖图": 3, "核心业务流程图": 4, "关键交互时序图": 4,
            "核心状态图": 4, "概念或逻辑 ER 图": 5, "数据流图": 5, "架构演进图": 7,
        }
        rows = list(table_rows(guide))
        self.assertCountEqual([row[0] for row in rows], expected.keys())
        for name, chapter, condition, focus in rows:
            with self.subTest(diagram=name):
                self.assertEqual(link_targets(chapter), ["#" + chapters[expected[name] - 1]])
                self.assertTrue(condition and focus)

    def test_diagram_boundaries_are_available_to_authors_and_reviewers(self):
        text = guide_text((REFS / "outline.md").read_text(encoding="utf-8"))
        boundary, = sections(text)["概要与详细设计的图示边界"]
        rows = list(table_rows(boundary))
        self.assertCountEqual([row[0] for row in rows],
                              ["架构图", "模块图", "流程图", "时序图", "状态图", "ER 图", "类图"])
        for diagram, overview, detail in rows:
            with self.subTest(diagram=diagram):
                self.assertTrue(overview and detail)
                self.assertNotEqual(overview, detail)
        for prefix, heading in (("architecture-", "6. 图示选择与图文一致性"),
                                ("", "图示边界与实现一致性")):
            checklist = REFS / f"{prefix}review-checklist.md"
            review, = sections(guide_text(checklist.read_text(encoding="utf-8")))[heading]
            self.assertIn(f"{prefix}outline.md", link_targets(review))

    def test_architecture_example_matches_reference_outline_and_links_to_detail(self):
        # Compare suite materials only. Project documents can merge or reorder chapters.
        outline, _ = numbered_navigation((REFS / "architecture-outline.md").read_text(encoding="utf-8"))
        example = REFS / "architecture-example.md"
        example_links, _ = numbered_navigation(example.read_text(encoding="utf-8"))
        self.assertEqual(len(outline), 8)
        self.assertEqual(example_links, outline)
        self.assertIn(example, {target for target, _ in local_links(REFS / "architecture.md")})
        self.assertIn(REFS / "design-example.md", {target for target, _ in local_links(example)})

    def test_architecture_example_assigns_each_acceptance_condition_to_its_owner(self):
        overview = guide_text((REFS / "architecture-example.md").read_text(encoding="utf-8"))
        assignments = [
            (ac, module)
            for row in table_rows(overview)
            for ac in re.findall(r"\bAC-\d+\b", row[0])
            for module in re.findall(r"\bMOD-\d+\b", " ".join(row[1:]))
        ]
        self.assertCountEqual(assignments, [
            ("AC-01", "MOD-01"), ("AC-02", "MOD-01"),
            ("AC-03", "MOD-01"), ("AC-04", "MOD-02"),
        ])
        for prefix in ("FLOW", "DEC", "VAL"):
            self.assertRegex(overview, rf"\b{prefix}-\d+\b")
        self.assertNotRegex(overview, r"\b(?:DET|DATA|API|DDEC|DVAL)-\d+\b")

    def test_example_is_routed_and_preserves_its_acceptance_mapping(self):
        # Only this worked example has these IDs. Generated designs use project IDs.
        example = REFS / "design-example.md"
        self.assertIn(example, {path for path, _ in local_links(ROOT / "SKILL.md")})
        body = guide_text(example.read_text(encoding="utf-8"))
        expected = {
            "AC-01": ("DET-01", "DVAL-02"),
            "AC-02": ("DET-01", "DVAL-02"),
            "AC-03": ("DET-01", "DVAL-01"),
            "AC-04": ("DET-02", "DVAL-01"),
        }
        rows = [row for row in table_rows(body) if row[0] in expected]
        self.assertCountEqual([row[0] for row in rows], list(expected))
        for ac, *cells in rows:
            with self.subTest(ac=ac):
                self.assertCountEqual(re.findall(r"(?:DET|DVAL)-\d+", " ".join(cells)),
                                      expected[ac])

    def test_full_example_and_review_follow_detail_outline(self):
        # Compare the suite's reference materials only, never project deliverables.
        def top_sections(name):
            text = guide_text((REFS / name).read_text(encoding="utf-8"))
            return [value[1] for kind, value, _, _ in markdown_blocks(text)
                    if kind == "heading" and value[0] == 2]

        def numbered(name):
            return [h for h in top_sections(name) if re.match(r"^\d+\. ", h)]

        outline = numbered("outline.md")
        self.assertEqual(len(outline), 9)
        self.assertEqual(numbered("design-example.md"), outline)
        review = top_sections("review-checklist.md")
        titles = [heading.split(". ", 1)[1] for heading in outline]
        self.assertEqual([title for title in review if title in titles], titles)

    def test_suite_cross_file_links_avoid_chinese_fragments(self):
        patterns = ("*.md", "dev-*/**/*.md", "docs/**/*.md", ".agents/**/*.md", ".claude/**/*.md")
        invalid = []
        for pattern in patterns:
            for source in SUITE_ROOT.glob(pattern):
                for target, fragment in local_links(source):
                    if target != source and target.suffix == ".md" and re.search(r"[一-鿿]", fragment):
                        invalid.append((source.relative_to(SUITE_ROOT), fragment))
        self.assertEqual(invalid, [])

    def test_markdown_links_resolve_inside_suite(self):
        for source in ROOT.rglob("*.md"):
            for target, fragment in local_links(source):
                with self.subTest(source=source, target=target, fragment=fragment):
                    self.assertTrue(target.is_relative_to(SUITE_ROOT))
                    self.assertTrue(target.is_file())
                    if fragment and target.suffix == ".md":
                        text = guide_text(target.read_text(encoding="utf-8"))
                        self.assertIn(fragment, set(heading_ids(text)))


class GuideParsingTests(unittest.TestCase):
    def test_only_visible_links_provide_navigation(self):
        link = "[交接](handoff.md)"
        for hidden in (f"<!--\n{link}\n-->", f"`{link}`", f"``{link}``",
                       f"```md\n{link}\n```", f"~~~\n{link}\n~~~", f"!{link}",
                       f"    {link}", f"> ~~~\n> {link}\n> ~~~",
                       f"```md\n<!--\n{link}\n```"):
            with self.subTest(hidden=hidden):
                text = guide_text(hidden + "\n[查看 `API`](api.md)")
                self.assertEqual(link_targets(text), ["api.md"])

    def test_navigation_ignores_body_links_and_list_style(self):
        for marker in ("-", "*", "+", "1.", "1)"):
            text = (f"## 目录\n{marker} [入口](#1-入口)\n"
                    "## 1. 入口\n- [回到入口](#1-入口)")
            with self.subTest(marker=marker):
                self.assertEqual(numbered_navigation(text), (["1-入口"], ["1-入口"]))
        links, headings = numbered_navigation(text + "\n## 2. 返回")
        self.assertNotEqual(links, headings)

    def test_protocol_groups_and_versions(self):
        registered = {"REQ", "AC", "DET", "API"}
        valid = "`REQ → AC → DET`、`DET/API`、`API-001`、`DET-read.2@v12`、`HTTP/JSON`"
        self.assertEqual(invalid_references(valid, registered), set())
        for span, bad in (("DET/BAD/API", "BAD"), ("REQ → BAD", "BAD"),
                          ("BAD-001", "BAD-001"), ("BAD-001@v1", "BAD-001@v1"),
                          ("DET-x@v0", "DET-x@v0"), ("DET-x@v2@v3", "DET-x@v2@v3")):
            with self.subTest(span=span):
                self.assertEqual(invalid_references(f"`{span}`", registered), {bad})


if __name__ == "__main__":
    unittest.main()
