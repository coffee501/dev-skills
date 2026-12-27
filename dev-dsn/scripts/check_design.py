"""Replay literal evidence from an independent checklist inside named Markdown sections."""
import argparse
import json
import re
from pathlib import Path


def sections(text):
    """Index ATX headings by title, including subsections and ignoring fenced headings."""
    headings = []
    fence = None
    for match in re.finditer(r"(?m)^ {0,3}([#`~]+)[^\n]*", text):
        run = match[1]
        if fence:
            if run.startswith(fence) and not run.strip(fence[0]) and not match[0].lstrip()[len(run):].strip():
                fence = None
        elif run[0] in "`~" and len(run) >= 3 and not run.strip(run[0]):
            fence = run
        elif re.match(r"^ {0,3}#{1,6}\s", match[0]):
            headings.append((len(run), match[0].lstrip()[len(run):].strip(), match.start(), match.end()))
    result = {}
    for index, (level, title, _, start) in enumerate(headings):
        stop = next((pos for depth, _, pos, _ in headings[index+1:] if depth <= level), len(text))
        result.setdefault(title, []).append(text[start:stop])
    return result


def check(base, rules):
    if not isinstance(rules, list) or not rules:
        return ["预期清单必须为非空数组"]
    errors = []
    books = {}
    for i, rule in enumerate(rules, 1):
        if not isinstance(rule, dict) or rule.keys() - {"file", "section", "requires", "ordered"}:
            errors.append(f"第 {i} 项格式错误或出现未知字段")
            continue
        name, title = rule.get("file"), rule.get("section")
        required, ordered = rule.get("requires", []), rule.get("ordered", [])
        if (not all(isinstance(x, str) and x.strip() for x in (name, title))
                or not all(isinstance(x, list) for x in (required, ordered))
                or not (required or ordered)
                or not all(isinstance(x, str) and x.strip() for x in required + ordered)):
            errors.append(f"第 {i} 项缺少有效的文档、章节或预期")
            continue
        path = (base / name).resolve()
        if not path.is_relative_to(base.resolve()) or not path.is_file():
            errors.append(f"找不到清单目录内的文件 {name}")
            continue
        if path not in books:
            books[path] = sections(path.read_text(encoding="utf-8-sig"))
        parts = books[path].get(title, [])
        label = f"{name} / {title}"
        if len(parts) != 1:
            errors.append(f"{label} 应唯一，实际 {len(parts)} 处")
            continue
        body = parts[0]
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
