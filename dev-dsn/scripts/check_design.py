"""Check scoped evidence, condition/result pairs, typed contracts and diagrams."""
import argparse
from collections import Counter
import json
import re
from pathlib import Path


def markdown_blocks(text):
    """Yield headings and closed fences, excluding examples nested in a fence."""
    fence = None
    for match in re.finditer(r"(?m)^ {0,3}([#`~]+)[^\n]*", text):
        run = match[1]
        if fence:
            if run.startswith(fence) and not run.strip(fence[0]) and not match[0].lstrip()[len(run):].strip():
                yield "fence", info, start, match.start()
                fence = None
        elif run[0] in "`~" and len(run) >= 3 and not run.strip(run[0]):
            fence = run
            info = match[0].lstrip()[len(run):].strip()
            start = match.end()
        elif re.match(r"^ {0,3}#{1,6}\s", match[0]):
            yield "heading", (len(run), match[0].lstrip()[len(run):].strip()), match.start(), match.end()


def sections(text):
    """Keep title-only lookup for reports that iterate over heading names."""
    return {path[0]: bodies for path, bodies in section_paths(text).items() if len(path) == 1}


def section_paths(text):
    """Index each section by title and by contiguous paths ending at that title."""
    headings = [(*value, start, end) for kind, value, start, end in markdown_blocks(text)
                if kind == "heading"]
    result = {}
    parents = []
    for index, (level, title, _, start) in enumerate(headings):
        while parents and parents[-1][0] >= level:
            parents.pop()
        parents.append((level, title))
        path = tuple(name for _, name in parents)
        stop = next((pos for depth, _, pos, _ in headings[index+1:] if depth <= level), len(text))
        body = text[start:stop]
        for i in range(len(path)):
            result.setdefault(path[i:], []).append(body)
    return result


def diagrams(body, diagram):
    for kind, info, start, end in markdown_blocks(body):
        if kind != "fence" or info != "mermaid":
            continue
        content = "\n".join(line for line in body[start:end].splitlines()
                            if not line.lstrip().startswith("%%")).strip()
        if content and content.split(maxsplit=1)[0] == diagram:
            yield content


def table_cells(line):
    parts = re.split(r"(?<!\\)\|", line.removeprefix("|"))
    if not parts[-1]:
        parts.pop()
    if len(parts) < 2:
        return ()
    return tuple(s.strip().replace(r"\|", "|") for s in parts)


def is_separator(cells):
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", c) for c in cells)


def table_rows(body):
    """Read pipe-delimited data rows only, after a header and alignment rule."""
    width = 0
    previous = []
    fence = None
    for line in re.sub(r"<!--.*?(?:-->|\Z)", "", body, flags=re.S).splitlines():
        line = line.strip()
        if fence:
            if line.startswith(fence) and not line.strip(fence[0]):
                fence = None
            continue
        marker = re.match(r"`{3,}|~{3,}", line)
        if marker:
            fence = marker[0]
        cells = table_cells(line)
        if len(cells) == len(previous) and is_separator(cells):
            width = len(cells)
        elif width and width == len(cells):
            yield cells
        else:
            width = 0
        previous = cells


def valid_relation(rule):
    return (isinstance(rule, dict) and {"when", "expect"} <= rule.keys() <= {"when", "expect", "reject"}
            and all(isinstance(choices, list) and choices
                    and all(isinstance(s, str) and normalize_fact(s) for s in choices)
                    for choices in rule.values()))


def normalize_fact(text):
    # A bare asterisk can be a multiplication operator in a quantity rule.
    text = re.sub(r"\*\*([^*\n]+)\*\*", r"\1", text)
    return re.sub(r"[\s`]+", "", text)


def evidence_units(body):
    """Keep independent list items, table rows and pseudocode lines separate."""
    paragraph = []
    width = 0
    quote_depth = 0
    fence = None
    visible = re.sub(r"<!--.*?(?:-->|\Z)", "", body, flags=re.S)
    for line in visible.splitlines():
        line = line.strip()
        depth = 0
        # Inside a fence, any extra '>' belongs to the code itself.
        while line.startswith(">") and (not fence or depth < quote_depth):
            depth += 1
            line = line[1:].lstrip()
        if depth != quote_depth:
            if paragraph:
                yield normalize_fact("".join(paragraph))
                paragraph.clear()
            width = 0
            quote_depth = depth
            fence = None
        if fence:
            if line.startswith(fence) and not line.strip(fence[0]):
                fence = None
            elif line and not skip:
                yield normalize_fact(line)
            continue
        marker = re.match(r"`{3,}|~{3,}", line)
        heading = re.match(r"#{1,6}\s", line)
        cells = table_cells(line) if "|" in line and not (marker or heading) else ()
        # Keep a possible header in the paragraph until its separator confirms it.
        if paragraph and is_separator(cells) and len(table_cells(paragraph[-1])) == len(cells):
            paragraph.pop()
            if paragraph:
                yield normalize_fact("".join(paragraph))
                paragraph.clear()
            width = len(cells)
            continue
        if width and len(cells) == width:
            yield normalize_fact("|".join(cells))
            continue
        width = 0
        # Even without a header, separately framed rows cannot share evidence.
        framed = any(s.startswith("|") and s.endswith("|") for s in (line, *paragraph[-1:]))
        if not line or marker or heading or framed or re.match(r"(?:[-+*]|\d+[.)])\s+|\d+、", line):
            if paragraph:
                yield normalize_fact("".join(paragraph))
                paragraph.clear()
        if marker:
            fence = marker[0]
            skip = line[len(fence):].strip() == "mermaid"
        elif line and not heading:
            paragraph.append(line)
    if paragraph:
        yield normalize_fact("".join(paragraph))


