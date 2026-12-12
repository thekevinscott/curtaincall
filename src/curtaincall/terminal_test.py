"""Unit tests for Terminal class (mocked PTY)."""

import os
import re
import signal
import threading
import time
from unittest.mock import MagicMock, patch

import pexpect
import pyte
import pytest

from curtaincall import ansi
from curtaincall.locator import Locator
from curtaincall.terminal import Terminal
from curtaincall.types import CursorPosition

_DEVNULL_FD = os.open(os.devnull, os.O_RDONLY)


def _make_terminal(rows: int = 5, cols: int = 20) -> Terminal:
    """Create a Terminal without starting it."""
    return Terminal("echo test", rows=rows, cols=cols)


def describe_terminal_init():

    def it_sets_dimensions():
        term = _make_terminal(rows=24, cols=80)
        assert term._rows == 24
        assert term._cols == 80

    def it_creates_pyte_history_screen():
        term = _make_terminal(rows=10, cols=40)
        assert isinstance(term._screen, pyte.HistoryScreen)
        assert term._screen.lines == 10
        assert term._screen.columns == 40

    def it_starts_not_running():
        term = _make_terminal()
        assert term._running is False
        assert term._child is None
        assert term._reader_thread is None

    def it_stores_command():
        term = Terminal("my command")
        assert term._command == "my command"

    def it_stores_env():
        term = Terminal("echo", env={"FOO": "bar"})
        assert term._env == {"FOO": "bar"}

    def it_defaults_env_to_none():
        term = Terminal("echo")
        assert term._env is None

    def it_stores_command_with_suppress_stderr():
        term = Terminal("my-tool --help", suppress_stderr=True)
        assert "2>/dev/null" in term._command
        assert "my-tool --help" in term._command

    def it_wraps_in_bash_for_suppress_stderr():
        term = Terminal("my-tool --help", suppress_stderr=True)
        assert term._command.startswith("bash -c ")

    def it_leaves_command_unchanged_without_suppress_stderr():
        term = Terminal("my-tool --help")
        assert term._command == "my-tool --help"

    def it_uses_reentrant_lock():
        term = _make_terminal()
        assert isinstance(term._lock, type(threading.RLock()))


def describe_terminal_start():

    @patch("curtaincall.terminal.pexpect.spawn")
    def it_spawns_child_process(mock_spawn):
        mock_child = MagicMock(child_fd=_DEVNULL_FD)
        mock_child.read_nonblocking.side_effect = pexpect.EOF("done")
        mock_spawn.return_value = mock_child

        term = _make_terminal(rows=10, cols=40)
        term.start()

        mock_spawn.assert_called_once()
        call_kwargs = mock_spawn.call_args
        assert call_kwargs[0][0] == "echo test"
        assert call_kwargs[1]["dimensions"] == (10, 40)
        assert call_kwargs[1]["encoding"] is None
        assert term._running is True
        assert term._reader_thread is not None

        term._running = False
        term._reader_thread.join(timeout=1.0)

    @patch("curtaincall.terminal.pexpect.spawn")
    def it_sets_term_env(mock_spawn):
        mock_child = MagicMock(child_fd=_DEVNULL_FD)
        mock_child.read_nonblocking.side_effect = pexpect.EOF("done")
        mock_spawn.return_value = mock_child

        term = Terminal("echo", env={"MY_VAR": "123"})
        term.start()

        env = mock_spawn.call_args[1]["env"]
        assert env["TERM"] == "xterm-256color"
        assert env["MY_VAR"] == "123"

        term._running = False
        term._reader_thread.join(timeout=1.0)

    @patch("curtaincall.terminal.pexpect.spawn")
    def it_passes_cwd_to_spawn(mock_spawn, tmp_path):
        mock_child = MagicMock(child_fd=_DEVNULL_FD)
        mock_child.read_nonblocking.side_effect = pexpect.EOF("done")
        mock_spawn.return_value = mock_child

        term = Terminal("echo", cwd=tmp_path)
        term.start()

        assert mock_spawn.call_args[1]["cwd"] == tmp_path

        term._running = False
        term._reader_thread.join(timeout=1.0)

    @patch("curtaincall.terminal.pexpect.spawn")
    def it_defaults_cwd_to_none(mock_spawn):
        mock_child = MagicMock(child_fd=_DEVNULL_FD)
        mock_child.read_nonblocking.side_effect = pexpect.EOF("done")
        mock_spawn.return_value = mock_child

        term = Terminal("echo")
        term.start()

        assert mock_spawn.call_args[1]["cwd"] is None

        term._running = False
        term._reader_thread.join(timeout=1.0)

    @patch("curtaincall.terminal.pexpect.spawn")
    def it_inherits_parent_env_by_default(mock_spawn, monkeypatch):
        monkeypatch.setenv("CC_PARENT", "yes")
        mock_child = MagicMock(child_fd=_DEVNULL_FD)
        mock_child.read_nonblocking.side_effect = pexpect.EOF("done")
        mock_spawn.return_value = mock_child

        term = Terminal("echo")
        term.start()

        assert mock_spawn.call_args[1]["env"]["CC_PARENT"] == "yes"

        term._running = False
        term._reader_thread.join(timeout=1.0)

    @patch("curtaincall.terminal.pexpect.spawn")
    def it_uses_only_given_env_when_not_inheriting(mock_spawn, monkeypatch):
        monkeypatch.setenv("CC_PARENT", "yes")
        mock_child = MagicMock(child_fd=_DEVNULL_FD)
        mock_child.read_nonblocking.side_effect = pexpect.EOF("done")
        mock_spawn.return_value = mock_child

        term = Terminal("echo", rows=10, cols=40, env={"MY_VAR": "123"}, inherit_env=False)
        term.start()

        assert mock_spawn.call_args[1]["env"] == {
            "TERM": "xterm-256color",
            "COLUMNS": "40",
            "LINES": "10",
            "MY_VAR": "123",
        }

        term._running = False
        term._reader_thread.join(timeout=1.0)


