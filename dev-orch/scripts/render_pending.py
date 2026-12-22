"""Project current open questions into a reader-facing Markdown section."""
import argparse
import json
import re
import sys

STAGES = ("REQ", "HLD", "LLD")
FIELDS = ("question", "proposal", "impact", "owner")
INTERNAL = re.compile(
    r"DEV-SUITE|protocol_version|(?<![A-Za-z0-9])"
    r"(?:REQ|CHG|HOF|LCV|WIT|SWI|CTX|CTXF|CTXP|CTXG|"
    r"RULE|AC|RULEINC|DEC|MOD|FLOW|VAL|DET|DDEC|DATA|MIG|API|EVT|JOB|CFG|DVAL|"
    r"FIA|IMP|BUILD|REV|TSC|TC|TDP|TD|TENV|TCOND|AUT|RUN|EVD|DEFECT|GATE|ARCH|CONF)-[A-Za-z0-9]",
    re.I,
)


def cell(value):
    if not isinstance(value, str) or not value.strip() or INTERNAL.search(value):
        raise ValueError("expected non-empty reader-facing text without internal references")
    return " ".join(value.split()).replace("\\", "\\\\").replace("|", "\\|")


def render(stage, items):
    """Caller supplies only unresolved items, never the historical decision log."""
    if stage not in STAGES or not isinstance(items, list):
        raise ValueError("expected REQ, HLD or LLD and an array of open questions")
    rows = {}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("expected an object for each question")
        key, stages, blocking = (item.get(k) for k in ("key", "stages", "blocking"))
        if not isinstance(key, str) or not key.strip() or not isinstance(blocking, bool):
            raise ValueError("each question needs a stable key and boolean blocking flag")
        if not isinstance(stages, list) or not stages or any(s not in STAGES for s in stages):
            raise ValueError("invalid question stages")
        if stage not in stages:
            continue
        row = (tuple(cell(item.get(k)) for k in FIELDS), blocking)
        if rows.setdefault(key.strip(), row) != row:
            raise ValueError("resolve conflicting versions of the same question before display")

    title = "## 待确认事项\n\n"
    if not rows:
        return title + "当前无待确认事项。"
    blockers = sum(flag for _, flag in rows.values())
    lines = [
        f"当前共 {len(rows)} 项待确认，其中 {blockers} 项阻塞后续工作。", "",
        "| 序号 | 待确认问题 | 建议方案 | 影响范围 | 确认人 | 是否阻塞 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    ordered = sorted(rows.values(), key=lambda row: not row[1])
    for index, (values, flag) in enumerate(ordered, 1):
        lines.append("| " + " | ".join((str(index), *values, "是" if flag else "否")) + " |")
    return title + "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=STAGES)
    try:
        section = render(parser.parse_args().stage, json.load(sys.stdin.buffer))
    except ValueError as exc:
        parser.error(str(exc))
    sys.stdout.buffer.write((section + "\n").encode("utf-8"))
