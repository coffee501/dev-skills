"""Check the reader-facing Markdown of a complete REQ, HLD or LLD document."""
import argparse
import re
import sys
from pathlib import Path

from render_pending import INTERNAL

FIELDS = "文档名称 文档版本 文档状态 创建时间 更新时间 文档来源 适用范围 责任人 基线结论 判定依据".split()
COLUMNS = "序号 待确认问题 建议方案 影响范围 确认人 是否阻塞".split()


def table(lines, columns):
    if len(lines) < 3:
        return []
    rows = []
    for line in lines:
        if not (line.startswith("|") and line.endswith("|")):
            return []
        cells = [s.strip() for s in re.split(r"(?<!\\)\|", line[1:-1])]
        if len(cells) != len(columns) or not all(cells):
            return []
        rows.append(cells)
    if rows[0] != columns or not all(re.fullmatch(r":?-{3,}:?", s) for s in rows[1]):
        return []
    return rows[2:]


def valid_questions(lines):
    if lines == ["当前无待确认事项。"]:
        return True
    rows = table(trim(lines[1:]), COLUMNS)
    if not rows:
        return False
    count = len(rows)
    blockers = sum(row[-1] == "是" for row in rows)
    if not re.fullmatch(rf"当前共 *{count} *项待确认，其中 *{blockers} *项阻塞后续工作。", lines[0]):
        return False
    return all(row[0] == str(i) and row[-1] == ("是" if i <= blockers else "否")
               for i, row in enumerate(rows, 1))


def trim(lines):
    start, end = 0, len(lines)
    while start < end and not lines[start]:
        start += 1
    while end > start and not lines[end - 1]:
        end -= 1
    return lines[start:end]


def structure(text):
    # Keep code blocks opaque to heading detection and preserve breaks inside tables.
    fence = None
    for raw in text.splitlines():
        if fence:
            if re.fullmatch(r" {0,3}" + fence + r"[ \t]*", raw):
                fence = None
            elif raw.strip():
                yield "<code>"
            continue
        marker = re.match(r" {0,3}(`{3,}|~{3,})", raw)
        if marker:
            token = marker[1]
            fence = token[0] + "{" + str(len(token)) + ",}"
            yield ""
        elif raw.expandtabs(4).startswith("    ") and raw.strip():
            yield "<code>"
        else:
            yield raw.strip()


def check(text):
    lines = trim(list(structure(text)))
    errors = []
    for i, line in enumerate(text.splitlines(), 1):
        if INTERNAL.search(line):
            errors.append(f"第 {i} 行疑似内部引用，请核对是否为公开业务标识")
    info, pending = "## 文档信息", "## 待确认事项"
    if (not lines or not lines[0].startswith("# ") or trim(lines[1:])[:1] != [info]
            or lines.count(info) != 1 or lines.count(pending) != 1):
        return errors + ["标题后应依次出现唯一的文档信息和待确认事项章节"]
    start = lines.index(pending)
    rows = table(trim(lines[lines.index(info) + 1:start]), ["字段", "内容"])
    if [row[0] for row in rows] != FIELDS:
        errors.append("文档信息表字段、顺序或内容不完整")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    if not any(line and not re.match(r"^#{1,6}(?:\s|$)", line) for line in lines[end + 1:]):
        errors.append("待确认事项后应有二级标题和正文内容")
    if not valid_questions(trim(lines[start + 1:end])):
        errors.append("请核对待确认事项的摘要、表格、序号和阻塞顺序")
    return errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path)
    path = parser.parse_args().file
    source = path.read_bytes() if path else sys.stdin.buffer.read()
    issues = check(source.decode("utf-8-sig"))
    for issue in issues:
        print(issue, file=sys.stderr)
    sys.exit(bool(issues))
