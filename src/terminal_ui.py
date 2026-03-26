from __future__ import annotations

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import ScrollableContainer, Vertical
from textual.widgets import Footer, Header, RadioButton, RadioSet, Input, Static
from textual import on

from review_models import FieldDecision, ReviewSession


class FieldWidget(Vertical):
    """Widget for reviewing a single field."""

    def __init__(self, field_name: str, session: ReviewSession) -> None:
        super().__init__()
        self.field_name = field_name
        self.session = session

    def compose(self) -> ComposeResult:
        doc = self.session.current
        field_result = doc.result.result[self.field_name]
        decision = doc.decisions.get(self.field_name)
        conf = field_result.confidence.upper()
        decided_text = f" ✓ {decision.value} ({decision.source})" if decision else ""
        yield Static(f"[bold]{self.field_name}[/bold] [{conf}]{decided_text}")

        options = []
        for model_name, vote in field_result.votes.items():
            safe_model = model_name.replace(".", "_")
            label = f"{model_name}: {vote.value}"
            if vote.quote:
                label += f"  [{vote.quote[:60]}...]" if len(vote.quote) > 60 else f"  [{vote.quote}]"
            options.append(RadioButton(label, id=f"vote_{self.field_name}_{safe_model}"))

        options.append(RadioButton("Eigener Wert:", id=f"vote_{self.field_name}_custom"))
        yield RadioSet(*options, id=f"radioset_{self.field_name}")
        yield Input(
            placeholder="Eigenen Wert eingeben (e zum Aktivieren)",
            id=f"input_{self.field_name}",
            disabled=True,
        )


class ReviewApp(App):
    CSS = """
    FieldWidget { border: solid $primary; margin: 1; padding: 1; }
    FieldWidget.low { border: solid yellow; }
    FieldWidget Static { margin-bottom: 1; }
    Input { margin-top: 1; }
    """

    BINDINGS = [
        Binding("right", "next_doc", "Nächstes Dokument"),
        Binding("left", "prev_doc", "Vorheriges Dokument"),
        Binding("o", "toggle_orientation", "Orientierung wechseln"),
        Binding("x", "export", "Exportieren"),
        Binding("q", "quit", "Beenden"),
        Binding("e", "open_custom_input", "Eigener Wert eingeben"),
    ]

    def __init__(self, session: ReviewSession, output_path: str = "export.xlsx") -> None:
        super().__init__()
        self.session = session
        self.output_path = output_path
        self.orientation = "rows"

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static(self._progress_text(), id="progress")
        yield ScrollableContainer(*self._build_fields(), id="fields-container")
        yield Footer()

    def _progress_text(self) -> str:
        doc = self.session.current
        idx = self.session.current_index + 1
        total = len(self.session.documents)
        decided = len(doc.decisions)
        total_fields = len(doc.field_names())
        return (
            f"Dokument {idx}/{total} — {decided}/{total_fields} Felder entschieden  |  "
            f"Orientierung: {self.orientation}  |  ← → Navigation  |  o Orientierung  |  x Export  |  q Beenden"
        )

    def _build_fields(self) -> list[FieldWidget]:
        doc = self.session.current
        widgets = []
        for field_name in doc.field_names():
            w = FieldWidget(field_name, self.session)
            if doc.result.result[field_name].confidence == "low":
                w.add_class("low")
            widgets.append(w)
        return widgets

    def _refresh_view(self) -> None:
        """Rebuild the field container and progress after navigation."""
        container = self.query_one("#fields-container", ScrollableContainer)
        container.remove_children()
        for w in self._build_fields():
            container.mount(w)
        self.query_one("#progress", Static).update(self._progress_text())

    @on(RadioSet.Changed)
    def on_radio_changed(self, event: RadioSet.Changed) -> None:
        set_id = event.radio_set.id or ""
        if not set_id.startswith("radioset_"):
            return
        field_name = set_id[len("radioset_"):]
        btn_id = event.pressed.id or ""
        prefix = f"vote_{field_name}_"
        source = btn_id[len(prefix):]

        input_widget = self.query_one(f"#input_{field_name}", Input)
        if source == "custom":
            input_widget.disabled = False
            input_widget.focus()
        else:
            input_widget.disabled = True
            doc = self.session.current
            # source is the sanitized model name (dots replaced); find original key
            votes = doc.result.result[field_name].votes
            original_key = next(
                (k for k in votes if k.replace(".", "_") == source), source
            )
            vote = votes.get(original_key)
            value = vote.value if vote else None
            doc.decisions[field_name] = FieldDecision(value=value, source=original_key)

    @on(Input.Submitted)
    def on_input_submitted(self, event: Input.Submitted) -> None:
        input_id = event.input.id or ""
        if not input_id.startswith("input_"):
            return
        field_name = input_id[len("input_"):]
        self.session.current.decisions[field_name] = FieldDecision(
            value=event.value, source="custom"
        )

    def action_open_custom_input(self) -> None:
        """Activate custom input for the first field (open for user to type)."""
        doc = self.session.current
        for field_name in doc.field_names():
            try:
                input_widget = self.query_one(f"#input_{field_name}", Input)
                input_widget.disabled = False
                input_widget.focus()
                return
            except Exception:
                continue

    async def on_key(self, event) -> None:
        """Handle Escape key to cancel custom input."""
        if event.key == "escape":
            focused = self.focused
            if isinstance(focused, Input) and focused.id and focused.id.startswith("input_"):
                event.stop()
                focused.disabled = True
                focused.value = ""
                field_name = focused.id[len("input_"):]
                try:
                    self.query_one(f"#radioset_{field_name}", RadioSet).focus()
                except Exception:
                    pass

    def action_next_doc(self) -> None:
        self.session.go_next()
        self._refresh_view()

    def action_prev_doc(self) -> None:
        self.session.go_prev()
        self._refresh_view()

    def action_toggle_orientation(self) -> None:
        self.orientation = "columns" if self.orientation == "rows" else "rows"
        self.query_one("#progress", Static).update(self._progress_text())
        self.notify(f"Orientierung: {self.orientation}")

    def action_export(self) -> None:
        from excel_export import export_to_file
        export_to_file(self.session.documents, self.output_path, orientation=self.orientation)
        if not self.session.is_complete:
            self.notify(
                f"⚠ Export mit unentschiedenen Feldern → {self.output_path}",
                severity="warning",
            )
        else:
            self.notify(f"✓ Exportiert nach {self.output_path} (Orientierung: {self.orientation})")


def run(session: ReviewSession, output_path: str = "export.xlsx") -> None:
    app = ReviewApp(session, output_path)
    app.run()