def check_relations(body, rules, label):
    units = list(evidence_units(body))
    for rule in rules:
        terms = {k: [normalize_fact(t) for t in values] for k, values in rule.items()}
        scoped = [unit for unit in units if any(t in unit for t in terms["when"])]
        if any(t in unit for unit in scoped for t in terms.get("reject", [])):
            yield f"{label} 条件 {rule['when']} 命中排除项 {rule['reject']}"
        if not any(t in unit for unit in scoped for t in terms["expect"]):
            yield f"{label} 未在同一处找到条件 {rule['when']} 与结果 {rule['expect']}"


IDENTIFIER = r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*"
FIELD = re.compile(rf"(?<![\w.])({IDENTIFIER})\s*[:：]\s*"
                   rf"({IDENTIFIER}(?:\[\])?\??)(?![\w.?\[\]<>])", re.ASCII)


def valid_contract(spec):
    if not isinstance(spec, dict) or spec.keys() != {"entry", "column", "fields"}:
        return False
    entry, column, fields = spec["entry"], spec["column"], spec["fields"]
    if (not isinstance(entry, str) or not entry.strip() or entry.strip() != entry
            or type(column) is not int or column < 2 or not isinstance(fields, list) or not fields):
        return False
    pairs = [FIELD.fullmatch(f) for f in fields if isinstance(f, str)]
    return len({m[1] for m in pairs if m}) == len(fields)


def check_contracts(body, specs, label):
    rows = list(table_rows(body))
    for spec in specs:
        entry, column = spec["entry"], spec["column"]
        key = re.compile(re.escape(entry) + r"(?=$|[\s（(，,])")
        matches = [row for row in rows if key.match(row[0].replace("`", "").replace("**", ""))]
        where = f"{label} / {entry} 第 {column} 列"
        if len(matches) != 1 or len(matches[0]) < column:
            yield f"{where} 需要唯一且含该列的契约行，实际匹配 {len(matches)} 行"
            continue
        cell = matches[0][column - 1].replace("`", "").replace("**", "")
        # A space before a suffix must not let an array match a scalar field.
        cell = re.sub(r"\s*\[\s*\]", "[]", cell)
        actual = FIELD.findall(re.sub(r"\s+\?", "?", cell))
        for field in spec["fields"]:
            name, expected = FIELD.fullmatch(field).groups()
            types = [kind for key_name, kind in actual if key_name == name]
            if types != [expected]:
                yield f"{where} 应唯一定义 {field}，实际类型 {types}"


def evidence_scope(rule, text, paths):
    """Resolve only the requested scope. Never fall back to another section."""
    if "scope" in rule:
        return "全文", [text]
    if "section_id" in rule:
        key = rule["section_id"]
        token = re.compile(rf"(?<![A-Za-z0-9_.@-]){re.escape(key)}(?![A-Za-z0-9_.@-])")
        # Each heading is indexed once by its own title, plus paths with parents.
        return key, [body for path, bodies in paths.items()
                     if len(path) == 1 and token.search(path[0]) for body in bodies]
    section = rule["section"]
    titles = section if isinstance(section, list) else [section]
    return " / ".join(titles), paths.get(tuple(titles), [])


def valid_scope(rule):
    if len(rule.keys() & {"section", "section_id", "scope"}) != 1:
        return False
    if "scope" in rule:
        return rule["scope"] == "document"
    if "section_id" in rule:
        key = rule["section_id"]
        return isinstance(key, str) and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.@-]*", key))
    section = rule["section"]
    titles = section if isinstance(section, list) else [section]
    return bool(titles) and all(isinstance(t, str) and t.strip() for t in titles)