def describe_terminal_write():

    def it_sends_text_to_child():
        term = _make_terminal()
        term._child = MagicMock()
        term.write("hello")
        term._child.send.assert_called_once_with("hello")

    def it_submit_appends_enter():
        term = _make_terminal()
        term._child = MagicMock()
        term.submit("cmd")
        term._child.send.assert_called_once_with("cmd" + ansi.ENTER)


def describe_terminal_key_methods():

    def it_sends_correct_escape_sequences():
        term = _make_terminal()
        term._child = MagicMock()

        key_map = {
            "key_up": ansi.UP,
            "key_down": ansi.DOWN,
            "key_left": ansi.LEFT,
            "key_right": ansi.RIGHT,
            "key_enter": ansi.ENTER,
            "key_backspace": ansi.BACKSPACE,
            "key_delete": ansi.DELETE,
            "key_tab": ansi.TAB,
            "key_escape": ansi.ESCAPE,
            "key_ctrl_c": ansi.CTRL_C,
            "key_ctrl_d": ansi.CTRL_D,
        }

        for method_name, expected_seq in key_map.items():
            term._child.reset_mock()
            getattr(term, method_name)()
            term._child.send.assert_called_once_with(expected_seq)


def describe_terminal_click():

    def it_sends_sgr_press_then_release_with_1_based_coordinates():
        term = _make_terminal(rows=5, cols=20)
        term._child = MagicMock()
        term.click(2, 7)
        term._child.send.assert_called_once_with("\x1b[<0;8;3M\x1b[<0;8;3m")

    def it_accepts_the_last_viewport_cell():
        term = _make_terminal(rows=5, cols=20)
        term._child = MagicMock()
        term.click(4, 19)
        term._child.send.assert_called_once_with("\x1b[<0;20;5M\x1b[<0;20;5m")

    def it_rejects_cells_outside_the_viewport():
        term = _make_terminal(rows=5, cols=20)
        term._child = MagicMock()
        for row, col in [(-1, 0), (0, -1), (5, 0), (0, 20)]:
            with pytest.raises(ValueError, match="outside the 5x20 viewport"):
                term.click(row, col)
        term._child.send.assert_not_called()


def describe_terminal_get_by_text():

    def it_returns_locator():
        term = _make_terminal()
        loc = term.get_by_text("hello")
        assert isinstance(loc, Locator)

    def it_passes_full_flag():
        term = _make_terminal()
        loc = term.get_by_text("hello", full=True)
        assert loc._full is True

    def it_accepts_regex():
        pattern = re.compile(r"hello \w+")
        term = _make_terminal()
        loc = term.get_by_text(pattern)
        assert loc._text is pattern


