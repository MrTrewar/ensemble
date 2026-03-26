from __future__ import annotations

import io
import threading
import webbrowser

from flask import Flask, redirect, render_template, request, send_file, url_for

from review_models import FieldDecision, ReviewSession

app = Flask(__name__, template_folder="templates")
_session: ReviewSession | None = None
_output_path: str = "export.xlsx"
_orientation: str = "rows"


def run(
    session: ReviewSession,
    output_path: str = "export.xlsx",
    orientation: str = "rows",
) -> None:
    global _session, _output_path, _orientation
    _session = session
    _output_path = output_path
    _orientation = orientation
    threading.Timer(0.5, lambda: webbrowser.open("http://localhost:5000")).start()
    app.run(host="127.0.0.1", port=5000, debug=False)


@app.route("/")
def index():
    doc = _session.current
    return render_template(
        "review.html",
        doc=doc,
        doc_index=_session.current_index + 1,
        total_docs=len(_session.documents),
        decided=len(doc.decisions),
        total_fields=len(doc.field_names()),
        is_first=_session.current_index == 0,
        is_last=_session.current_index == len(_session.documents) - 1,
        session_complete=_session.is_complete,
        orientation=_orientation,
    )


@app.route("/decide", methods=["POST"])
def decide():
    field_name = request.form["field_name"]
    source = request.form["source"]
    if source == "custom":
        value = request.form.get("custom_value", "")
    else:
        vote = _session.current.result.result[field_name].votes.get(source)
        value = vote.value if vote else None
    _session.current.decisions[field_name] = FieldDecision(value=value, source=source)
    return redirect(url_for("index"))


@app.route("/next")
def next_doc():
    _session.go_next()
    return redirect(url_for("index"))


@app.route("/prev")
def prev_doc():
    _session.go_prev()
    return redirect(url_for("index"))


@app.route("/export")
def export():
    orientation = request.args.get("orientation", _orientation)
    from excel_export import export_to_bytes
    data = export_to_bytes(_session.documents, orientation=orientation)
    return send_file(
        io.BytesIO(data),
        as_attachment=True,
        download_name="export.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
