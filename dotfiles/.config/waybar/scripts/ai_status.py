#!/usr/bin/env python3
"""Waybar: the AI assistants island (custom/ai).

A sparkle that opens the Super+A picker. While Claude Code, Codex or Gemini CLI runs,
its name slides out beside the sparkle; while it is working (using the CPU) the
sparkle breathes; a chip shows when the local model answers on port 8001. With no
assistant installed and no local model the island hides.

    ai_status.py           print one JSON line every 2 seconds when something changed
    ai_status.py --once    print the current state once
"""
import json
import os
from pathlib import Path
import shutil
import socket
import sys
import time

TOOLS = (('claude', 'Claude Code', 'Claude'), ('codex', 'Codex', 'Codex'), ('gemini', 'Gemini CLI', 'Gemini'))
SPARKLE = '\U000f0674'  # nf-md-creation
CHIP = '\U000f061a'  # nf-md-chip
LOCAL = ('127.0.0.1', 8001)
MODEL_FILE = Path(os.environ.get('LLAMA_MODEL_FILE', '/tmp/llama-server.model'))
BUSY_SHARE = 0.08  # of one core, between two looks: the assistant is thinking or running a tool
TICK = 2.0
HINT = ('\n\n<span size="small" alpha="70%">Click: open an assistant · Right-click: the last one'
        ' · Middle-click: local model on/off</span>')


def running(proc=Path('/proc')):
    """{tool: [pid, …]} for the assistants running as this user."""
    found = {}
    uid = os.getuid()
    names = {tool for tool, _, _ in TOOLS}
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if entry.stat().st_uid != uid:
                continue
            argv = (entry / 'cmdline').read_bytes().split(b'\0')
        except OSError:
            continue
        # A native binary (claude) or a node script (node …/bin/codex), in a terminal:
        # a desktop app of the same name has no terminal.
        for word in argv[:2]:
            name = os.path.basename(word.decode(errors='replace'))
            if name in names:
                if in_terminal(entry):
                    found.setdefault(name, []).append(int(entry.name))
                break
    return found


def in_terminal(entry):
    try:
        return int((entry / 'stat').read_text().rsplit(')', 1)[1].split()[4]) != 0  # tty_nr
    except (OSError, IndexError, ValueError):
        return False


def cpu_ticks(pid, proc=Path('/proc')):
    try:
        fields = (proc / str(pid) / 'stat').read_text().rsplit(')', 1)[1].split()
        return int(fields[11]) + int(fields[12])  # utime + stime
    except (OSError, IndexError, ValueError):
        return 0


def local_model():
    """The local model's name when the server answers, else None."""
    try:
        with socket.create_connection(LOCAL, timeout=0.3):
            pass
    except OSError:
        return None
    try:
        return MODEL_FILE.read_text().strip() or 'local model'
    except OSError:
        return 'local model'


def state(found, busy, model, installed):
    """The Waybar JSON for one look."""
    if not installed and not found and not model:
        return {'text': '', 'class': 'hidden'}
    classes = []
    lines = ['<b>AI assistants</b>']
    for tool, title, _ in TOOLS:
        if tool in found:
            detail = 'working' if tool in busy else 'running'
        else:
            detail = 'ready' if tool in installed else 'not installed'
        lines.append(f'{title} · {detail}')
    lines.append(f'Local model · {model}' if model else 'Local model · off')
    text = SPARKLE
    names = [short for tool, _, short in TOOLS if tool in found]
    if names:
        text += ' ' + names[0] + (f' +{len(names) - 1}' if len(names) > 1 else '')
        classes.append('busy' if busy else 'running')
    else:
        classes.append('idle')
    if model:
        text += f' <span alpha="80%">{CHIP}</span>'
        classes.append('local')
    return {'text': text, 'tooltip': '\n'.join(lines) + HINT, 'class': classes,
            'alt': classes[0]}


def look(previous_ticks, interval):
    found = running()
    installed = {tool for tool, _, _ in TOOLS if shutil.which(tool)}
    ticks, busy = {}, set()
    hz = os.sysconf('SC_CLK_TCK') if hasattr(os, 'sysconf') else 100
    for tool, pids in found.items():
        total = sum(cpu_ticks(pid) for pid in pids)
        ticks[tool] = total
        if tool in previous_ticks and interval and (total - previous_ticks[tool]) / hz / interval > BUSY_SHARE:
            busy.add(tool)
    return state(found, busy, local_model(), installed), ticks


def main(argv):
    if '--once' in argv:
        print(json.dumps(look({}, 0)[0], ensure_ascii=False), flush=True)
        return 0
    last, ticks, then = None, {}, time.monotonic()
    while True:
        now = time.monotonic()
        current, ticks = look(ticks, now - then)
        then = now
        line = json.dumps(current, ensure_ascii=False)
        if line != last:
            print(line, flush=True)
            last = line
        time.sleep(TICK)


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (BrokenPipeError, KeyboardInterrupt):
        sys.exit(0)
