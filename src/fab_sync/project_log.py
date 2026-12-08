"""Append project attempts to a durable ledger and publish its HTML companion."""

from __future__ import annotations

import fcntl
import io
from pathlib import Path
import sys
import tempfile
from typing import TextIO

from .html_log import render_html_log


class LogInUseError(RuntimeError):
    pass


def html_log_path(log_path: Path) -> Path:
    if log_path.suffix.lower() == ".log":
        return log_path.with_suffix(".html")
    return log_path.with_name(log_path.name + ".html")


class ProjectLog:
    """A tee destination; plain text is flushed before each atomic HTML update."""

    def __init__(self, path: Path, *, title: str, import_legacy: bool = False) -> None:
        self.path = path
        self.html_path = html_log_path(path)
        self.title = title
        self.import_legacy = import_legacy
        self._file: TextIO | None = None
        self._text = io.StringIO()
        self._dirty = False
        self._warned = False

    def __enter__(self) -> ProjectLog:
        self._file = self.path.open("a+", encoding="utf-8", newline="")
        try:
            try:
                fcntl.flock(self._file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise LogInUseError(
                    f"Execution log is already in use: {self.path}. "
                    "Finish the other attempt before retrying this project."
                ) from exc
            self._file.seek(0)
            existing = self._file.read()
            self._file.seek(0, io.SEEK_END)
            self._text.write(existing)
            if not existing and self.import_legacy:
                self._import_previous_logs()
            self._dirty = True  # Rebuild a missing or stale companion on every invocation.
        except BaseException:
            self._file.close()
            self._file = None
            raise
        return self

    def _import_previous_logs(self) -> None:
        # Derived summaries/consolidated samples have other headers. Import original
        # execution logs once, preserving the original files and avoiding duplicates.
        imported = []
        for source in sorted(self.path.parent.glob("*.log")):
            if source.resolve() == self.path.resolve():
                continue
            with source.open(encoding="utf-8", newline="") as stream:
                prefix = stream.read(256).lstrip()
                if not prefix.startswith(("FabSync execution", "FabSync attempt:")):
                    continue
                stream.seek(0)
                text = stream.read()
            imported.append(f"\n{'=' * 80}\nSOURCE: {source.name}\n{'=' * 80}\n")
            imported.append(text)
            if not text.endswith("\n"):
                imported.append("\n")
        # Read every source successfully before marking the shared ledger nonempty.
        # A failed read can then be retried without skipping the remaining history.
        if imported:
            self.write("".join(imported))

    def write(self, value: str) -> int:
        assert self._file is not None
        self._file.write(value)
        self._text.write(value)
        self._dirty = True
        return len(value)

    def flush(self) -> None:
        assert self._file is not None
        self._file.flush()
        if not self._dirty:
            return
        temporary: Path | None = None
        try:
            page = render_html_log(
                self._text.getvalue(), title=self.title, log_filename=self.path.name,
            )
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="", dir=self.html_path.parent,
                prefix=f".{self.html_path.name}.", suffix=".tmp", delete=False,
            ) as output:
                temporary = Path(output.name)
                output.write(page)
            temporary.replace(self.html_path)
            self._dirty = False
            self._warned = False
        except OSError as exc:
            # A presentation failure must not discard records or prevent the client
            # from answering a prompt. Retry at the next flush; retain the last HTML.
            if not self._warned:
                print(f"Could not update HTML log {self.html_path}: {exc}. "
                      f"Plain-text records are saved in {self.path}.", file=sys.stderr)
                self._warned = True
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def __exit__(self, *_: object) -> None:
        assert self._file is not None
        try:
            self.flush()
        finally:
            self._file.close()  # Also releases the process lock, including after interruption.
            self._file = None
