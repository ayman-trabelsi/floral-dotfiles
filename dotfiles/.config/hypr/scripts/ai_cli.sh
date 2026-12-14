#!/usr/bin/env bash
# Opens an AI coding assistant in a terminal: Claude Code, Codex or Gemini CLI, on its cloud
# account or on the local llama.cpp server (llama-ctl.sh, port 8001).
#   ai_cli.sh                 pick one in the Floral picker (Super+A, or click the top bar's AI button)
#   ai_cli.sh TOOL [MODE]     TOOL: claude | codex | gemini; MODE: cloud (default) | local
#   ai_cli.sh --list          the choices this machine can open, one per line
#   ai_cli.sh --last          open the one you opened last (the top bar's right-click)
#   ai_cli.sh --toggle-local  start or stop the local model (the top bar's middle-click)
# Local mode starts the server first when it is off (you pick the model), and uses the model
# it runs. Gemini CLI only talks to Google's API, so it has no local mode.
set -uo pipefail

CONFIG="$HOME/.config"
LLAMA_CTL="$CONFIG/waybar/scripts/llama-ctl.sh"
LLAMA_ENV="$CONFIG/llama.env"
LLAMA_URL="http://127.0.0.1:8001"
MODEL_FILE="${LLAMA_MODEL_FILE:-/tmp/llama-server.model}"
TERMINAL="${FLORAL_TERMINAL:-kitty}"
LAST_FILE="${XDG_STATE_HOME:-$HOME/.local/state}/floral/ai-last"
NO_LOCAL="Build llama.cpp in ~/llama.cpp (or set LLAMA_SERVER_BIN in ~/.config/llama.env), then run: floral module enable local-ai"

say() {  # say TITLE BODY: a desktop popup, or stderr without one
    if command -v notify-send >/dev/null 2>&1; then
        notify-send -a "AI assistants" -i utilities-terminal "$1" "$2"
    else
        echo "$1: $2" >&2
    fi
}

title() {
    case $1 in claude) echo "Claude Code" ;; codex) echo "Codex" ;; gemini) echo "Gemini CLI" ;; esac
}

install_hint() {
    case $1 in
        claude) echo "npm install -g @anthropic-ai/claude-code" ;;
        codex) echo "npm install -g @openai/codex" ;;
        gemini) echo "npm install -g @google/gemini-cli" ;;
    esac
}

find_server() {  # prints the llama-server binary: LLAMA_SERVER_BIN in llama.env, ~/llama.cpp or PATH
    local bin
    # shellcheck source=/dev/null
    bin=$(set -a; . "$LLAMA_ENV" >/dev/null 2>&1; printf '%s' "${LLAMA_SERVER_BIN:-}")
    for bin in "$bin" "$HOME/llama.cpp/llama-server" "$HOME/llama.cpp/build/bin/llama-server" \
            "$(command -v llama-server 2>/dev/null)"; do
        [ -n "$bin" ] && [ -x "$bin" ] && { printf '%s\n' "$bin"; return 0; }
    done
    return 1
}

has_local() { [ -x "$LLAMA_CTL" ] && [ -f "$LLAMA_ENV" ] && find_server >/dev/null; }

choices() {  # ICON<Tab>LABEL lines for the picker: every installed assistant on your account,
    # then Claude Code and Codex on the local model (picking one without the local model set
    # up says how to add it). Gemini CLI only talks to Google, so it has no local entry.
    local tool
    for tool in claude codex gemini; do
        command -v "$tool" >/dev/null 2>&1 || continue
        printf 'utilities-terminal-symbolic\t%s\n' "$(title "$tool")"
    done
    for tool in claude codex; do
        command -v "$tool" >/dev/null 2>&1 || continue
        printf 'computer-symbolic\t%s (local model)\n' "$(title "$tool")"
    done
}

local_ready() { curl --silent --fail --max-time 2 "$LLAMA_URL/health" >/dev/null 2>&1; }

