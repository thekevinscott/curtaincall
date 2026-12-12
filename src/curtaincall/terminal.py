"""Terminal session management with PTY and VT100 emulation."""

from __future__ import annotations

import os
import re
import select
import shlex
import threading
import time
from typing import TYPE_CHECKING

import pexpect
import pyte

from curtaincall import ansi
from curtaincall.locator import Locator
from curtaincall.snapshot import render_snapshot
from curtaincall.types import CursorPosition

if TYPE_CHECKING:
    pass


class Terminal:
    """A terminal session backed by a real PTY and VT100 emulator.

    Spawns the given command in a pseudo-terminal, reads its output in a
    background thread, and feeds it through pyte for accurate screen state.

    Uses pyte.HistoryScreen for scrollback buffer support so that content
    scrolled off the visible viewport is still searchable by locators.
    """

    def __init__(
        self,
        command: str,
        *,
        rows: int = 30,
        cols: int = 80,
        env: dict[str, str] | None = None,
        inherit_env: bool = True,
        history: int = 1000,
        suppress_stderr: bool = False,
        cwd: str | os.PathLike[str] | None = None,
    ) -> None:
        if suppress_stderr:
            self._command = f"bash -c {shlex.quote(command + ' 2>/dev/null')}"
        else:
            self._command = command
        self._rows = rows
        self._cols = cols
        self._env = env
        self._cwd = cwd
        self._inherit_env = inherit_env

        self._screen: pyte.HistoryScreen = pyte.HistoryScreen(
            cols,
            rows,
            history=history,
        )
        self._screen.write_process_input = self._reply
        self._stream = pyte.ByteStream(self._screen)
        self._child: pexpect.spawn | None = None
        self._reader_thread: threading.Thread | None = None
        self._lock = threading.RLock()
        # pexpect's isalive() calls waitpid() and is not thread-safe; the reader
        # thread reaches it through read_nonblocking().
        self._reap_lock = threading.Lock()
        self._running = False

    def start(self) -> None:
        """Spawn the child process and start reading its output."""
        spawn_env = os.environ.copy() if self._inherit_env else {}
        spawn_env["TERM"] = "xterm-256color"
        spawn_env["COLUMNS"] = str(self._cols)
        spawn_env["LINES"] = str(self._rows)
        if self._env:
            spawn_env.update(self._env)

        self._child = pexpect.spawn(
            self._command,
            dimensions=(self._rows, self._cols),
            env=spawn_env,
            cwd=self._cwd,
            encoding=None,  # binary mode
        )
        self._running = True
        self._reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
        self._reader_thread.start()

    def _reply(self, data: str) -> None:
        """Send the emulator's answer to a terminal query back to the child."""
        if self._running and self._child is not None:
            self._child.send(data.encode())

    def _reader_loop(self) -> None:
        """Background loop: read PTY output and feed it to the VT100 emulator."""
        assert self._child is not None
        while self._running:
            try:
                with self._reap_lock:
                    data = self._child.read_nonblocking(4096, timeout=0.05)
                if data:
                    with self._lock:
                        self._stream.feed(data)
            except pexpect.TIMEOUT:
                continue
            except pexpect.EOF:
                self._read_remaining()
                break

    def _read_remaining(self) -> None:
        # pexpect can report EOF while bytes the child wrote just before exiting
        # are still on their way into the pty, so read the fd until it is empty.
        assert self._child is not None
        fd = self._child.child_fd
        while self._running:
            try:
                ready, _, _ = select.select([fd], [], [], 0.05)
                if not ready:
                    return
                data = os.read(fd, 4096)
            except (OSError, ValueError):
                return
            if not data:
                return
            with self._lock:
                self._stream.feed(data)

    # -- Input methods --

    def write(self, text: str) -> None:
        """Send raw text to the PTY."""
        assert self._child is not None
        self._child.send(text)

    def submit(self, text: str) -> None:
        """Send text followed by Enter."""
        self.write(text + ansi.ENTER)

    def key_up(self) -> None:
        self.write(ansi.UP)

    def key_down(self) -> None:
        self.write(ansi.DOWN)

    def key_left(self) -> None:
        self.write(ansi.LEFT)

    def key_right(self) -> None:
        self.write(ansi.RIGHT)

    def key_enter(self) -> None:
        self.write(ansi.ENTER)

    def key_backspace(self) -> None:
        self.write(ansi.BACKSPACE)

    def key_delete(self) -> None:
        self.write(ansi.DELETE)

    def key_tab(self) -> None:
        self.write(ansi.TAB)

    def key_escape(self) -> None:
        self.write(ansi.ESCAPE)

    def key_ctrl_c(self) -> None:
        self.write(ansi.CTRL_C)

    def key_ctrl_d(self) -> None:
        self.write(ansi.CTRL_D)

    def click(self, row: int, col: int) -> None:
        """Left-click a viewport cell by sending an SGR mouse press then release.

        ``row`` and ``col`` are 0-based viewport coordinates (the same convention
        as ``get_cursor()``). The program under test must have enabled mouse
        tracking (e.g. ``\\x1b[?1000h\\x1b[?1006h``) to receive the events.
        """
        if not (0 <= row < self._rows and 0 <= col < self._cols):
            raise ValueError(
                f"Cell ({row}, {col}) is outside the {self._rows}x{self._cols} viewport"
            )
        # SGR coordinates are 1-based, column first
        at = f"{col + 1};{row + 1}"
        self.write(f"\x1b[<0;{at}M\x1b[<0;{at}m")

    # -- Query methods --

    def get_by_text(
        self,
        text: str | re.Pattern[str],
        *,
        full: bool = False,
        scrollback: bool = True,
    ) -> Locator:
        """Create a locator that matches text on the screen.

        Args:
            text: String or compiled regex to search for.
            full: If True, match the entire line (stripped) instead of substring.
            scrollback: If False, match only the visible viewport, not lines
                that have scrolled off the top.

        Returns:
            A Locator instance (lazy -- doesn't search until used).
        """
        return Locator(terminal=self, text=text, full=full, scrollback=scrollback)

    def get_cursor(self) -> CursorPosition:
        """Return the current cursor position."""
        with self._lock:
            return CursorPosition(x=self._screen.cursor.x, y=self._screen.cursor.y)

    def get_buffer(self) -> list[list[str]]:
        """Return the full buffer (scrollback + viewport) as a 2D list of characters.

        Scrollback lines come first (oldest at index 0), followed by
        the visible viewport rows.  This means ``get_by_text()`` and
        other locator searches will find text that has scrolled off the
        top of the screen.
        """
        with self._lock:
            cols = self._screen.columns
            result: list[list[str]] = []

            # Scrollback lines (oldest first)
            for line in self._screen.history.top:
                row = []
                for x in range(cols):
                    char = line[x]
                    row.append(char.data if char.data else " ")
                result.append(row)

            # Visible viewport
            for y in range(self._screen.lines):
                row = []
                for x in range(cols):
                    char = self._screen.buffer[y][x]
                    row.append(char.data if char.data else " ")
                result.append(row)
            return result

    def get_viewable_buffer(self) -> list[list[str]]:
        """Return the visible viewport only (no scrollback)."""
        with self._lock:
            cols = self._screen.columns
            result: list[list[str]] = []
            for y in range(self._screen.lines):
                row = []
                for x in range(cols):
                    char = self._screen.buffer[y][x]
                    row.append(char.data if char.data else " ")
                result.append(row)
            return result

    def _scrollback_len(self) -> int:
        """Number of scrollback rows preceding the viewport in ``get_buffer()``."""
        with self._lock:
            return len(self._screen.history.top)

    def _get_char_at(self, row: int, col: int) -> pyte.screens.Char:
        """Get the Char at a position in the full buffer coordinate system.

        Row 0 is the oldest scrollback line.  Rows after
        ``len(history.top)`` are viewport rows.
        """
        with self._lock:
            scrollback_count = len(self._screen.history.top)
            if row < scrollback_count:
                return self._screen.history.top[row][col]
            return self._screen.buffer[row - scrollback_count][col]

    # -- Process lifecycle --

    @property
    def pid(self) -> int | None:
        """The child process id, or None if the terminal has not been started.

        With ``suppress_stderr=True`` the child is the ``bash -c`` wrapper, not the command.
        """
        if self._child is None:
            return None
        return self._child.pid

    def signal(self, sig: int) -> None:
        """Send a signal (e.g. ``signal.SIGSTOP``) to the child process.

        The signal goes to ``pid`` only, not its process group. It is a no-op
        once the child has exited.
        """
        if self._child is None:
            raise RuntimeError("Terminal has not been started")
        with self._reap_lock:
            self._child.kill(sig)

    @property
    def is_alive(self) -> bool:
        """Whether the child process is still running."""
        if self._child is None:
            return False
        return self._child_alive()

    def _child_alive(self) -> bool:
        assert self._child is not None
        with self._reap_lock:
            return self._child.isalive()

    def wait(self, *, timeout: float = 10.0) -> int:
        """Block until the child process exits and return its exit code.

        Raises TimeoutError if the process doesn't exit within *timeout* seconds.
        """
        if self._child is None:
            raise RuntimeError("Terminal has not been started")

        deadline = time.monotonic() + timeout
        while self._child_alive():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"Process did not exit within {timeout}s")
            time.sleep(min(0.05, remaining))

        return self.exit_code

    @property
    def exit_code(self) -> int | None:
        """The exit code of the child process, or None if still running."""
        if self._child is None:
            return None
        if self._child_alive():
            return None
        # pexpect stores the status after the process exits
        return self._child.exitstatus

    def _drain_output(self, timeout: float = 1.0) -> None:
        """Wait for the reader thread to consume output left in the PTY after exit."""
        if self._reader_thread is not None:
            self._reader_thread.join(timeout=timeout)

    def _exit_description(self) -> str:
        if self._child is None:
            return "Process was never started"
        if self._child.signalstatus is not None:
            return f"Process was killed by signal {self._child.signalstatus}"
        return f"Process exited with code {self._child.exitstatus}"

    # -- Terminal control --

    def set_size(self, *, rows: int, cols: int) -> None:
        """Resize the terminal."""
        assert self._child is not None
        self._rows = rows
        self._cols = cols
        with self._lock:
            self._screen.resize(rows, cols)
        self._child.setwinsize(rows, cols)

    def kill(self) -> None:
        """Terminate the child process and stop the reader thread."""
        self._running = False
        if self._child is not None:
            with self._reap_lock:
                if self._child.isalive():
                    self._child.terminate(force=True)
                self._child.close()
        if self._reader_thread is not None:
            self._reader_thread.join(timeout=2.0)

    def to_snapshot(self) -> str:
        """Render the current screen as a box-drawn snapshot string."""
        with self._lock:
            return render_snapshot(self)

    def screen_text(self) -> str:
        """Return the visible viewport as text, one line per row, trailing spaces stripped.

        Scrollback is excluded. Use ``get_buffer()`` for the full history.
        """
        buf = self.get_viewable_buffer()
        return "\n".join("".join(row).rstrip() for row in buf)

    def _get_screen_text(self) -> str:
        """Return the full buffer content (scrollback + viewport) as a string."""
        buf = self.get_buffer()
        return "\n".join("".join(row).rstrip() for row in buf)
