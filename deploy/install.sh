#!/bin/sh
# Install or update Mostly Right on a Linux server that has systemd and Python 3.14 or newer.
#
# Run it as root from the folder that holds this script, the wheel of the
# package and requirements.txt (see deploy/README.md for how that folder is
# made).  It can be run again: it replaces the program and the unit files and
# keeps /etc/mostlyright and /var/lib/mostlyright as they are.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
prefix=/opt/mostlyright

[ "$(id -u)" -eq 0 ] || { echo "run this script as root" >&2; exit 1; }
ls "$here"/mostlyright-*.whl >/dev/null 2>&1 || { echo "no wheel beside this script" >&2; exit 1; }
python=$prefix/venv/bin/python; [ -x "$python" ] || python=python3
"$python" -c 'import sys; sys.exit(sys.version_info < (3, 14))' || {
    echo "Python 3.14 or newer is needed, and $python is $("$python" --version 2>&1)" >&2; exit 1; }

echo "1/4 Python environment in $prefix/venv"
mkdir -p "$prefix"
[ -x "$prefix/venv/bin/python" ] || python3 -m venv "$prefix/venv"
"$prefix/venv/bin/python" -m pip install --quiet --disable-pip-version-check \
    --require-hashes --only-binary :all: -r "$here/requirements.txt"
"$prefix/venv/bin/python" -m pip install --quiet --disable-pip-version-check \
    --no-deps --force-reinstall "$here"/mostlyright-*.whl
install -m 644 "$here/README.md" "$prefix/README.md"
install -m 755 "$here/publish.sh" "$prefix/publish.sh"

echo "2/4 Settings in /etc/mostlyright (existing files are kept)"
install -d -m 755 /etc/mostlyright
[ -e /etc/mostlyright/models.toml ] || install -m 644 "$here/models.toml" /etc/mostlyright/models.toml
[ -e /etc/mostlyright/keys.env ] || install -m 600 "$here/keys.env.example" /etc/mostlyright/keys.env
[ -e /etc/mostlyright/site.env ] || printf '%s\n' \
    '# The folder that the web server shows; the page is copied there after each session.' \
    '# Prepare the folder once:  mkdir -p DIR && touch DIR/.mostlyright-site' \
    '# Leave PUBLISH_TO empty to copy nothing.' 'PUBLISH_TO=' > /etc/mostlyright/site.env
chmod 600 /etc/mostlyright/keys.env

echo "3/4 Units for systemd"
install -m 644 "$here/mostlyright-run.service" "$here/mostlyright-run.timer" \
    "$here/mostlyright-page.service" "$here/mostlyright-page.timer" \
    "$here/mostlyright-visits.service" "$here/mostlyright-visits.timer" /etc/systemd/system/
systemctl daemon-reload

echo "4/4 Check: the program starts and reads the file of models"
"$prefix/venv/bin/mostlyright" run --models /etc/mostlyright/models.toml \
    --logs /nonexistent/logs --state /nonexistent/state --dry-run

cat <<'NEXT'

Installed.  Next steps, each of them yours to take:
  systemctl start mostlyright-run           # one session now (writes the page)
  systemctl enable --now mostlyright-run.timer   # five sessions a day
  systemctl enable --now mostlyright-page.timer  # a new question of the day at 00:05 UTC
  journalctl -u mostlyright-run -n 30       # what the last session did
NEXT
