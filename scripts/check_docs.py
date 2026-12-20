"""Check repository-relative Markdown links and local illustrations offline."""

import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from functools import cache
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
# The guides use ATX headings, inline links and raw HTML for sized images.
LINK = re.compile(
    r"""\]\(([^)\s]+)\)|<(?:a|img)\b[^>]*?\b(?:href|src)=["']([^"']+)["']""", re.I
)
FENCE = re.compile(r"^`{3,}.*?^`{3,}[ \t]*$", re.M | re.S)


@cache
def source(path):
    return FENCE.sub("", path.read_text(encoding="utf-8"))


@cache
def headings(path):
    ids = set()
    for label in re.findall(r"^#{1,6} +(.+)$", source(path), re.M):
        text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", label)
        base = re.sub(r"[^\w -]", "", text.lower().strip()).replace(" ", "-")
        anchor = base
        index = 0
        while anchor in ids:
            index += 1
            anchor = f"{base}-{index}"
        ids.add(anchor)
    return ids


def main():
    names = (
        subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
        .decode()
        .split("\0")
    )
    files = {ROOT / name for name in names if name}
    folders = {
        parent for p in files for parent in p.parents if parent.is_relative_to(ROOT)
    }
    docs = sorted(p for p in files if p.suffix.lower() == ".md")
    checked = 0
    errors = []
    images = set()
    for page in docs:
        if not page.is_file():
            errors.append(f"Missing {page.relative_to(ROOT)}")
            continue
        for match in LINK.finditer(source(page)):
            url = match[1] or match[2]
            parsed = urlsplit(url)
            if parsed.scheme or parsed.netloc:
                continue
            target = (
                (page.parent / unquote(parsed.path)).resolve() if parsed.path else page
            )
            checked += 1
            if target in folders and target.is_dir():
                continue
            if target not in files or not target.is_file():
                errors.append(
                    f"{page.relative_to(ROOT)} links to missing or untracked {url}"
                )
                continue
            if target.suffix.lower() == ".md" and parsed.fragment:
                if unquote(parsed.fragment) not in headings(target):
                    errors.append(
                        f"{page.relative_to(ROOT)} links to unknown heading {url}"
                    )
            if target.suffix.lower() in {".svg", ".png"}:
                images.add(target)
    for image in sorted(images):
        if image.suffix.lower() == ".png":
            with image.open("rb") as f:
                if f.read(8) != b"\x89PNG\r\n\x1a\n":
                    errors.append(f"Invalid PNG signature in {image.relative_to(ROOT)}")
        else:
            try:
                if ET.parse(image).getroot().tag != "{http://www.w3.org/2000/svg}svg":
                    errors.append(f"Invalid SVG root in {image.relative_to(ROOT)}")
            except ET.ParseError as exc:
                errors.append(f"Malformed {image.relative_to(ROOT)} ({exc})")
    print(
        f"{len(docs)} guides, {checked} local references, {len(images)} illustrations"
    )
    for error in errors:
        print(error, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
