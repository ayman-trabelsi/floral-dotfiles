#!/usr/bin/env bash
# Run by `wl-paste --watch` (cliphist-text/-image units) for every clipboard change.
# wl-clipboard sets CLIPBOARD_STATE=sensitive when the source app marks the copy
# as secret (password managers do); those never reach the history file.
[[ ${CLIPBOARD_STATE:-} == sensitive ]] && exit 0
exec cliphist -max-items "${CLIPHIST_MAX_ITEMS:-250}" store
