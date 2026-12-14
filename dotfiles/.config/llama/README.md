# Local Qwen server configuration

`waybar/scripts/llama-ctl.sh` starts Qwen3.5 4B or 9B in a detached tmux session.
The controller requires `llama-server`, tmux, curl and notify-send. The Floral picker
(rofi or wofi without GTK) provides model selection; Docker and the existing `open-webui` container are
optional. Models and the llama.cpp executable are installed separately.

Expected paths:

- Server: `~/llama.cpp/llama-server`
- 4B model: `~/llm-storage/llm-models/huggingface/Qwen3.5-4B-GGUF/Qwen3.5-4B-UD-Q4_K_XL.gguf`
- 9B model: `~/llm-storage/llm-models/huggingface/Qwen3.5-9B-GGUF/Qwen3.5-9B-UD-Q4_K_XL.gguf`
- Chat template: `~/.config/llama/qwen35-claude.jinja` (included here)
- Private settings: `~/.config/llama.env` (ignored by Git)

`install.sh` creates the private settings file with a random `LLAMA_API_KEY` if
it is missing. Keep that file readable only by your user (`chmod 600`). The
controller sources it before applying defaults, so it can also set:

| Variable | Default |
| --- | --- |
| `LLAMA_4B_CTX` | `32768` tokens |
| `LLAMA_9B_CTX` | `16384` tokens |
| `LLAMA_THREADS` | `6` |
| `LLAMA_THREADS_BATCH` | Value of `LLAMA_THREADS` |
| `LLAMA_CACHE_K` / `LLAMA_CACHE_V` | `q8_0` |
| `LLAMA_START_TIMEOUT` | `180` seconds |

Choose values suitable for available RAM and VRAM. The server listens on
`127.0.0.1:8001`; it reads the API key from its environment rather than arguments.
The controller waits for `/health` to succeed before starting Open WebUI. If the
session exits or readiness times out, it cleans up the server and stops WebUI.
Logs live at `/tmp/llama-server.log`; the selected model is recorded temporarily
at `/tmp/llama-server.model`. Neither belongs in Git.

The Qwen-style Jinja template preserves late system messages sent by Claude
clients by combining all system text, in order, into one leading system block.
Other turns retain their order. It supports tool definitions, assistant tool
calls, tool responses, image/video markers and the thinking-mode prompt. System
messages containing images or videos are rejected.

The template is a modified copy of the Qwen3.5 chat template by the Qwen team, shared
under the Apache License 2.0 ([LICENSE.qwen-template](LICENSE.qwen-template)). The change
is the system-message merging described above.

`hypr/scripts/ai_cli.sh` (Super+A) opens Claude Code or Codex on this server in a
terminal, with the running model and the key from `llama.env`; `ai_cli.sh claude local`
and `ai_cli.sh codex local` do the same from a shell.

Commands:

```sh
~/.config/waybar/scripts/llama-ctl.sh start 4b
~/.config/waybar/scripts/llama-ctl.sh start 9b
~/.config/waybar/scripts/llama-ctl.sh status
~/.config/waybar/scripts/llama-ctl.sh stop
```

Check the script's syntax without loading a model:

```sh
bash -n ~/.config/waybar/scripts/llama-ctl.sh
```

These render checks do not exercise model inference or replace validation with
the installed llama.cpp template engine.
