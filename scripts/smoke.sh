#!/usr/bin/env bash
# Installs the wheel built into dist/ into a fresh virtual environment and imports it from outside
# the source tree. The tests run against src/, so nothing else finds a module, the type marker or a
# licence file the wheel leaves out.
#
# Build first (python -m build). PYTHON names the interpreter the environment is made with.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

shopt -s nullglob
wheels=("$ROOT"/dist/ltr8_http-*.whl)
if [ "${#wheels[@]}" -ne 1 ]; then
  echo "smoke: expected one wheel in dist/, found ${#wheels[@]}; build first" >&2
  exit 1
fi

"$PYTHON" -m venv "$WORK/venv"
VENV_PYTHON="$WORK/venv/bin/python"

packages() {
  "$VENV_PYTHON" -m pip list --format=freeze --disable-pip-version-check
}

echo "==> one dependency, ltr8-unicode-units, which has none"
before="$(packages)"
# The wheel's dependency is fetched from the index, and nothing else may come with it.
"$VENV_PYTHON" -m pip install --quiet --disable-pip-version-check "${wheels[0]}"
added="$(comm -13 <(printf '%s\n' "$before" | sort) <(packages | sort) | cut -d= -f1 | sort)"
if [ "$added" != "$(printf 'ltr8-http\nltr8-unicode-units')" ]; then
  echo "smoke: the wheel installed more than itself and ltr8-unicode-units" >&2
  printf '%s\n' "$added" >&2
  exit 1
fi

cat > "$WORK/check.py" <<'PY'
import pathlib
import sys

import ltr8.http
from ltr8.http import MediaTypeFormat, MediaTypeSyntaxError

installed = pathlib.Path(ltr8.http.__file__).resolve()
if not installed.is_relative_to(pathlib.Path(sys.prefix).resolve()):
    sys.exit(f"imported from {installed}, not from the environment")

STANDARD = MediaTypeFormat.STANDARD
media_type = STANDARD.read('Text/HTML; Charset="UTF-8"')
if (media_type.type, media_type.subtype, dict(media_type.parameters)) != (
    "text",
    "html",
    {"charset": "utf-8"},
):
    sys.exit(f"wrong parts {media_type!r}")
if STANDARD.write(media_type) != "text/html;charset=utf-8":
    sys.exit(f"wrong text {str(media_type)!r}")
if MediaTypeFormat(max_length=3).is_valid("a/b;c=d"):
    sys.exit("a text past max_length was read")
try:
    STANDARD.read("text/plain;a=1;A=2")
except MediaTypeSyntaxError as error:
    if (error.reason, error.index) != ("DUPLICATE_PARAMETER", 15):
        sys.exit(f"refused for {error.reason} at {error.index}")
else:
    sys.exit("a repeated parameter was not refused")
PY

cat > "$WORK/package.py" <<'PY'
import importlib.metadata
import pathlib
import sys

import ltr8.http

if not (pathlib.Path(ltr8.http.__file__).parent / "py.typed").is_file():
    sys.exit("no py.typed")

distribution = importlib.metadata.distribution("ltr8-http")
licence_files = distribution.metadata.get_all("License-File") or []
for name in ("LICENSE", "NOTICE"):
    if name not in licence_files:
        sys.exit(f"the metadata names no {name}: {licence_files}")
    if not distribution.read_text(f"licenses/{name}"):
        sys.exit(f"the distribution carries no {name}")
# ltr8 is shared with the other libraries of the family. A file of its own there, ltr8/__init__.py
# above all, would hide ltr8.uuid and the rest.
stray = [
    str(file)
    for file in distribution.files or sys.exit("the distribution lists no files")
    if file.parts[:2] != ("ltr8", "http") and not file.parts[0].endswith(".dist-info")
]
if stray:
    sys.exit(f"the wheel holds files outside ltr8/http: {stray}")
if distribution.metadata["License-Expression"] != "Apache-2.0":
    sys.exit(f"licence {distribution.metadata['License-Expression']}")
PY

# Isolated, and from a directory that is not the checkout, so only the environment is importable.
echo "==> imports from outside the source tree, reads and refuses"
(cd "$WORK" && "$VENV_PYTHON" -I check.py)

echo "==> carries its type marker, licence and notice, and nothing outside ltr8/http"
(cd "$WORK" && "$VENV_PYTHON" -I package.py)

echo "smoke: OK"
