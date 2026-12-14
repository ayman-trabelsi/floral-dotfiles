#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════
# llama-ctl.sh — Controller & Waybar status provider for Llama Server
# Supports: Qwen 3.5 4B (fast, 100% GPU), Qwen 3.5 9B (smart, hybrid)
# ═══════════════════════════════════════════════════════════════════

USER_HOME="${HOME:?HOME must be set}"
[ -f "$USER_HOME/.config/llama.env" ] && . "$USER_HOME/.config/llama.env"
# LLAMA_SERVER_BIN in llama.env wins, then ~/llama.cpp (plain or CMake build), then PATH.
SERVER_BIN="${LLAMA_SERVER_BIN:-}"
for candidate in "$SERVER_BIN" "$USER_HOME/llama.cpp/llama-server" "$USER_HOME/llama.cpp/build/bin/llama-server" \
        "$(command -v llama-server 2>/dev/null)"; do
    if [ -n "$candidate" ] && [ -x "$candidate" ]; then SERVER_BIN=$candidate; break; fi
done
: "${SERVER_BIN:=$USER_HOME/llama.cpp/llama-server}"
AI_CLI="$USER_HOME/.config/hypr/scripts/ai_cli.sh"
# Optional feature: without llama.cpp the Waybar module stays hidden (empty output).
if [ ! -x "$SERVER_BIN" ]; then
    [ "${1:-status}" = status ] && exit 0
    echo "llama-server not found at $SERVER_BIN" >&2; exit 1
fi
: "${LLAMA_API_KEY:?set LLAMA_API_KEY in ~/.config/llama.env}"

# Context and CPU settings can be overridden in llama.env for this machine.
MODEL_4B_PATH="$USER_HOME/llm-storage/llm-models/huggingface/Qwen3.5-4B-GGUF/Qwen3.5-4B-UD-Q4_K_XL.gguf"
MODEL_4B_ALIAS="Qwen3.5-4B"
MODEL_4B_CTX=${LLAMA_4B_CTX:-32768}

MODEL_9B_PATH="$USER_HOME/llm-storage/llm-models/huggingface/Qwen3.5-9B-GGUF/Qwen3.5-9B-UD-Q4_K_XL.gguf"
MODEL_9B_ALIAS="Qwen3.5-9B"
MODEL_9B_CTX=${LLAMA_9B_CTX:-16384}

# Preserve Claude clients' late system instructions in a single leading block.
QWEN_TEMPLATE="$USER_HOME/.config/llama/qwen35-claude.jinja"
LOG_FILE="/tmp/llama-server.log"
STATE_FILE="/tmp/llama-server.model"
HOST="127.0.0.1"
PORT=8001
TMUX_SESSION="llama"
WEBUI_CONTAINER="open-webui"   # Docker container; follows the model so it doesn't hold RAM while idle

webui() {  # webui start|stop — no-op if docker or the container is absent
    command -v docker >/dev/null 2>&1 || return 0
    docker inspect "$WEBUI_CONTAINER" >/dev/null 2>&1 || return 0
    docker "$1" "$WEBUI_CONTAINER" >/dev/null 2>&1 &
}

# A bar on the left or right edge is a narrow column: keep labels short there.
side_bar() {
    grep -Eqs '"edge": *"(left|right)"' "${XDG_CONFIG_HOME:-$HOME/.config}/hypr/settings/bar.json"
}

is_running() {
    pgrep -x "llama-server" >/dev/null 2>&1
}

get_current_model() {
    if ! is_running; then
        echo "None"
        return
    fi

    if [[ -f "$STATE_FILE" ]]; then
        local st
        st=$(<"$STATE_FILE")
        if [[ -n "$st" ]]; then
            echo "$st"
            return
        fi
    fi

    local cmd
    cmd=$(pgrep -a -x "llama-server" 2>/dev/null)
    if [[ "$cmd" =~ Qwen3\.5-9B ]]; then
        echo "Qwen3.5-9B"
    elif [[ "$cmd" =~ Qwen3\.5-4B ]]; then
        echo "Qwen3.5-4B"
    else
        echo "Local-LLM"
    fi
}

get_ram() {
    local rss_sum
    rss_sum=$(ps -C llama-server -o rss= 2>/dev/null | awk '{
        for (i=1; i<=NF; i++) {
            if ($i ~ /^[0-9]+$/) sum += $i
        }
    } END { print sum + 0 }')

    if [[ -z "$rss_sum" || "$rss_sum" -eq 0 ]]; then
        echo "0M"
        return
    fi

    awk -v sum="$rss_sum" 'BEGIN {
        if (sum >= 1048576) {
            printf "%.1fG", sum / 1048576
        } else if (sum > 0) {
            printf "%dM", sum / 1024
        } else {
            printf "0M"
        }
    }'
}

get_cpu() {
    local cpu
    cpu=$(ps -C llama-server -o %cpu= 2>/dev/null | awk '{sum+=$1} END {printf "%.0f%%", sum}')
    if [[ -n "$cpu" ]]; then
        echo "$cpu"
    else
        echo "0%"
    fi
}

