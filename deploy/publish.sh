#!/bin/sh
# Copy the page to the folder that the web server shows.
#
# systemd runs this as root after each session; it can also be run by hand.
# The page is copied only into a folder that was prepared for it, because the
# copy removes from that folder whatever the page does not hold:
#
#     mkdir -p DIR && touch DIR/.knownanswer-site
#
# and DIR is written into /etc/knownanswer/site.env as PUBLISH_TO=DIR.
set -eu

site=/var/lib/knownanswer/site
if [ -z "${PUBLISH_TO:-}" ] && [ -r /etc/knownanswer/site.env ]; then
    . /etc/knownanswer/site.env
fi
target=${PUBLISH_TO:-}

[ -n "$target" ] || exit 0
if [ ! -f "$target/.knownanswer-site" ]; then
    echo "publish: $target holds no file .knownanswer-site; nothing was copied" >&2
    exit 1
fi
if [ -L "$site" ] || [ ! -d "$site" ]; then
    echo "publish: $site is not a folder; nothing was copied" >&2
    exit 1
fi
# Files only (no links), owned by root, readable by the web server.
exec rsync -rt --delete --chmod=D755,F644 --exclude=/.knownanswer-site "$site/" "$target/"
