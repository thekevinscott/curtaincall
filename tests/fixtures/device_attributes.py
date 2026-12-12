"""Query primary device attributes (DA1) and report whether the terminal answered."""

import os
import select
import sys
import termios
import tty

fd = sys.stdin.fileno()
saved = termios.tcgetattr(fd)
tty.setraw(fd)
try:
    os.write(sys.stdout.fileno(), b"\x1b[c")
    ready, _, _ = select.select([fd], [], [], 2)
    reply = os.read(fd, 64) if ready else b""
finally:
    termios.tcsetattr(fd, termios.TCSADRAIN, saved)
print("DA1 answered" if reply.startswith(b"\x1b[?") else "DA1 unanswered", flush=True)