refresh_waybar() {
    pkill -RTMIN+8 waybar 2>/dev/null || true
}

# pick PROMPT LINES: the Floral picker (hypr/menu/menu.py --pick), or rofi / wofi without it.
pick() {
    local picker="$USER_HOME/.config/hypr/menu/menu.py"
    if [ -f "$picker" ] && /usr/bin/python -c 'import gi; gi.require_version("Gtk", "3.0")' 2>/dev/null; then
        printf '%b\n' "$2" | /usr/bin/python "$picker" --pick --prompt "$1" 2>/dev/null  # Esc prints nothing
    elif command -v rofi >/dev/null 2>&1; then
        printf '%b\n' "$2" | sed 's/^.*\t//' | rofi -dmenu -i -p "󱙺 $1" 2>/dev/null
    elif command -v wofi >/dev/null 2>&1; then
        printf '%b\n' "$2" | sed 's/^.*\t//' | wofi --dmenu --prompt "$1" 2>/dev/null
    fi
}

choose_model() {
    local options="utilities-system-monitor-symbolic\tQwen 3.5 4B (Fast • $MODEL_4B_CTX ctx)\napplications-science-symbolic\tQwen 3.5 9B (Smart • $MODEL_9B_CTX ctx • Hybrid)"
    local choice
    choice=$(pick "Start which model?" "$options")

    case "$choice" in
        *"4B"*) echo "4b" ;;
        *"9B"*) echo "9b" ;;
        *) echo "" ;;
    esac
}

wait_for_server() {
    local deadline=$((SECONDS + ${LLAMA_START_TIMEOUT:-180}))
    while (( SECONDS < deadline )); do
        tmux has-session -t "$TMUX_SESSION" 2>/dev/null || return 1
        curl --silent --fail --max-time 2 "http://$HOST:$PORT/health" >/dev/null && return 0
        sleep 1
    done
    return 1
}

start_server() {
    local target_model="$1"

    if is_running; then
        local current
        current=$(get_current_model)
        notify-send -u low -a "Llama Server" "Llama Server" "Already running ($current on port $PORT)"
        return
    fi

    if [[ -z "$target_model" ]]; then
        target_model=$(choose_model)
        if [[ -z "$target_model" ]]; then
            # User dismissed the menu — do nothing, don't stop anything
            return
        fi
    fi

    local model_path=""
    local alias=""
    local ctx_size=32768
    local cache_k=${LLAMA_CACHE_K:-"q8_0"}
    local cache_v=${LLAMA_CACHE_V:-"q8_0"}

    case "$target_model" in
        4b|4B|*4B*|*4b*)
            model_path="$MODEL_4B_PATH"
            alias="$MODEL_4B_ALIAS"
            ctx_size="$MODEL_4B_CTX"
            ;;
        9b|9B|*9B*|*9b*)
            model_path="$MODEL_9B_PATH"
            alias="$MODEL_9B_ALIAS"
            ctx_size="$MODEL_9B_CTX"
            ;;
        *)
            notify-send -u low -a "Llama Server" "Llama Server" "Invalid model: $target_model"
            return
            ;;
    esac

    if [[ ! -x "$SERVER_BIN" ]]; then
        notify-send -u critical -a "Llama Server" "Server Binary Missing" "llama-server executable not found:\n$SERVER_BIN"
        return
    fi

    if [[ ! -f "$model_path" ]]; then
        notify-send -u critical -a "Llama Server" "Model Not Found" "File not found or still downloading:\n$model_path"
        return
    fi

    if [[ ! -f "$QWEN_TEMPLATE" ]]; then
        notify-send -u critical -a "Llama Server" "Template missing" "$QWEN_TEMPLATE"
        return 1
    fi

    # Kill any stale session or processes
    tmux kill-session -t "$TMUX_SESSION" 2>/dev/null || true
    pkill -x "llama-server" 2>/dev/null || true

    # Record the selected model while it loads.
    echo "$alias" > "$STATE_FILE"

    # Start in tmux, in its own scope so restarting waybar (theme-switch) doesn't kill it
    systemd-run --user --scope --quiet -- tmux new-session -d -s "$TMUX_SESSION" -c "$USER_HOME" \
        "bash -o pipefail -c 'set -a; . $USER_HOME/.config/llama.env; set +a; $SERVER_BIN \
            --model $model_path \
            --alias $alias \
            --chat-template-file $QWEN_TEMPLATE \
            --temp 0.6 --top-p 0.95 --top-k 20 --min-p 0.00 \
            --host $HOST --port $PORT --kv-unified --parallel 1 \
            --threads ${LLAMA_THREADS:-6} --threads-batch ${LLAMA_THREADS_BATCH:-${LLAMA_THREADS:-6}} \
            --cache-type-k $cache_k --cache-type-v $cache_v \
            --flash-attn on --fit on --ctx-size $ctx_size \
            2>&1 | tee $LOG_FILE'" || {
        stop_server
        notify-send -u critical -a "Llama Server" "Startup failed" "Could not launch the model session."
        return 1
    }

    notify-send -u normal -a "Llama Server" "Llama Server" "🚀 Starting $alias (port $PORT)..."
    if ! wait_for_server; then
        stop_server
        notify-send -u critical -a "Llama Server" "Model failed to become ready" "See $LOG_FILE for details."
        return 1
    fi
    webui start
    notify-send -u normal -a "Llama Server" "Model ready" "$alias is ready on port $PORT."
    refresh_waybar
}

