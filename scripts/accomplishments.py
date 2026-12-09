#!/usr/bin/env python3
"""Helper for the monthly-accomplishments skill.

Uses only the Python standard library (3.8 or later). Works on Linux, macOS
and Windows.

Commands:
  check-date [--config PATH] [--date YYYY-MM-DD]
      Prints JSON: today, the last business day of the month, and whether
      today is that day. Weekend days and holidays come from the config.

  render --content FILE.json --out-dir DIR [--docx]
      Writes DIR/<yyyy-MM>.md (and DIR/<yyyy-MM>.docx with --docx) from the
      content JSON. A file that this script wrote and that nobody changed
      since is replaced. A file that someone edited is kept, and the new
      version is written next to it as <yyyy-MM>.new.md (or .new.docx).

Content JSON shape:
  {
    "month": "2026-11",                 # required, yyyy-MM
    "title": "November 2026",           # required
    "summary": "One or two sentences.",
    "format": "STAR",                   # STAR, CAR or highlights
    "items": [
      {"name": "...", "situation": "...", "task": "...",
       "action": ["..."], "result": ["..."]}
    ],
    "footer": "Optional last line, for example the sources used."
  }
  Each part can be a string or a list of strings. Recognized parts, in
  order: situation, challenge, task, action, result, points.
"""

import argparse
import calendar
import datetime as dt
import hashlib
import json
import os
import re
import sys
import zipfile
from xml.sax.saxutils import escape

PARTS = [
    ("situation", "Situation"),
    ("challenge", "Challenge"),
    ("task", "Task"),
    ("action", "Action"),
    ("result", "Result"),
    ("points", "Highlights"),
]

DAY_NAMES = {name.lower(): i for i, name in enumerate(calendar.day_name)}

DEFAULT_CONFIG = os.path.join(
    os.path.expanduser("~"), ".config", "monthly-accomplishments", "config.json"
)


def load_json(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def as_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v) for v in value if str(v).strip()]
    return [str(value)] if str(value).strip() else []


# ---------------------------------------------------------------- dates


def last_business_day(year, month, weekend, holidays):
    day = dt.date(year, month, calendar.monthrange(year, month)[1])
    while day.weekday() in weekend or day.isoformat() in holidays:
        day -= dt.timedelta(days=1)
    return day


def cmd_check_date(args):
    config = {}
    path = os.path.expanduser(args.config or DEFAULT_CONFIG)
    if os.path.exists(path):
        config = load_json(path)
    schedule = config.get("schedule", {})
    weekend_names = schedule.get("weekend_days", ["Saturday", "Sunday"])
    weekend = {DAY_NAMES[d.lower()] for d in weekend_names if d.lower() in DAY_NAMES}
    holidays = set(schedule.get("holidays", []))
    today = dt.date.fromisoformat(args.date) if args.date else dt.date.today()
    lbd = last_business_day(today.year, today.month, weekend, holidays)
    print(json.dumps({
        "today": today.isoformat(),
        "last_business_day": lbd.isoformat(),
        "is_last_business_day": today == lbd,
    }))


# ---------------------------------------------------------------- state


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_write(path, data, state):
    """Write bytes to path unless a human edited the existing file.

    Returns (path_written, status) where status is created, updated or kept.
    """
    name = os.path.basename(path)
    if os.path.exists(path):
        recorded = state.get(name)
        if recorded and recorded == sha256_file(path):
            status = "updated"
        else:
            root, ext = os.path.splitext(path)
            path = root + ".new" + ext
            status = "kept"
    else:
        status = "created"
    with open(path, "wb") as f:
        f.write(data)
    if status != "kept":
        state[name] = sha256_file(path)
    return path, status


# ---------------------------------------------------------------- markdown


