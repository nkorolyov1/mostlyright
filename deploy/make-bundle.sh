#!/bin/sh
# Make the folder that is copied to a server: the wheel of the package, the
# exact versions of everything it needs (with their hashes, from uv.lock) and
# the files of this folder.  Run it from anywhere inside the repository.
set -eu

root=$(cd "$(dirname "$0")/.." && pwd)
out="$root/dist/mostlyright-server"

rm -rf "$out"
mkdir -p "$out"
cd "$root"
uv build --wheel --out-dir "$out" >/dev/null
uv export --frozen --no-emit-project --extra providers --format requirements-txt \
    --output-file "$out/requirements.txt" >/dev/null
cp deploy/install.sh deploy/publish.sh deploy/models.toml deploy/keys.env.example \
    deploy/mostlyright-run.service deploy/mostlyright-run.timer \
    deploy/mostlyright-page.service deploy/mostlyright-page.timer \
    deploy/mostlyright-visits.service deploy/mostlyright-visits.timer \
    deploy/Caddyfile.example deploy/README.md "$out/"
cp examples/question-file.toml "$out/"   # an example for a teacher's own questions
echo "Bundle written to $out:"
ls "$out"
