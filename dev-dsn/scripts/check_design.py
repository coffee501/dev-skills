"""Replay literal evidence from an independent checklist inside named Markdown sections."""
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
        parts = re.split(r"(?<!\\)\|", line.removeprefix("|"))
        if not parts[-1]:
            parts.pop()
        if len(parts) < 2:
            previous, width = [], 0
            continue
        cells = tuple(s.strip().replace(r"\|", "|") for s in parts)
        if len(cells) == len(previous) and all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
            width = len(cells)
        elif width == len(cells):
            yield cells
        else:
            width = 0
        previous = cells


def check(base, rules):
    if not isinstance(rules, list) or not rules:
        return ["预期清单必须为非空数组"]
    errors = []
    books = {}
    for i, rule in enumerate(rules, 1):
        if not isinstance(rule, dict) or rule.keys() - {"file", "section", "requires", "ordered", "diagram", "rows"}:
            errors.append(f"第 {i} 项格式错误或出现未知字段")
            continue
        name, section = rule.get("file"), rule.get("section")
        titles = section if isinstance(section, list) else [section]
        diagram = rule.get("diagram")
        if "diagram" in rule and (not isinstance(diagram, str) or not re.fullmatch(r"[a-zA-Z][\w-]*", diagram)):
            errors.append(f"第 {i} 项 diagram 应为 Mermaid 图类型")
            continue
        required, ordered = rule.get("requires", []), rule.get("ordered", [])
        rows = rule.get("rows", [])
        if "rows" in rule and (diagram or not isinstance(rows, list) or not rows or
                any(not isinstance(row, list) or len(row) < 2 or
                    not all(isinstance(c, str) and c.strip() for c in row) for row in rows)):
            errors.append(f"第 {i} 项 rows 应为非空表格行数组，不能与 diagram 混用")
            continue
        if (not titles or not all(isinstance(x, str) and x.strip() for x in [name, *titles])
                or not all(isinstance(x, list) for x in (required, ordered))
                or not (required or ordered or rows)
                or not all(isinstance(x, str) and x.strip() for x in required + ordered)):
            errors.append(f"第 {i} 项缺少有效的文档、章节或预期")
            continue
        path = (base / name).resolve()
        if not path.is_relative_to(base.resolve()) or not path.is_file():
            errors.append(f"找不到清单目录内的文件 {name}")
            continue
        if path not in books:
            books[path] = section_paths(path.read_text(encoding="utf-8-sig"))
        parts = books[path].get(tuple(titles), [])
        label = " / ".join([name, *titles])
        if len(parts) != 1:
            hint = "，请用父子标题数组限定范围" if len(parts) > 1 else ""
            errors.append(f"{label} 应唯一，实际 {len(parts)} 处{hint}")
            continue
        body = parts[0]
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
        return 1
    print(f"已核对 {len(rules)} 组指定文本及顺序，仍需评审设计语义。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
