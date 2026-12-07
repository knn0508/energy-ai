"""Synthetic-injection harness (owner: qa). Not used by the pipeline."""


def utf8_stdout() -> None:
    """Make CLI printing safe where stdout defaults to cp1252 (Windows, redirected output)."""
    import sys
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
