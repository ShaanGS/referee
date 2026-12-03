"""Terminal styling for Referee's human output. Colour only on a terminal: piped output
(tests, logs, CI) stays plain text, and NO_COLOR / FORCE_COLOR are honoured. The words
are the same either way, so nothing that reads the output depends on the colour."""
import os
import re
import sys

_US = re.compile(r"(?<=\d) us\b")
_BIG = re.compile(r"(?<![\w.\-:/])(\d{4,})(?=\.\d|(?![\w.\-:/]))")


def _on() -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return sys.stdout.isatty() and os.environ.get("TERM") != "dumb"


ON = _on()
_CODES = {"b": "1", "dim": "2", "red": "38;5;203", "green": "38;5;78", "yellow": "38;5;214",
          "blue": "38;5;111", "grey": "38;5;245"}
BADGE = {"PASS": "30;48;5;78", "FAIL": "30;48;5;203", "TAMPER": "30;48;5;214", "INCONCLUSIVE": "30;48;5;250"}
TONE = {"PASS": "green", "FAIL": "red", "TAMPER": "yellow", "INCONCLUSIVE": "grey"}


def c(text: str, *styles: str) -> str:
    styles = tuple(s for s in styles if s)
    if not ON or not styles:
        return text
    return "\x1b[" + ";".join(_CODES[s] for s in styles) + "m" + text + "\x1b[0m"


def badge(verdict: str) -> str:
    """The verdict as a solid block on a terminal, ' FAIL ' in plain text."""
    t = f" {verdict} "
    return f"\x1b[1;{BADGE[verdict]}m{t}\x1b[0m" if ON and verdict in BADGE else t


def tone(verdict: str, text: str | None = None) -> str:
    return c(text if text is not None else verdict, "b", TONE.get(verdict, "grey"))


def nice(s) -> str:
    """Thousands separators and µs, as on the HTML report."""
    return _BIG.sub(lambda m: f"{int(m.group(1)):,}", _US.sub(" µs", str(s))).replace("<= ", "≤ ").replace(">= ", "≥ ")


def rule(title: str, width: int = 72) -> str:
    return c("── ", "grey") + c(title, "b") + " " + c("─" * max(4, width - len(title) - 4), "grey")


def styled_log(line: str) -> None:
    """Progress lines from run_check: '[referee] ...' turns into a quiet bullet, warnings stand out."""
    if line.startswith("[referee] "):
        msg = line[len("[referee] "):]
        if msg.startswith("WARNING"):
            print("  " + c("!", "b", "yellow") + " " + c(msg, "yellow"), flush=True)
        else:
            print("  " + c("·", "grey") + " " + c(msg, "grey"), flush=True)
    else:
        print(line, flush=True)
