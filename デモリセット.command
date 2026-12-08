#!/bin/zsh
cd "${0:A:h}" || exit 1
for demo_python in python3.12 "$HOME/.pyenv/shims/python3.12" /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12; do
  if command -v "$demo_python" >/dev/null 2>&1; then
    exec "$demo_python" scripts/reset_game_demo.py
  fi
done
print -u2 "Python 3.12が見つかりません。"
exit 1