def describe_terminal_get_cursor():

    def it_returns_cursor_position():
        term = _make_terminal()
        # pyte Screen has a cursor object
        term._screen.cursor.x = 5
        term._screen.cursor.y = 3
        pos = term.get_cursor()
        assert isinstance(pos, CursorPosition)
        assert pos.x == 5
        assert pos.y == 3


def describe_terminal_get_buffer():

    def it_returns_2d_character_list():
        term = _make_terminal(rows=3, cols=5)
        buf = term.get_buffer()
        assert len(buf) == 3
        assert all(len(row) == 5 for row in buf)

    def it_uses_spaces_for_empty_cells():
        term = _make_terminal(rows=2, cols=5)
        buf = term.get_buffer()
        for row in buf:
            for char in row:
                assert char == " "

    def it_reads_screen_content():
        term = _make_terminal(rows=3, cols=10)
        # Feed content directly into pyte
        term._stream.feed(b"Hello")
        buf = term.get_buffer()
        line = "".join(buf[0])
        assert line.startswith("Hello")

    def it_includes_scrollback_lines():
        term = _make_terminal(rows=3, cols=10)
        # Feed enough lines to push content into scrollback
        for i in range(6):
            term._stream.feed(f"line-{i}\r\n".encode())
        buf = term.get_buffer()
        # Should have scrollback + viewport rows (more than just 3)
        assert len(buf) > 3
        full_text = "\n".join("".join(row).rstrip() for row in buf)
        assert "line-0" in full_text
        assert "line-5" in full_text


def describe_terminal_get_viewable_buffer():

    def it_returns_same_as_get_buffer_without_scrollback():
        term = _make_terminal(rows=3, cols=5)
        assert term.get_viewable_buffer() == term.get_buffer()

    def it_excludes_scrollback():
        term = _make_terminal(rows=3, cols=10)
        for i in range(6):
            term._stream.feed(f"line-{i}\r\n".encode())
        viewable = term.get_viewable_buffer()
        assert len(viewable) == 3
        full = term.get_buffer()
        assert len(full) > len(viewable)


def describe_terminal_scrollback_len():

    def it_is_zero_without_scrollback():
        term = _make_terminal(rows=3, cols=10)
        assert term._scrollback_len() == 0

    def it_counts_rows_scrolled_off_the_viewport():
        term = _make_terminal(rows=3, cols=10)
        for i in range(6):
            term._stream.feed(f"line-{i}\r\n".encode())
        assert term._scrollback_len() == len(term.get_buffer()) - 3


def describe_terminal_get_char_at():

    def it_reads_viewport_char():
        term = _make_terminal(rows=3, cols=10)
        term._stream.feed(b"Hello")
        char = term._get_char_at(0, 0)
        assert char.data == "H"

    def it_reads_scrollback_char():
        term = _make_terminal(rows=3, cols=10)
        for i in range(6):
            term._stream.feed(f"line-{i}\r\n".encode())
        # Row 0 should be scrollback line "line-0"
        char = term._get_char_at(0, 0)
        assert char.data == "l"
        char = term._get_char_at(0, 5)
        assert char.data == "0"


def describe_terminal_is_alive():

    def it_returns_false_when_no_child():
        term = _make_terminal()
        assert term.is_alive is False

    def it_delegates_to_child_isalive():
        term = _make_terminal()
        term._child = MagicMock()
        term._child.isalive.return_value = True
        assert term.is_alive is True
        term._child.isalive.return_value = False
        assert term.is_alive is False


def describe_terminal_exit_code():

    def it_returns_none_when_no_child():
        term = _make_terminal()
        assert term.exit_code is None

    def it_returns_none_when_still_alive():
        term = _make_terminal()
        term._child = MagicMock()
        term._child.isalive.return_value = True
        assert term.exit_code is None

    def it_returns_exitstatus_when_dead():
        term = _make_terminal()
        term._child = MagicMock()
        term._child.isalive.return_value = False
        term._child.exitstatus = 42
        assert term.exit_code == 42