def check(base, rules):
    if not isinstance(rules, list) or not rules:
        return ["预期清单必须为非空数组"]
    errors = []
    books = {}
    for i, rule in enumerate(rules, 1):
        if not isinstance(rule, dict) or rule.keys() - {
            "file", "section", "section_id", "scope", "requires", "ordered", "diagram",
            "rows", "lines", "relations", "contracts"
        }:
            errors.append(f"第 {i} 项格式错误或出现未知字段")
            continue
        name = rule.get("file")
        if not valid_scope(rule):
            errors.append(f"第 {i} 项须指定一种有效范围：section、section_id 或 scope=document")
            continue
        diagram = rule.get("diagram")
        if "diagram" in rule and (not isinstance(diagram, str) or not re.fullmatch(r"[a-zA-Z][\w-]*", diagram)):
            errors.append(f"第 {i} 项 diagram 应为 Mermaid 图类型")
            continue
        required, ordered = rule.get("requires", []), rule.get("ordered", [])
        contracts = rule.get("contracts", [])
        if "contracts" in rule and (diagram or not isinstance(contracts, list) or not contracts
                                    or not all(valid_contract(c) for c in contracts)):
            errors.append(f"第 {i} 项 contracts 需要入口 entry、列号 column 和具名类型 fields，不能与 diagram 混用")
            continue
        relations = rule.get("relations", [])
        if "relations" in rule and (diagram or not isinstance(relations, list) or not relations
                                    or not all(valid_relation(r) for r in relations)):
            errors.append(f"第 {i} 项 relations 需要非空的 when、expect 和可选 reject 词组数组，不能与 diagram 混用")
            continue
        lines = rule.get("lines", [])
        if "lines" in rule and (not isinstance(lines, list) or not lines or
                any(not isinstance(x, str) or not x.strip() or x.strip() != x
                    or len(x.splitlines()) != 1 for x in lines) or len(set(lines)) != len(lines)):
            errors.append(f"第 {i} 项 lines 应为互异、无首尾空白的非空单行文本数组")
            continue
        rows = rule.get("rows", [])
        if "rows" in rule and (diagram or not isinstance(rows, list) or not rows or
                any(not isinstance(row, list) or len(row) < 2 or
                    not all(isinstance(c, str) and c.strip() for c in row) for row in rows)):
            errors.append(f"第 {i} 项 rows 应为非空表格行数组，不能与 diagram 混用")
            continue
        if (not isinstance(name, str) or not name.strip()
                or not all(isinstance(x, list) for x in (required, ordered))
                or not (required or ordered or rows or lines or relations or contracts)
                or not all(isinstance(x, str) and x.strip() for x in required + ordered)):
            errors.append(f"第 {i} 项缺少有效的文档或预期")
            continue
        path = (base / name).resolve()
        if not path.is_relative_to(base.resolve()) or not path.is_file():
            errors.append(f"找不到清单目录内的文件 {name}")
            continue
        if path not in books:
            text = re.sub(r"<!--.*?(?:-->|\Z)", "", path.read_text(encoding="utf-8-sig"), flags=re.S)
            books[path] = text, section_paths(text)
        location, parts = evidence_scope(rule, *books[path])
        label = f"{name} / {location}"
        if len(parts) != 1:
            errors.append(f"{label} 匹配 {len(parts)} 处，无法唯一定位，请复核清单范围")
            continue
        body = parts[0]
        if contracts:
            errors.extend(check_contracts(body, contracts, label))
        if relations:
            errors.extend(check_relations(body, relations, label))
        if rows:
            counts = Counter(table_rows(body))
            for row in rows:
                found = counts[tuple(row)]
                if found != 1:
                    errors.append(f"{label} 应有唯一表格行 {' | '.join(row)}，实际 {found} 处")
        if diagram:
            matches = list(diagrams(body, diagram))
            if len(matches) != 1:
                errors.append(f"{label} 需要唯一的 {diagram} 图，实际 {len(matches)} 处")
                continue
            body = matches[0]
        if lines:
            # A negated guard can still contain the original substring.
            visible = re.sub(r"<!--.*?(?:-->|\Z)", "", body, flags=re.S)
            actual = [line.strip() for line in visible.splitlines() if line.strip() in lines]
            if actual != lines:
                errors.append(f"{label} 关键行应唯一且按序出现，预期 {lines}，实际 {actual}")
        for fact in required:
            if fact not in body:
                errors.append(f"{label} 缺少 {fact}")
        cursor = 0
        for step in ordered:
            offset = body.find(step, cursor)
            if offset < 0:
                errors.append(f"{label} 缺少步骤或顺序不符 {step}")
                break
            cursor = offset + len(step)
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checklist", type=Path)
    path = parser.parse_args().checklist
    try:
        rules = json.loads(path.read_text(encoding="utf-8-sig"))
        errors = check(path.parent, rules)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if errors:
        print("\n".join(errors))
        print("请复核清单、证据位置和实际行为，未命中不能直接判为设计缺陷。")
        return 1
    print(f"已核对 {len(rules)} 组局部证据，仍需评审设计语义。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
