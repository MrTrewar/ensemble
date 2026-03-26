from __future__ import annotations

import html as _html
import io
import socket
import threading
import webbrowser

from flask import Flask, redirect, render_template, request, send_file, url_for

from review_models import FieldDecision, ReviewSession

_HIGHLIGHT_COLORS = [
    "#fff176", "#a5d6a7", "#90caf9", "#f48fb1", "#ffe0b2",
    "#b39ddb", "#80cbc4", "#c8e6c9", "#ffccbc", "#b0bec5",
]


def _langextract_html(source_text: str, items: list) -> tuple[str, list[dict]]:
    """Return (highlighted_html, legend) for the LangExtract panel."""
    if not items:
        return _html.escape(source_text).replace("\n", "<br>"), []

    classes = list(dict.fromkeys(x.extraction_class for x in items if x.extraction_class))
    color_map = {cls: _HIGHLIGHT_COLORS[i % len(_HIGHLIGHT_COLORS)] for i, cls in enumerate(classes)}
    legend = [{"name": cls, "color": color_map[cls]} for cls in classes]

    valid = sorted(
        [x for x in items if x.char_start is not None and x.char_end is not None],
        key=lambda x: x.char_start,
    )

    parts, pos = [], 0
    for item in valid:
        s, e = item.char_start, item.char_end
        if s < pos or e > len(source_text):
            continue
        parts.append(_html.escape(source_text[pos:s]))
        color = color_map.get(item.extraction_class, "#fff176")
        parts.append(
            f'<mark style="background:{color};border-radius:3px;padding:0 2px" '
            f'title="{_html.escape(item.extraction_class)}">'
            f'{_html.escape(source_text[s:e])}</mark>'
        )
        pos = e
    parts.append(_html.escape(source_text[pos:]))
    return "".join(parts).replace("\n", "<br>"), legend

app = Flask(__name__, template_folder="templates")
_session: ReviewSession | None = None
_output_path: str = "export.xlsx"
_orientation: str = "rows"


def _get_session() -> ReviewSession:
    if _session is None:
        raise RuntimeError("ReviewSession not initialized. Call run() first.")
    return _session


def run(
    session: ReviewSession,
    output_path: str = "export.xlsx",
    orientation: str = "rows",
) -> None:
    global _session, _output_path, _orientation
    _session = session
    _output_path = output_path
    _orientation = orientation
    port = next(
        p for p in range(5000, 5020)
        if socket.socket().connect_ex(("127.0.0.1", p)) != 0
    )
    threading.Timer(0.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    app.run(host="127.0.0.1", port=port, debug=False)


@app.route("/")
def index():
    from flask import make_response
    sess = _get_session()
    doc = sess.current
    lx_items = doc.result.langextract or []
    source_text = doc.result.source_text or ""
    lx_html, lx_legend = _langextract_html(source_text, lx_items)

    resp = make_response(render_template(
        "review.html",
        doc=doc,
        doc_index=sess.current_index + 1,
        total_docs=len(sess.documents),
        decided=len(doc.decisions),
        total_fields=len(doc.field_names()),
        is_first=sess.current_index == 0,
        is_last=sess.current_index == len(sess.documents) - 1,
        session_complete=sess.is_complete,
        orientation=_orientation,
        lx_html=lx_html,
        lx_legend=lx_legend,
        lx_items=lx_items,
    ))
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/decide", methods=["POST"])
def decide():
    sess = _get_session()
    field_name = request.form["field_name"]
    source = request.form["source"]
    if source == "custom":
        value = request.form.get("custom_value", "")
    else:
        vote = sess.current.result.result[field_name].votes.get(source)
        value = vote.value if vote else None
    sess.current.decisions[field_name] = FieldDecision(value=value, source=source)
    return redirect(url_for("index") + f"#field_{field_name}")


@app.route("/next")
def next_doc():
    _get_session().go_next()
    return redirect(url_for("index"))


@app.route("/prev")
def prev_doc():
    _get_session().go_prev()
    return redirect(url_for("index"))


@app.route("/export")
def export():
    orientation = request.args.get("orientation", _orientation)
    from excel_export import export_to_bytes
    data = export_to_bytes(_get_session().documents, orientation=orientation)
    return send_file(
        io.BytesIO(data),
        as_attachment=True,
        download_name="export.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
