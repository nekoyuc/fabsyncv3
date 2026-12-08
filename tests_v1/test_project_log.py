from html.parser import HTMLParser
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fab_sync.app_server import AppServerError, ExecutionLogger, run
from fab_sync.html_log import render_html_log
from fab_sync.project_log import ProjectLog


class RenderedLog(HTMLParser):
    """Read actual visible source nodes, rather than an embedded backup payload."""

    def __init__(self, page: str):
        super().__init__(convert_charrefs=True)
        self.source = []
        self.in_source = False
        self.ids = []
        self.links = []
        self.labels = []
        self.tags = []
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append(tag)
        if tag == "code" and attrs.get("class") == "source":
            self.in_source = True
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "a":
            self.links.append(attrs["href"])
        if tag == "article":
            self.labels.append(attrs["aria-label"])

    def handle_endtag(self, tag):
        if tag == "code":
            self.in_source = False

    def handle_data(self, data):
        if self.in_source:
            self.source.append(data)

    @property
    def text(self):
        return "".join(self.source)


class HtmlLogTests(unittest.TestCase):
    def test_human_help_is_visible_as_assistance_without_becoming_an_approval(self):
        text = (
            'FabSync execution\nHuman help pending: {"status":"pending"}\n'
            'HUMAN HELP — MAKER PLAN\nWhere are the files?\n'
            'FabSync waiting for human help: resume to answer\n'
            'Human help answered: {"answer":"/tmp/files", "status":"answered"}\n'
        )
        parsed = RenderedLog(render_html_log(text, title="help", log_filename="execution.log"))
        self.assertEqual(parsed.text, text)
        self.assertIn("Human assistance needed", parsed.labels)
        self.assertIn("Human assistance response", parsed.labels)
        self.assertFalse(any("approved" in label for label in parsed.labels))

    def test_full_source_preserved_and_untrusted_text_cannot_become_markup(self):
        dangerous = '</code></script><script>alert("bad")</script><img src=x onerror=alert(1)>'
        record = json.dumps({"repeated": [dangerous, dangerous], "svg": "<svg>λ & 燈</svg>"}, indent=2)
        text = (
            "FabSync attempt: 2026-09-10T09:19:36-07:00\r\n"
            "FabSync execution\r\n=== CLIENT DESIGN REVIEW ===\n"
            "[1] CALL fabsync.example\n    arguments: " + record + "\n"
            'Tool approval response: {"decision": "declined", "feedback": "keep it"}\n'
            'Client response: {"decision": "approved"}\n'
            "Unknown future record: \t trailing spaces  \nNo final newline"
        )
        page = render_html_log(text, title=dangerous, log_filename='my "log".log')
        parsed = RenderedLog(page)
        self.assertEqual(parsed.text, text)
        self.assertEqual(parsed.tags.count("script"), 1)  # Only the application's navigation script.
        self.assertNotIn("img", parsed.tags)
        self.assertNotIn("svg", parsed.tags)
        self.assertNotIn("details", parsed.tags)
        self.assertEqual(len(parsed.ids), len(set(parsed.ids)))
        self.assertTrue(all(link[1:] in parsed.ids for link in parsed.links if link.startswith("#")))
        self.assertIn('my%20%22log%22.log', parsed.links)
        self.assertIn("Human tool decision · declined", parsed.labels)
        self.assertIn("Client design decision · approved", parsed.labels)
        self.assertEqual(sum(value.startswith("L") for value in parsed.ids), text.count("\n") + 1)

    def test_empty_partial_and_malformed_records_render_without_assuming_approval(self):
        for text in ["", "FabSync execution\nTool approval response: {", 'Client response: {"decision":',
                     'Client response: []\n', 'Client response: {broken}\n', 'Client response: {"decision":"unknown"}\n']:
            with self.subTest(text=text):
                parsed = RenderedLog(render_html_log(text, title="test", log_filename="execution.log"))
                self.assertEqual(parsed.text, text)
                self.assertFalse(any("· approved" in label for label in parsed.labels))

    def test_imported_files_and_native_attempts_have_distinct_navigation(self):
        text = (
            "SOURCE: old.log\nFabSync execution\n=== PLAN ===\nStage status: completed\n"
            "SOURCE: newer.log\nFabSync attempt: yesterday\nFabSync execution\n"
            "=== EXECUTE ===\nFabSync failed: stopped\n"
            "FabSync attempt: today\nFabSync execution\n=== REVIEW ===\n"
        )
        parsed = RenderedLog(render_html_log(text, title="project", log_filename="execution.log"))
        self.assertEqual(parsed.text, text)
        self.assertEqual([i for i in parsed.ids if i.startswith("attempt-")],
                         ["attempt-1", "attempt-2", "attempt-3"])
        self.assertEqual(len([i for i in parsed.ids if i.startswith("stage-")]), 3)


