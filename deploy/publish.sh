#!/bin/sh
# Copy the page to the folder that the web server shows.
#
# systemd runs this as root after each session; it can also be run by hand.
# The page is copied only into a folder that was prepared for it, because the
# copy removes from that folder whatever the page does not hold:
#
#     mkdir -p DIR && touch DIR/.mostlyright-site
#
# and DIR is written into /etc/mostlyright/site.env as PUBLISH_TO=DIR.
set -eu

site=/var/lib/mostlyright/site
if [ -z "${PUBLISH_TO:-}" ] && [ -r /etc/mostlyright/site.env ]; then
    . /etc/mostlyright/site.env
fi
target=${PUBLISH_TO:-}

[ -n "$target" ] || exit 0
if [ ! -f "$target/.mostlyright-site" ]; then
    echo "publish: $target holds no file .mostlyright-site; nothing was copied" >&2
    exit 1
fi
if [ -L "$site" ] || [ ! -d "$site" ]; then
    echo "publish: $site is not a folder; nothing was copied" >&2
    exit 1
fi
# Files only (no links), owned by root, readable by the web server.
exec rsync -rt --delete --chmod=D755,F644 --exclude=/.mostlyright-site "$site/" "$target/"
