"""The exported report: one self-contained, printable HTML file."""

from html import escape
from typing import Any, Dict, List

from .version import APP_NAME, AUTHOR, VERSION

CSS = """
*{box-sizing:border-box}body{margin:0;background:#ededf0;color:#17171a;font:15px/1.5 "Segoe UI",system-ui,sans-serif}
main{max-width:980px;margin:28px auto;background:#fff;border-radius:16px;padding:40px}
header{display:flex;justify-content:space-between;gap:24px;align-items:center;border-bottom:3px solid #f26a05;padding-bottom:22px}
h1{font-size:26px;margin:0}h2{font-size:19px;margin:34px 0 10px}h3{font-size:15px;margin:0 0 6px}
p{margin:4px 0;color:#4a4a53}.score{text-align:right;white-space:nowrap}.score b{font-size:42px;line-height:1}
.grid{columns:2;column-gap:18px}.box{break-inside:avoid;border:1px solid #dcdce1;border-radius:11px;padding:14px 16px;margin-bottom:14px}
table{width:100%;border-collapse:collapse}td{padding:4px 0;vertical-align:top;overflow-wrap:anywhere}td:first-child{color:#5b5b65;width:42%;padding-right:12px}
.none{color:#74747e}ul{padding-left:20px;margin:8px 0}footer{margin-top:30px;color:#5b5b65;font-size:13px}
@media print{body{background:#fff}main{margin:0;padding:0;max-width:none}}@media(max-width:700px){.grid{columns:1}main{padding:22px;margin:0}}
"""


def _table(rows: List) -> str:
    return "<table>" + "".join(
        f"<tr><td>{escape(str(label))}</td><td{'' if value not in (None, '') else ' class=none'}>"
        f"{escape(str(value)) if value not in (None, '') else 'Not reported'}</td></tr>" for label, value in rows
    ) + "</table>"


def build(data: Dict[str, Any], pages: List[Dict[str, Any]], verdicts: List[Dict[str, str]]) -> str:
    score = data["score"]
    name = data.get("system", {}).get("name") or "This computer"
    body = []
    if score["issues"]:
        body.append("<h2>Worth knowing</h2><ul>" + "".join(
            f"<li><b>{escape(i['title'])}</b>{f' (−{i['points']} points)' if i['points'] else ''}<br>{escape(i['detail'])}</li>"
            for i in score["issues"]) + "</ul>")
    if score["good"]:
        body.append("<h2>Checked out</h2><ul>" + "".join(f"<li>{escape(g)}</li>" for g in score["good"]) + "</ul>")
    if verdicts:
        body.append("<h2>Hardware tests</h2><p>Judged by the person who ran the tests.</p>"
                    + _table([(v.get("title", ""), v.get("result", "")) for v in verdicts]))
    for page in pages:
        boxes = "".join(
            f"<section class=box><h3>{escape(s['title'])}{' · ' + escape(s['badge']) if s['badge'] else ''}</h3>"
            f"{_table(s['fields'])}{'<p>' + escape(s['note']) + '</p>' if s['note'] else ''}</section>"
            for s in page["sections"])
        body.append(f"<h2>{escape(page['title'])}</h2><div class=grid>{boxes}</div>")
    return (f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'>"
            f"<title>Hardware report: {escape(name)}</title><style>{CSS}</style><main><header><div><h1>{escape(name)}</h1>"
            f"<p>Hardware report · {escape(data['scanned_at'])}</p></div><div class=score><b>{score['value']}</b> / 100"
            f"<p>{escape(score['grade'])}</p></div></header>{''.join(body)}"
            f"<footer>{APP_NAME} {VERSION} by {escape(AUTHOR)}. The score counts only what was measured. "
            f"This report contains serial numbers and network details, so share it with care.</footer></main></html>")