class ProjectLogTests(unittest.TestCase):
    def invoke(self, root, execute, **kwargs):
        output = io.StringIO()
        with mock.patch("fab_sync.app_server.AppServerClient") as client:
            client.return_value.__enter__.return_value.execute.side_effect = execute
            result = run(
                kwargs.pop("prompt", "make a lamp"), project_root=root, project="lamp", projects_root=root.parent / "projects", output=output,
                client_design_review=lambda *_: {"decision": "approved"}, **kwargs,
            )
        return result, output.getvalue()

    def assert_companion_matches(self, directory, stem="execution"):
        text = (directory / f"{stem}.log").read_text()
        page = (directory / f"{stem}.html").read_text()
        self.assertEqual(RenderedLog(page).text, text)
        return text, page

    def test_failed_retry_resume_and_fresh_attempt_share_one_pair(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fab_sync"
            root.mkdir()
            logs = root.parent / "projects/lamp/logs"
            def failed(_prompt, logger, **_kwargs):
                logger.begin_stage("FIRST TRY")
                raise AppServerError("first attempt failed")
            with self.assertRaisesRegex(AppServerError, "first attempt failed"):
                self.invoke(root, failed)
            before, _ = self.assert_companion_matches(logs)
            self.assertIn("FabSync failed: first attempt failed", before)

            def resumed(_prompt, logger, **kwargs):
                self.assertEqual(kwargs["resume_directory"], root / "saved-run")
                logger.begin_stage("RESUMED TRY")
                logger.final_message = "Resume finished."
                logger.finish("completed")
                return logger.final_message
            result, resumed_output = self.invoke(root, resumed, resume_directory=root / "saved-run")
            after, _ = self.assert_companion_matches(logs)
            self.assertEqual(result, "Resume finished.")
            self.assertEqual(after, before + resumed_output)

            def fresh(_prompt, logger, **kwargs):
                self.assertNotIn("resume_directory", kwargs)
                logger.begin_stage("NEW TRY")
                logger.final_message = "Fresh attempt finished."
                logger.finish("completed")
                return logger.final_message
            _, fresh_output = self.invoke(root, fresh, prompt="make a different lamp")
            final, page = self.assert_companion_matches(logs)
            self.assertEqual(final, after + fresh_output)
            self.assertEqual(final.count("FabSync attempt:"), 3)
            self.assertIn('id="attempt-3"', page)
            self.assertIn("Request: make a different lamp", final)
            self.assertEqual({p.name for p in logs.iterdir()}, {"execution.log", "execution.html"})

    def test_html_is_updated_before_human_callback_and_after_decision(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fab_sync"
            root.mkdir()
            logs = root.parent / "projects/lamp/logs"
            def execute(_prompt, logger, **_kwargs):
                logger.begin_stage("CLIENT DESIGN REVIEW")
                logger.present_tool_approval({"message": "Allow simulated purchase?", "_meta": {"tool_params": {"quantity": 2}}})
                text, page = self.assert_companion_matches(logs)
                self.assertIn("Allow simulated purchase?", text)
                self.assertIn('class="block attention"', page)
                logger.record_tool_approval({"decision": "declined"})
                _, page = self.assert_companion_matches(logs)
                self.assertIn("Human tool decision · declined", page)
                return "stopped"
            self.invoke(root, execute)

    def test_legacy_logs_import_once_without_importing_derived_samples(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fab_sync"
            root.mkdir()
            logs = root.parent / "projects/lamp/logs"
            logs.mkdir(parents=True)
            originals = {
                "20260909-first.log": "FabSync execution\nRequest: first\nFabSync failed: timeout\n",
                "20260910-second.log": "FabSync execution\nRequest: second\nresult without newline",
            }
            for name, value in originals.items():
                (logs / name).write_text(value)
            (logs / "lamp-consolidated.log").write_text("Consolidated execution logs\n" + "".join(originals.values()))
            (logs / "lamp-readable.log").write_text("APHELION · FORMATTED SAMPLE\n")
            self.invoke(root, lambda *_args, **_kwargs: "done")
            self.invoke(root, lambda *_args, **_kwargs: "done")
            text, page = self.assert_companion_matches(logs)
            for name, value in originals.items():
                self.assertEqual((logs / name).read_text(), value)
                self.assertEqual(text.count(f"SOURCE: {name}"), 1)
                self.assertEqual(text.count(value), 1)
            self.assertNotIn("FORMATTED SAMPLE", text)
            self.assertNotIn("Consolidated execution logs", text)
            self.assertLess(text.index("Request: first"), text.index("Request: second"))
            self.assertIn('id="attempt-4"', page)

    def test_custom_path_appends_and_gets_a_companion_without_default_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fab_sync"
            root.mkdir()
            for _ in range(2):
                self.invoke(root, lambda *_args, **_kwargs: "done", log_file=Path("history/custom.log"))
            history = root.parent / "projects/lamp/history"
            text, _ = self.assert_companion_matches(history, "custom")
            self.assertEqual(text.count("FabSync attempt:"), 2)
            self.assertFalse((root.parent / "projects/lamp/logs").exists())
            # A user-specified .html log must never be overwritten by its companion.
            custom = root / "special.html"
            self.invoke(root, lambda *_args, **_kwargs: "done", log_file=custom)
            self.assertTrue(custom.read_text().startswith("\nFabSync attempt:"))
            self.assertEqual(RenderedLog((root / "special.html.html").read_text()).text, custom.read_text())

    def test_failed_legacy_read_does_not_leave_a_partially_imported_ledger(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fab_sync"
            root.mkdir()
            first = root / "20260909-first.log"
            second = root / "20260910-second.log"
            first.write_text("FabSync execution\nfirst original\n")
            second.write_bytes(b"FabSync execution\ninvalid UTF-8: \xff")
            path = root / "execution.log"
            with self.assertRaises(UnicodeDecodeError):
                with ProjectLog(path, title="lamp", import_legacy=True):
                    pass
            self.assertEqual(path.read_bytes(), b"")
            second.write_text("FabSync execution\nsecond original\n")
            with ProjectLog(path, title="lamp", import_legacy=True):
                pass
            text, _ = self.assert_companion_matches(root)
            self.assertIn(first.read_text(), text)
            self.assertIn(second.read_text(), text)

    def test_keyboard_interrupt_is_saved_and_a_later_retry_can_open_log(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fab_sync"
            root.mkdir()
            with self.assertRaises(KeyboardInterrupt):
                self.invoke(root, mock.Mock(side_effect=KeyboardInterrupt))
            logs = root.parent / "projects/lamp/logs"
            text, page = self.assert_companion_matches(logs)
            self.assertIn("FabSync interrupted by user.", text)
            self.assertIn('class="block error"', page)
            self.invoke(root, lambda *_args, **_kwargs: "retry")
            self.assertEqual(self.assert_companion_matches(logs)[0].count("FabSync attempt:"), 2)

    def test_second_writer_is_rejected_without_changing_the_active_ledger(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fab_sync"
            root.mkdir()
            logs = root.parent / "projects/lamp/logs"
            logs.mkdir(parents=True)
            path = logs / "execution.log"
            with ProjectLog(path, title="lamp") as first:
                first.write("active writer\n")
                first.flush()
                with self.assertRaisesRegex(AppServerError, "already in use"):
                    self.invoke(root, mock.Mock())
                self.assertEqual(path.read_text(), "active writer\n")
                first.write("still active\n")
            self.assertEqual(self.assert_companion_matches(logs)[0], "active writer\nstill active\n")

    def test_atomic_html_failure_keeps_plain_records_and_recovers_on_next_flush(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "execution.log"
            with ProjectLog(path, title="lamp") as ledger:
                ledger.write("first record\n")
                ledger.flush()
                original_html = ledger.html_path.read_text()
                with mock.patch.object(Path, "replace", side_effect=OSError("disk full")), \
                     mock.patch("sys.stderr", new_callable=io.StringIO) as warning:
                    ledger.write("second record\n")
                    ledger.flush()
                    ledger.flush()
                    self.assertEqual(warning.getvalue().count("Could not update HTML log"), 1)
                self.assertEqual(path.read_text(), "first record\nsecond record\n")
                self.assertEqual(ledger.html_path.read_text(), original_html)
                self.assertEqual(list(Path(directory).glob("*.tmp")), [])
                ledger.flush()
                self.assertEqual(RenderedLog(ledger.html_path.read_text()).text, path.read_text())


if __name__ == "__main__":
    unittest.main()