def to_markdown(c):
    lines = ["# " + c["title"], ""]
    if c.get("summary"):
        lines += [c["summary"], ""]
    for item in c.get("items", []):
        lines += ["## " + item.get("name", ""), ""]
        for key, label in PARTS:
            values = as_list(item.get(key))
            if not values:
                continue
            if len(values) == 1 and key in ("situation", "challenge", "task"):
                lines += ["**{}:** {}".format(label, values[0]), ""]
            else:
                lines += ["**{}:**".format(label), ""]
                lines += ["- " + v for v in values]
                lines += [""]
    if c.get("footer"):
        lines += ["---", "", "_" + c["footer"] + "_", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------- docx


def run_xml(text, bold=False, italic=False, mono=False):
    props = ""
    if bold:
        props += "<w:b/>"
    if italic:
        props += "<w:i/>"
    if mono:
        props += '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:cs="Consolas"/>'
    rpr = "<w:rPr>{}</w:rPr>".format(props) if props else ""
    return '<w:r>{}<w:t xml:space="preserve">{}</w:t></w:r>'.format(rpr, escape(text))


def inline_runs(text, bold=False, italic=False):
    """Split `code` spans into monospace runs."""
    out = []
    for i, part in enumerate(re.split(r"`([^`]*)`", text)):
        if part:
            out.append(run_xml(part, bold=bold, italic=italic, mono=(i % 2 == 1)))
    return "".join(out)


def para(runs, style=None, indent=None):
    ppr = ""
    if style or indent:
        inner = '<w:pStyle w:val="{}"/>'.format(style) if style else ""
        if indent:
            inner += '<w:ind w:left="{}" w:hanging="240"/>'.format(indent)
        ppr = "<w:pPr>{}</w:pPr>".format(inner)
    return "<w:p>{}{}</w:p>".format(ppr, runs)


def to_docx(c):
    body = [para(inline_runs(c["title"]), "Title")]
    if c.get("summary"):
        body.append(para(inline_runs(c["summary"])))
    for item in c.get("items", []):
        body.append(para(inline_runs(item.get("name", "")), "Heading1"))
        for key, label in PARTS:
            values = as_list(item.get(key))
            if not values:
                continue
            body.append(para(run_xml(label, bold=True)))
            for v in values:
                body.append(para(run_xml("• ") + inline_runs(v), indent=480))
    if c.get("footer"):
        body.append(para(inline_runs(c["footer"], italic=True)))

    ns = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
    document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:document {}><w:body>{}<w:sectPr><w:pgSz w:w="12240" w:h="15840"/>'
                '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" '
                'w:header="720" w:footer="720" w:gutter="0"/></w:sectPr></w:body></w:document>'
                ).format(ns, "".join(body))
    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>'
        '<w:sz w:val="22"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120"/>'
        '</w:pPr></w:pPrDefault></w:docDefaults>'
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
        '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/>'
        '<w:pPr><w:spacing w:after="240"/></w:pPr><w:rPr><w:sz w:val="48"/></w:rPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/>'
        '<w:pPr><w:keepNext/><w:spacing w:before="240" w:after="80"/><w:outlineLvl w:val="0"/></w:pPr>'
        '<w:rPr><w:b/><w:color w:val="2E75B5"/><w:sz w:val="28"/></w:rPr></w:style>'
        '</w:styles>')
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        '</Types>')
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '</Relationships>')
    doc_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '</Relationships>')

    import io
    buf = io.BytesIO()
    # A fixed timestamp keeps the bytes the same for the same content.
    stamp = (2000, 1, 1, 0, 0, 0)
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in [("[Content_Types].xml", content_types), ("_rels/.rels", rels),
                           ("word/document.xml", document), ("word/styles.xml", styles),
                           ("word/_rels/document.xml.rels", doc_rels)]:
            z.writestr(zipfile.ZipInfo(name, stamp), data)
    return buf.getvalue()


# ---------------------------------------------------------------- render


def cmd_render(args):
    c = load_json(args.content)
    for key in ("month", "title"):
        if not c.get(key):
            sys.exit("The content file has no '{}'.".format(key))
    if not re.fullmatch(r"\d{4}-\d{2}", c["month"]):
        sys.exit("'month' must look like 2026-11.")
    out_dir = os.path.abspath(os.path.expanduser(args.out_dir))
    os.makedirs(out_dir, exist_ok=True)
    state_dir = os.path.join(out_dir, ".state")
    os.makedirs(state_dir, exist_ok=True)
    state_path = os.path.join(state_dir, "hashes.json")
    state = load_json(state_path) if os.path.exists(state_path) else {}

    results = []
    md = to_markdown(c).encode("utf-8")
    results.append(safe_write(os.path.join(out_dir, c["month"] + ".md"), md, state))
    if args.docx:
        results.append(safe_write(os.path.join(out_dir, c["month"] + ".docx"), to_docx(c), state))

    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
    print(json.dumps([{"file": p, "status": s} for p, s in results], indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("check-date")
    d.add_argument("--config")
    d.add_argument("--date")
    d.set_defaults(func=cmd_check_date)
    r = sub.add_parser("render")
    r.add_argument("--content", required=True)
    r.add_argument("--out-dir", required=True)
    r.add_argument("--docx", action="store_true")
    r.set_defaults(func=cmd_render)
    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
