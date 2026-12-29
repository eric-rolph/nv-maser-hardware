"""Run a generator script and note how it opens the files it writes.

Usage: ``python -m hwcheck.genrun <script> [arguments for the script]``

The script runs unchanged, as ``python <script>`` would run it. The only
addition is a note, for every file opened for writing, of the mode, the
``newline`` and the ``encoding`` that were passed. The notes go to the JSON
file named by the ``HWCHECK_GENRUN_RECORD`` environment variable.

Why: a file opened in text mode without ``newline=`` gets CRLF line endings
on Windows and LF elsewhere, and one opened without ``encoding=`` gets the
code page of the machine. Run on one platform alone, the output cannot show
that. With the note, the harness can tell on any platform that the bytes
depend on the platform.

The harness starts this runner in Python's UTF-8 mode (``PYTHONUTF8=1``), so
that the text a script writes, and what it reads, is the same on every
machine and under every setting of the caller. The note still says where the
script named no encoding.
"""

from __future__ import annotations

import builtins
import io
import json
import os
import runpy
import sys
import traceback


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        raise SystemExit("usage: python -m hwcheck.genrun <script> [arguments]")
    script = os.path.abspath(args[0])
    record_path = os.environ.get("HWCHECK_GENRUN_RECORD")
    records: list[dict] = []
    real_open = io.open

    def recording_open(
        file,
        mode="r",
        buffering=-1,
        encoding=None,
        errors=None,
        newline=None,
        closefd=True,
        opener=None,
    ):
        handle = real_open(file, mode, buffering, encoding, errors, newline, closefd, opener)
        if any(flag in mode for flag in "wax+"):
            try:
                name = os.path.abspath(os.fspath(file))
            except TypeError:  # a file descriptor, not a path
                name = None
            if name is not None:
                records.append(
                    {
                        "path": name,
                        "binary": "b" in mode,
                        "newline": newline,
                        "encoding": encoding,
                    }
                )
        return handle

    real_text_encoding = io.text_encoding

    def text_encoding(encoding, stacklevel=2):
        # pathlib settles a missing encoding with io.text_encoding() before it
        # opens the file: "locale", or "utf-8" in UTF-8 mode. Hand None on, so
        # that the note says that the script named none. open() then chooses
        # exactly what pathlib would have chosen.
        if encoding is None:
            return None
        return real_text_encoding(encoding, stacklevel + 1)

    builtins.open = recording_open
    io.open = recording_open
    io.text_encoding = text_encoding
    sys.argv = [script, *args[1:]]
    # ``python script.py`` puts the script's folder first on the import path.
    sys.path[0:0] = [os.path.dirname(script)]
    try:
        runpy.run_path(script, run_name="__main__")
    except Exception as exc:
        # Show the traceback that ``python script.py`` would show: from the
        # script's own first frame, without the frames of this runner.
        trace = exc.__traceback__
        while trace is not None and os.path.abspath(trace.tb_frame.f_code.co_filename) != script:
            trace = trace.tb_next
        traceback.print_exception(type(exc), exc, trace or exc.__traceback__)
        raise SystemExit(1) from None
    finally:
        builtins.open = real_open
        io.open = real_open
        io.text_encoding = real_text_encoding
        if record_path:
            with real_open(record_path, "w", encoding="utf-8", newline="\n") as handle:
                json.dump(records, handle)


if __name__ == "__main__":
    main()