def describe_terminal_exit_description():

    def it_reports_never_started():
        assert _make_terminal()._exit_description() == "Process was never started"

    def it_reports_exit_code():
        term = _make_terminal()
        term._child = MagicMock()
        term._child.signalstatus = None
        term._child.exitstatus = 3
        assert term._exit_description() == "Process exited with code 3"

    def it_reports_signal():
        term = _make_terminal()
        term._child = MagicMock()
        term._child.signalstatus = 9
        assert term._exit_description() == "Process was killed by signal 9"


def describe_terminal_drain_output():

    def it_is_a_noop_without_reader_thread():
        _make_terminal()._drain_output()

    def it_joins_the_reader_thread():
        term = _make_terminal()
        term._reader_thread = MagicMock()
        term._drain_output(timeout=0.5)
        term._reader_thread.join.assert_called_once_with(timeout=0.5)


def describe_terminal_wait():

    def it_returns_exit_code_when_already_dead():
        term = _make_terminal()
        term._child = MagicMock()
        term._child.isalive.return_value = False
        term._child.exitstatus = 0
        assert term.wait(timeout=1.0) == 0

    def it_raises_timeout_error():
        term = _make_terminal()
        term._child = MagicMock()
        term._child.isalive.return_value = True
        import pytest

        with pytest.raises(TimeoutError, match="did not exit"):
            term.wait(timeout=0.2)

    def it_raises_runtime_error_without_start():
        term = _make_terminal()
        import pytest

        with pytest.raises(RuntimeError, match="not been started"):
            term.wait(timeout=0.1)


def describe_terminal_set_size():

    def it_resizes_screen_and_pty():
        term = _make_terminal(rows=10, cols=40)
        term._child = MagicMock()
        term.set_size(rows=20, cols=100)
        assert term._rows == 20
        assert term._cols == 100
        assert term._screen.lines == 20
        assert term._screen.columns == 100
        term._child.setwinsize.assert_called_once_with(20, 100)


def describe_terminal_pid():

    def it_is_none_before_start():
        assert _make_terminal().pid is None

    def it_returns_child_pid():
        term = _make_terminal()
        term._child = MagicMock(pid=4242)
        assert term.pid == 4242


def describe_terminal_signal():

    def it_raises_before_start():
        term = _make_terminal()
        with pytest.raises(RuntimeError, match="not been started"):
            term.signal(signal.SIGTERM)

    def it_sends_signal_to_child():
        term = _make_terminal()
        term._child = MagicMock()
        term.signal(signal.SIGSTOP)
        term._child.kill.assert_called_once_with(signal.SIGSTOP)


def describe_terminal_kill():

    def it_stops_running_flag():
        term = _make_terminal()
        term._running = True
        term._child = MagicMock()
        term._child.isalive.return_value = False
        term.kill()
        assert term._running is False

    def it_terminates_alive_child():
        term = _make_terminal()
        term._running = True
        term._child = MagicMock()
        term._child.isalive.return_value = True
        term.kill()
        term._child.terminate.assert_called_once_with(force=True)
        term._child.close.assert_called_once()

    def it_closes_dead_child_without_terminate():
        term = _make_terminal()
        term._running = True
        term._child = MagicMock()
        term._child.isalive.return_value = False
        term.kill()
        term._child.terminate.assert_not_called()
        term._child.close.assert_called_once()

    def it_handles_no_child():
        term = _make_terminal()
        term._running = True
        term._child = None
        term.kill()  # should not raise

    def it_joins_reader_thread():
        term = _make_terminal()
        term._running = True
        term._child = MagicMock()
        term._child.isalive.return_value = False
        mock_thread = MagicMock()
        term._reader_thread = mock_thread
        term.kill()
        mock_thread.join.assert_called_once_with(timeout=2.0)


def describe_terminal_emulator_replies():

    def it_forwards_the_answer_to_a_device_attributes_query():
        term = _make_terminal()
        term._running = True
        term._child = MagicMock()
        term._stream.feed(b"\x1b[c")
        term._child.send.assert_called_once_with(b"\x1b[?6c")

    def it_drops_replies_once_stopped():
        term = _make_terminal()
        term._child = MagicMock()
        term._stream.feed(b"\x1b[c")
        term._child.send.assert_not_called()


def describe_terminal_to_snapshot():

    def it_returns_string():
        term = _make_terminal(rows=3, cols=10)
        snap = term.to_snapshot()
        assert isinstance(snap, str)
        assert "\u256d" in snap  # top-left corner


