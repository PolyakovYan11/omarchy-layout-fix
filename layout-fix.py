#!/usr/bin/env python3
"""Convert the current field between the standard US and Russian layouts."""
import fcntl
import json
import os
import subprocess
import sys
import time
import uuid

EN = "`qwertyuiop[]asdfghjkl;'zxcvbnm,./~QWERTYUIOP{}ASDFGHJKL:\"ZXCVBNM<>?@#$^&"
RU = "ёйцукенгшщзхъфывапролджэячсмитьбю.ЁЙЦУКЕНГШЩЗХЪФЫВАПРОЛДЖЭЯЧСМИТЬБЮ,\"№;:?"

def convert(value):
    latin = sum('a' <= c.lower() <= 'z' for c in value)
    cyrillic = sum('а' <= c.lower() <= 'я' or c.lower() == 'ё' for c in value)
    if not latin and not cyrillic:
        return None
    if latin and cyrillic:
        return None
    return value.translate(str.maketrans(EN, RU) if latin else str.maketrans(RU, EN))

def run(args, data=None, check=True):
    return subprocess.run(args, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=3, check=check)

def notice(message):
    subprocess.run(['notify-send', 'Исправление раскладки', message], stderr=subprocess.DEVNULL, check=False)

def main():
    lock = open(os.path.join(os.environ.get('XDG_RUNTIME_DIR', '/tmp'), 'omarchy-layout-fix.lock'), 'w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return
    try:
        window = json.loads(run(['hyprctl', '-j', 'activewindow']).stdout)
        window_class = (window.get('class') or '').lower()
    except (ValueError, KeyError):
        notice('Не удалось определить текущее окно. Текст не изменён.')
        return
    terminal_classes = ('org.omarchy.agent', 'foot', 'kitty', 'alacritty', 'ghostty', 'wezterm', 'org.gnome.terminal', 'com.mitchellh.ghostty', 'org.kde.konsole')
    if window_class in terminal_classes or 'terminal' in window_class:
        notice('В терминале автоматическое исправление недоступно; текст не изменён.')
        return
    types = run(['wl-paste', '--list-types'], check=False).stdout.decode(errors='replace').splitlines()
    if types and not any(t.startswith('text/plain') or t in ('UTF8_STRING', 'TEXT', 'STRING') for t in types):
        notice('Буфер обмена содержит нетекстовые данные. Скопируйте текст и повторите.')
        return
    original = run(['wl-paste', '--no-newline'], check=False).stdout if types else None
    marker = ('layout-fix-' + uuid.uuid4().hex).encode()
    try:
        run(['wl-copy', '--type', 'text/plain;charset=utf-8'], marker)
        # Let the user release the shortcut modifiers before sending Ctrl+A/C.
        time.sleep(1.5)
        run(['wtype', '-M', 'ctrl', '-k', 'a', '-k', 'c', '-m', 'ctrl'])
        copied = marker
        for _ in range(25):
            time.sleep(0.04)
            copied = run(['wl-paste', '--no-newline'], check=False).stdout
            if copied != marker:
                break
        if copied == marker:
            notice('Не удалось скопировать текст из текущего поля.')
            return
        value = copied.decode('utf-8')
        corrected = convert(value)
        if corrected is None:
            notice('Нужен текст только на английском или только на русском.')
            return
        run(['wl-copy', '--type', 'text/plain;charset=utf-8'], corrected.encode())
        run(['wtype', '-M', 'ctrl', '-k', 'v', '-m', 'ctrl'])
        time.sleep(0.5)
    finally:
        current = run(['wl-paste', '--no-newline'], check=False).stdout
        if current == marker or ('copied' in locals() and (current == copied or ('corrected' in locals() and corrected is not None and current == corrected.encode()))):
            if original is None:
                run(['wl-copy', '--clear'], check=False)
            else:
                run(['wl-copy', '--type', 'text/plain;charset=utf-8'], original, check=False)

if __name__ == '__main__':
    try:
        main()
    except (OSError, UnicodeError, subprocess.SubprocessError):
        notice('Не удалось исправить раскладку.')
        sys.exit(1)