stop_server() {
    if ! is_running; then
        # Already stopped — clean up state and exit without redundant notification
        rm -f "$STATE_FILE"
        tmux kill-session -t "$TMUX_SESSION" 2>/dev/null || true
        [[ "$1" == keep-webui ]] || webui stop
        refresh_waybar
        return
    fi

    local running_model
    running_model=$(get_current_model)

    # Signal stop to processes
    tmux kill-session -t "$TMUX_SESSION" 2>/dev/null || true
    pkill -x "llama-server" 2>/dev/null || true

    # Wait gracefully for teardown before clearing state
    local retries=10
    while pgrep -x "llama-server" >/dev/null 2>&1 && [[ $retries -gt 0 ]]; do
        sleep 0.1
        ((retries--))
    done

    # If still active, force kill
    if pgrep -x "llama-server" >/dev/null 2>&1; then
        pkill -9 -x "llama-server" 2>/dev/null || true
    fi

    rm -f "$STATE_FILE"
    [[ "$1" == keep-webui ]] || webui stop
    notify-send -u normal -a "Llama Server" "Llama Server" "🛑 Server stopped ($running_model) — RAM released!"
    sleep 0.2
    refresh_waybar
}

toggle() {
    if is_running; then
        stop_server
    else
        start_server
    fi
}

menu() {
    if is_running; then
        local cur_model
        cur_model=$(get_current_model)
        local options="utilities-terminal-symbolic\tClaude Code on this model\nutilities-terminal-symbolic\tCodex on this model\nmedia-playback-stop-symbolic\tStop Server ($cur_model)\nview-refresh-symbolic\tSwitch to Qwen 3.5 4B\nview-refresh-symbolic\tSwitch to Qwen 3.5 9B\ntext-x-generic-symbolic\tView Live Logs"
        local choice
        choice=$(pick "Llama server" "$options")

        case "$choice" in
            "Claude Code on this model")
                "$AI_CLI" claude local &
                ;;
            "Codex on this model")
                "$AI_CLI" codex local &
                ;;
            *"Stop"*)
                stop_server
                ;;
            *"Qwen 3.5 4B"*)
                stop_server keep-webui
                sleep 0.4
                start_server "4b"
                ;;
            *"Qwen 3.5 9B"*)
                stop_server keep-webui
                sleep 0.4
                start_server "9b"
                ;;
            *"Logs"*)
                view_logs
                ;;
        esac
    else
        start_server
    fi
}

view_logs() {
    if tmux has-session -t "$TMUX_SESSION" 2>/dev/null; then
        kitty --title "Llama Server Logs" -e tmux attach-session -t "$TMUX_SESSION" &
    elif [[ -f "$LOG_FILE" ]]; then
        kitty --title "Llama Server Logs" -e tail -n 100 -f "$LOG_FILE" &
    else
        notify-send -u low -a "Llama Server" "Llama Server" "No active logs found."
    fi
}

status_json() {
    if is_running; then
        local ram
        ram=$(get_ram)
        local cpu
        cpu=$(get_cpu)
        local cur_model
        cur_model=$(get_current_model)
        local tag="LLM"
        if [[ "$cur_model" =~ 9B|9b ]]; then
            tag="9B"
        elif [[ "$cur_model" =~ 4B|4b ]]; then
            tag="4B"
        fi
        [[ -z "$ram" ]] && ram="Active"
        local label="󱙺 ${cur_model:-$tag} · $ram"
        side_bar && label="󱙺"

        cat <<EOF
{"text":"$label","tooltip":"󱙺 Llama Server: RUNNING\n• Model: $cur_model (port $PORT)\n• RAM: $ram | CPU: $cpu\n• Session: tmux '$TMUX_SESSION'\n\n󰍽 Left-Click: STOP &amp; FREE RAM\n󰍽 Middle-Click: Switch Model\n󰍽 Right-Click: View Live Logs","class":"running"}
EOF
    else
        cat <<EOF
{"text":"󰚩","tooltip":"󰚩 Llama Server: STOPPED\n\n󰍽 Left-Click: Choose Model &amp; Start\n󰍽 Right-Click: View Last Log","class":"stopped"}
EOF
    fi
}

case "${1}" in
    toggle)
        toggle
        ;;
    start)
        start_server "${2}"
        ;;
    stop)
        stop_server
        ;;
    menu)
        menu
        ;;
    logs)
        view_logs
        ;;
    status|*)
        status_json
        ;;
esac