def describe_terminal_get_screen_text():

    def it_returns_string_of_buffer():
        term = _make_terminal(rows=2, cols=10)
        term._stream.feed(b"Hello")
        text = term._get_screen_text()
        assert "Hello" in text

    def it_strips_trailing_whitespace_per_row():
        term = _make_terminal(rows=2, cols=20)
        term._stream.feed(b"Hi")
        text = term._get_screen_text()
        lines = text.split("\n")
        assert lines[0] == "Hi"


def describe_terminal_screen_text():

    def it_returns_viewport_rows_with_trailing_whitespace_stripped():
        term = _make_terminal(rows=2, cols=20)
        term._stream.feed(b"Hi")
        assert term.screen_text() == "Hi\n"

    def it_excludes_scrollback():
        term = _make_terminal(rows=3, cols=10)
        for i in range(6):
            term._stream.feed(f"line-{i}\r\n".encode())
        text = term.screen_text()
        assert text.split("\n") == ["line-4", "line-5", ""]


def describe_terminal_reader_loop():

    def it_feeds_data_to_stream():
        term = _make_terminal(rows=3, cols=10)
        mock_child = MagicMock(child_fd=_DEVNULL_FD)
        # First call returns data, second raises EOF
        mock_child.read_nonblocking.side_effect = [b"Hi", pexpect.EOF("done")]
        term._child = mock_child
        term._running = True

        term._reader_loop()

        assert "Hi" in term._get_screen_text()

    def it_reads_output_still_pending_when_pexpect_reports_eof():
        term = _make_terminal(rows=3, cols=10)
        read_fd, write_fd = os.pipe()
        os.write(write_fd, b"bye")
        os.close(write_fd)
        mock_child = MagicMock(child_fd=read_fd)
        mock_child.read_nonblocking.side_effect = pexpect.EOF("done")
        term._child = mock_child
        term._running = True

        term._reader_loop()
        os.close(read_fd)

        assert "bye" in term._get_screen_text()

    def it_handles_timeout():
        term = _make_terminal(rows=3, cols=10)
        mock_child = MagicMock(child_fd=_DEVNULL_FD)
        mock_child.read_nonblocking.side_effect = [
            pexpect.TIMEOUT("timeout"),
            b"OK",
            pexpect.EOF("done"),
        ]
        term._child = mock_child
        term._running = True

        term._reader_loop()

        assert "OK" in term._get_screen_text()

    def it_stops_when_running_is_false():
        term = _make_terminal(rows=3, cols=10)
        mock_child = MagicMock(child_fd=_DEVNULL_FD)
        term._child = mock_child
        term._running = False

        term._reader_loop()

        mock_child.read_nonblocking.assert_not_called()

    def it_skips_empty_data():
        term = _make_terminal(rows=3, cols=10)
        mock_child = MagicMock(child_fd=_DEVNULL_FD)
        mock_child.read_nonblocking.side_effect = [b"", b"X", pexpect.EOF("done")]
        term._child = mock_child
        term._running = True

        term._reader_loop()

        text = term._get_screen_text()
        assert "X" in text


class _ReapTrackingChild:
    """Fake pexpect child whose reap paths record how many threads are inside at once."""

    def __init__(self) -> None:
        self.child_fd = _DEVNULL_FD
        self._inside = 0
        self._guard = threading.Lock()
        self.max_concurrent = 0
        self.reads = 0

    def _reap(self) -> None:
        with self._guard:
            self._inside += 1
            self.max_concurrent = max(self.max_concurrent, self._inside)
        time.sleep(0.002)
        with self._guard:
            self._inside -= 1

    def isalive(self) -> bool:
        self._reap()
        return True

    def read_nonblocking(self, *_args: object, **_kwargs: object) -> bytes:
        self.reads += 1
        if self.reads > 200:
            raise pexpect.EOF("done")
        self._reap()
        return b""


def describe_terminal_reap_serialization():

    def it_never_reaps_from_two_threads_at_once():
        term = _make_terminal()
        child = _ReapTrackingChild()
        term._child = child
        term._running = True
        reader = threading.Thread(target=term._reader_loop)
        reader.start()

        while reader.is_alive():
            _ = term.is_alive
            _ = term.exit_code
        reader.join()

        assert child.max_concurrent == 1