start_local() {  # makes sure the server answers; returns 1 when it can't
    has_local || { say "No local model" "$NO_LOCAL"; return 1; }
    local_ready && return 0
    "$LLAMA_CTL" start  # asks which model, then waits until it is ready
    local_ready || { say "Local model not running" "Start it from the AI button in the top bar."; return 1; }
}

open_terminal() {  # open_terminal TITLE COMMAND...
    local name=$1; shift
    cd "$HOME" || true
    case ${TERMINAL##*/} in
        kitty) exec "$TERMINAL" --class floral-ai --title "$name" "$@" ;;
        *) exec "$TERMINAL" -e "$@" ;;
    esac
}

run() {  # run TOOL MODE
    local tool=$1 mode=${2:-cloud}
    case $tool in claude|codex|gemini) ;; *) echo "unknown assistant: $tool" >&2; return 2 ;; esac
    case $mode in cloud|local) ;; *) echo "unknown mode: $mode (cloud or local)" >&2; return 2 ;; esac
    if ! command -v "$tool" >/dev/null 2>&1; then
        say "$(title "$tool") is not installed" "Install it with: $(install_hint "$tool")"
        return 1
    fi
    mkdir -p "${LAST_FILE%/*}" && printf '%s %s\n' "$tool" "$mode" > "$LAST_FILE"
    if [ "$mode" = cloud ]; then
        open_terminal "$(title "$tool")" "$tool"
    fi
    if [ "$tool" = gemini ]; then
        say "Gemini CLI has no local mode" "It only talks to Google's API; opening it on your account."
        open_terminal "Gemini CLI" gemini
    fi
    start_local || return 1
    local key model
    # shellcheck source=/dev/null
    key=$(set -a; . "$LLAMA_ENV" >/dev/null 2>&1; printf '%s' "${LLAMA_API_KEY:-}")
    model=$(cat "$MODEL_FILE" 2>/dev/null)
    model=${model:-Qwen3.5-4B}
    case $tool in
        claude)
            open_terminal "Claude Code · $model" env ANTHROPIC_BASE_URL="$LLAMA_URL" ANTHROPIC_API_KEY="$key" \
                ANTHROPIC_MODEL="$model" ANTHROPIC_DEFAULT_HAIKU_MODEL="$model" ANTHROPIC_SMALL_FAST_MODEL="$model" \
                CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 claude ;;
        codex)
            open_terminal "Codex · $model" env LLAMA_API_KEY="$key" codex \
                -c model_provider=floral-llama \
                -c "model_providers.floral-llama={ name = \"llama.cpp\", base_url = \"$LLAMA_URL/v1\", wire_api = \"responses\", env_key = \"LLAMA_API_KEY\" }" \
                -m "$model" ;;
    esac
}

pick() {
    local list choice
    list=$(choices)
    if [ -z "$list" ]; then
        say "No AI assistant installed" "Install Claude Code, Codex or Gemini CLI, e.g. $(install_hint claude)"
        return 1
    fi
    choice=$(printf '%s\n' "$list" | /usr/bin/python "$CONFIG/hypr/menu/menu.py" --pick --prompt "Open an AI assistant" 2>/dev/null) || return 0
    local tool mode=cloud
    case $choice in
        Claude*) tool=claude ;;
        Codex*) tool=codex ;;
        Gemini*) tool=gemini ;;
        *) return 0 ;;
    esac
    [[ $choice == *"(local model)" ]] && mode=local
    run "$tool" "$mode"
}

last() {
    local tool mode
    read -r tool mode < "$LAST_FILE" 2>/dev/null || { pick; return; }
    case $tool in claude|codex|gemini) run "$tool" "${mode:-cloud}" ;; *) pick ;; esac
}

toggle_local() {
    has_local || { say "No local model" "$NO_LOCAL"; return 1; }
    if local_ready; then "$LLAMA_CTL" stop; else "$LLAMA_CTL" start; fi
}

case "${1:-}" in
    "") pick ;;
    --last) last ;;
    --toggle-local) toggle_local ;;
    --list) choices | sed 's/^.*\t//' ;;
    -h|--help) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//' ;;
    *) run "$1" "${2:-cloud}" ;;
esac
