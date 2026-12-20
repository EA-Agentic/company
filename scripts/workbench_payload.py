"""Fixed commands executed inside the offline Workbench container."""
from __future__ import annotations

import argparse
import hashlib
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
import sys
import re
import subprocess
from tempfile import TemporaryDirectory

INPUT = Path("/input/source")
RESULT = Path("/output/result")
MAX_INPUT_BYTES = 256 * 1024
MAX_OUTPUT_BYTES = 8 * 1024 * 1024
VIEWPORT = (1280, 900)
PROFILE_LABEL = "org.agentic_company.sandbox.profile"
PROFILES = {"terminal.inspect": "workbench-terminal-v1", "browser.screenshot": "workbench-browser-v1", "document.outline": "workbench-outline-v1", "document.pdf": "workbench-export-v2", "document.docx": "workbench-export-v2"}
TERMINAL_COMMAND = "inspect_text_v1"

CSP = (
    "default-src 'none'; script-src 'none'; style-src 'unsafe-inline'; "
    "img-src data:; base-uri 'none'; form-action 'none'; object-src 'none'"
)
CONTAINERS = frozenset({
    "article", "aside", "b", "blockquote", "caption", "code", "dd", "div", "dl", "dt", "em",
    "figcaption", "figure", "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header", "i", "li",
    "main", "mark", "nav", "ol", "p", "pre", "section", "small", "span", "strong", "style",
    "sub", "sup", "table", "tbody", "td", "tfoot", "th", "thead", "tr", "ul",
})
VOID_TAGS = frozenset({"br", "hr", "img", "wbr"})
SKIP_CONTENT = frozenset({"iframe", "noscript", "object", "script", "svg", "template", "title"})
PRESENTATION_ATTRIBUTES = frozenset({"class", "dir", "id", "lang", "style", "title", "height", "width",
                                     "alt", "colspan", "rowspan"})
IMAGE_DATA = re.compile(r"data:image/(?:png|jpeg|webp);base64,[A-Za-z0-9+/]+={0,2}")


class StaticDocument(HTMLParser):
    """Render layout, text, inline styling and embedded raster images."""
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.suppressed: list[str] = []
        self.in_style = False

    def handle_starttag(self, tag, attrs):
        if self.suppressed or tag in SKIP_CONTENT:
            if tag in SKIP_CONTENT:
                self.suppressed.append(tag)
            return
        if tag not in CONTAINERS and tag not in VOID_TAGS:
            return
        attributes = []
        for name, value in attrs:
            if value is None:
                continue
            if (name in PRESENTATION_ATTRIBUTES or
                    (tag == "img" and name == "src" and IMAGE_DATA.fullmatch(value))):
                attributes.append(f' {name}="{escape(value, quote=True)}"')
        self.parts.append(f"<{tag}{''.join(attributes)}>")
        if tag == "style":
            self.in_style = True

    def handle_endtag(self, tag):
        if self.suppressed:
            if self.suppressed[-1] == tag:
                self.suppressed.pop()
            return
        if tag in CONTAINERS:
            self.parts.append(f"</{tag}>")
        if tag == "style":
            self.in_style = False

    def handle_data(self, data):
        if not self.suppressed:
            self.parts.append(data.replace("<", r"\3c ") if self.in_style else escape(data, quote=False))


def static_html(data: bytes) -> str:
    parser = StaticDocument()
    parser.feed(data.decode("utf-8-sig"))
    parser.close()
    return (f'<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" '
            f'content="{CSP}">' + "".join(parser.parts))


def inspect_text(data: bytes) -> dict:
    text = data.decode("utf-8")
    return {
        "command": TERMINAL_COMMAND,
        "source_sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "lines": text.count("\n") + int(bool(text and not text.endswith("\n"))),
    }


def screenshot(data: bytes) -> bytes:
    with TemporaryDirectory(prefix="workbench-", dir="/tmp") as base:
        root = Path(base)
        document = root / "index.html"
        document.write_text(static_html(data), encoding="utf-8")
        image = root / "screenshot.png"
        width, height = VIEWPORT
        completed = subprocess.run([
            "/usr/bin/chromium", "--headless", "--disable-gpu", "--disable-dev-shm-usage",
            "--disable-background-networking", "--disable-extensions", "--disable-crash-reporter",
            "--no-first-run", "--no-proxy-server", "--force-device-scale-factor=1",
            "--timeout=5000", f"--user-data-dir={root / 'profile'}",
            f"--window-size={width},{height}", f"--screenshot={image}", document.as_uri(),
        ], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=16, check=False)
        if completed.returncode != 0:
            raise RuntimeError("BROWSER_FAILED")
        with image.open("rb") as handle:
            artifact = handle.read(MAX_OUTPUT_BYTES + 1)
        if not 1 <= len(artifact) <= MAX_OUTPUT_BYTES:
            raise RuntimeError("BROWSER_OUTPUT_SIZE")
        return artifact



def document_lines(data: bytes) -> list[str]:
    if len(data) > MAX_INPUT_BYTES:
        raise ValueError("DOCUMENT_TOO_LARGE")
    text = data.decode("utf-8", errors="strict")
    if any(ord(c) < 32 and c not in "\t\r\n" for c in text):
        raise ValueError("DOCUMENT_CONTROL_CHARACTER")
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def document_outline(data: bytes) -> dict:
    headings = []
    fenced = False
    for number, line in enumerate(document_lines(data), 1):
        if line.lstrip().startswith(chr(96) * 3):
            fenced = not fenced
            continue
        match = re.fullmatch(r"(#{1,6})[ \t]+(.+?)\s*", line)
        if not fenced and match:
            headings.append({"line": number, "level": len(match[1]), "title": match[2][:256]})
            if len(headings) > 512:
                raise ValueError("DOCUMENT_OUTLINE_LIMIT")
    return {"source_sha256": hashlib.sha256(data).hexdigest(), "headings": headings}


def deterministic_result(capability: str, data: bytes) -> bytes:
    if capability == "document.outline":
        result = json.dumps(document_outline(data), sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    elif capability in ("document.pdf", "document.docx"):
        from delivery_export_profile import render
        result = render(document_lines(data), capability)
    else:
        raise ValueError("UNSUPPORTED_DOCUMENT_CAPABILITY")
    if len(result) > MAX_OUTPUT_BYTES:
        raise ValueError("DOCUMENT_OUTPUT_LIMIT")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capability", choices=PROFILES)
    args = parser.parse_args()
    try:
        with INPUT.open("rb") as handle:
            data = handle.read(MAX_INPUT_BYTES + 1)
        if not 1 <= len(data) <= MAX_INPUT_BYTES or b"\x00" in data:
            return 2
        if args.capability == "terminal.inspect":
            output = json.dumps(inspect_text(data), sort_keys=True).encode("utf-8")
        elif args.capability == "browser.screenshot":
            output = screenshot(data)
        else:
            output = deterministic_result(args.capability, data)
        RESULT.write_bytes(output)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
        return 2
    return 0


if __name__ == "__main__":
    # Isolated Python (-I) omits the script directory. Only load sibling
    # profiles from the immutable image, never the mounted input directory.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())
