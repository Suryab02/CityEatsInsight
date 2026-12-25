"""Messages that show up both in the log and, on GitHub Actions, as annotations on the run.

Annotations can be read from the run's summary page (and through the checks API)
without opening the full log, so every failure says plainly what went wrong.
"""

import os


def _escape(text: str) -> str:
    return str(text).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _escape_prop(text: str) -> str:
    return _escape(text).replace(":", "%3A").replace(",", "%2C")


def _emit(kind: str, title: str, message: str) -> None:
    print(f"{kind.upper()}: {title}: {message}", flush=True)
    if os.getenv("GITHUB_ACTIONS") == "true":
        print(f"::{kind} title={_escape_prop(title)}::{_escape(message)[:4000]}", flush=True)


def error(title: str, message: str) -> None:
    _emit("error", title, message)


def warning(title: str, message: str) -> None:
    _emit("warning", title, message)


def notice(title: str, message: str) -> None:
    _emit("notice", title, message)
