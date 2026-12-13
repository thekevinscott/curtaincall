"""Unit tests for expect() polling, color matching, and assertion classes."""

import time
from unittest.mock import MagicMock

import pytest

from curtaincall.expect import (
    LocatorAssertions,
    TerminalAssertions,
    _color_matches,
    _normalize_color,
    _poll,
    _poll_negative,
    expect,
)


def describe_normalize_color():

    def it_lowercases():
        assert _normalize_color("RED") == "red"

    def it_strips_whitespace():
        assert _normalize_color("  red  ") == "red"


def describe_color_matches():

    def it_matches_exact_color():
        assert _color_matches("red", "red")

    def it_is_case_insensitive():
        assert _color_matches("Red", "red")
        assert _color_matches("RED", "red")

    def it_matches_alias_darkred_to_red():
        assert _color_matches("darkred", "red")

    def it_matches_alias_darkgreen_to_green():
        assert _color_matches("darkgreen", "green")

    def it_matches_alias_brown_to_yellow():
        assert _color_matches("brown", "yellow")

    def it_matches_alias_darkcyan_to_cyan():
        assert _color_matches("darkcyan", "cyan")

    def it_matches_alias_darkmagenta_to_magenta():
        assert _color_matches("darkmagenta", "magenta")

    def it_matches_alias_darkblue_to_blue():
        assert _color_matches("darkblue", "blue")

    def it_matches_alias_lightgray_to_white():
        assert _color_matches("lightgray", "white")

    def it_rejects_mismatched_colors():
        assert not _color_matches("red", "green")
        assert not _color_matches("blue", "red")

    def it_matches_default_color():
        assert _color_matches("default", "default")

    def it_rejects_unknown_expected_with_no_alias():
        assert not _color_matches("red", "unknown_color")

    def it_matches_black():
        assert _color_matches("black", "black")


def describe_poll():

    def it_returns_immediately_when_check_passes():
        _poll(lambda: True, timeout=1.0)

    def it_raises_on_timeout():
        with pytest.raises(AssertionError, match="timed out"):
            _poll(lambda: False, timeout=0.2, failure_message="timed out")

    def it_includes_screen_in_error():
        with pytest.raises(AssertionError, match="screen content here"):
            _poll(
                lambda: False,
                timeout=0.2,
                failure_message="fail",
                screen_fn=lambda: "screen content here",
            )

    def it_does_not_include_screen_when_no_screen_fn():
        with pytest.raises(AssertionError) as exc_info:
            _poll(lambda: False, timeout=0.2, failure_message="just fail")
        assert "Screen content" not in str(exc_info.value)

    def it_waits_for_condition_to_become_true():
        state = {"count": 0}

        def check():
            state["count"] += 1
            return state["count"] >= 3

        _poll(check, timeout=2.0, interval=0.05)
        assert state["count"] >= 3

    def it_respects_custom_interval():
        state = {"count": 0}

        def check():
            state["count"] += 1
            return state["count"] >= 2

        _poll(check, timeout=2.0, interval=0.01)
        assert state["count"] >= 2

    def it_stops_at_the_deadline_instead_of_sleeping_a_full_interval():
        start = time.monotonic()
        with pytest.raises(AssertionError):
            _poll(lambda: False, timeout=0.01, interval=1.0)
        assert time.monotonic() - start < 0.5

    def it_checks_once_more_at_the_deadline():
        calls = []
        _poll(lambda: calls.append(1) or len(calls) >= 2, timeout=0.02, interval=1.0)
        assert len(calls) == 2

    def it_checks_once_when_the_timeout_is_zero():
        calls = []
        _poll(lambda: calls.append(1) or True, timeout=0)
        assert len(calls) == 1


def describe_poll_negative():

    def it_returns_immediately_when_check_is_false():
        _poll_negative(lambda: False, timeout=1.0)

    def it_raises_when_check_stays_true():
        with pytest.raises(AssertionError):
            _poll_negative(lambda: True, timeout=0.2, failure_message="still visible")

    def it_includes_screen_in_error():
        with pytest.raises(AssertionError, match="screen dump"):
            _poll_negative(
                lambda: True,
                timeout=0.2,
                failure_message="fail",
                screen_fn=lambda: "screen dump",
            )

    def it_waits_for_condition_to_become_false():
        state = {"count": 0}

        def check():
            state["count"] += 1
            return state["count"] < 3

        _poll_negative(check, timeout=2.0, interval=0.05)
        assert state["count"] >= 3


def _exited_terminal(description: str = "Process exited with code 1"):
    term = MagicMock()
    term.is_alive = False
    term._exit_description.return_value = description
    return term


def describe_poll_when_process_exits():

    def it_fails_fast_with_exit_description_and_screen():
        start = time.monotonic()
        with pytest.raises(AssertionError) as exc_info:
            _poll(
                lambda: False,
                timeout=10.0,
                failure_message="not found",
                screen_fn=lambda: "last screen",
                terminal=_exited_terminal(),
            )
        assert time.monotonic() - start < 1.0
        message = str(exc_info.value)
        assert "not found" in message
        assert "Process exited with code 1" in message
        assert "last screen" in message

    def it_drains_output_then_passes_if_check_now_succeeds():
        term = _exited_terminal()
        state = {"drained": False}
        term._drain_output.side_effect = lambda: state.update(drained=True)
        _poll(lambda: state["drained"], timeout=10.0, terminal=term)
        term._drain_output.assert_called_once()

    def it_keeps_polling_while_process_is_alive():
        term = MagicMock()
        term.is_alive = True
        with pytest.raises(AssertionError) as exc_info:
            _poll(lambda: False, timeout=0.2, failure_message="timed out", terminal=term)
        assert "Process" not in str(exc_info.value)

    def it_fails_fast_for_negative_poll():
        start = time.monotonic()
        with pytest.raises(AssertionError, match="killed by signal 9"):
            _poll_negative(
                lambda: True,
                timeout=10.0,
                terminal=_exited_terminal("Process was killed by signal 9"),
            )
        assert time.monotonic() - start < 1.0


def _mock_locator(*, visible: bool = True, text: str = "test"):
    """Create a mock locator."""
    loc = MagicMock()
    loc.is_visible.return_value = visible
    loc._text = text
    loc._terminal = MagicMock()
    loc._terminal._get_screen_text.return_value = "mock screen"
    return loc


def describe_locator_assertions():

    def it_to_be_visible_passes_when_visible():
        loc = _mock_locator(visible=True)
        assertions = LocatorAssertions(loc)
        assertions.to_be_visible(timeout=0.5)

    def it_to_be_visible_raises_when_not_visible():
        loc = _mock_locator(visible=False, text="MISSING")
        assertions = LocatorAssertions(loc)
        with pytest.raises(AssertionError, match="MISSING"):
            assertions.to_be_visible(timeout=0.2)

    def it_not_to_be_visible_passes_when_not_visible():
        loc = _mock_locator(visible=False)
        assertions = LocatorAssertions(loc)
        assertions.not_to_be_visible(timeout=0.5)

    def it_not_to_be_visible_raises_when_visible():
        loc = _mock_locator(visible=True, text="PRESENT")
        assertions = LocatorAssertions(loc)
        with pytest.raises(AssertionError, match="PRESENT"):
            assertions.not_to_be_visible(timeout=0.2)

    def it_to_contain_text_passes():
        loc = _mock_locator(text="Hello World")
        loc.text.return_value = "Hello World"
        assertions = LocatorAssertions(loc)
        assertions.to_contain_text("World", timeout=0.5)

    def it_to_contain_text_raises_on_mismatch():
        loc = _mock_locator(text="Hello")
        loc.text.return_value = "Hello"
        assertions = LocatorAssertions(loc)
        with pytest.raises(AssertionError):
            assertions.to_contain_text("NOPE", timeout=0.2)

    def it_to_have_fg_color_passes():
        loc = MagicMock()
        cell = MagicMock()
        cell.row = 0
        cell.col = 0
        loc.cells = [cell]
        loc._text = "E"
        loc._terminal = MagicMock()
        loc._terminal._get_screen_text.return_value = ""

        char_mock = MagicMock()
        char_mock.fg = "red"
        loc._terminal._get_char_at.return_value = char_mock

        assertions = LocatorAssertions(loc)
        assertions.to_have_fg_color("red", timeout=0.5)

    def it_to_have_fg_color_raises_on_mismatch():
        loc = MagicMock()
        cell = MagicMock()
        cell.row = 0
        cell.col = 0
        loc.cells = [cell]
        loc._text = "E"
        loc._terminal = MagicMock()
        loc._terminal._get_screen_text.return_value = ""

        char_mock = MagicMock()
        char_mock.fg = "red"
        loc._terminal._get_char_at.return_value = char_mock

        assertions = LocatorAssertions(loc)
        with pytest.raises(AssertionError):
            assertions.to_have_fg_color("green", timeout=0.2)

    def it_to_have_fg_color_fails_when_no_cells():
        loc = MagicMock()
        loc.cells = []
        loc._text = "MISSING"
        loc._terminal = MagicMock()
        loc._terminal._get_screen_text.return_value = ""

        assertions = LocatorAssertions(loc)
        with pytest.raises(AssertionError):
            assertions.to_have_fg_color("red", timeout=0.2)

    def it_to_have_bg_color_passes():
        loc = MagicMock()
        cell = MagicMock()
        cell.row = 0
        cell.col = 0
        loc.cells = [cell]
        loc._text = "H"
        loc._terminal = MagicMock()
        loc._terminal._get_screen_text.return_value = ""

        char_mock = MagicMock()
        char_mock.bg = "blue"
        loc._terminal._get_char_at.return_value = char_mock

        assertions = LocatorAssertions(loc)
        assertions.to_have_bg_color("blue", timeout=0.5)

    def it_to_have_bg_color_raises_on_mismatch():
        loc = MagicMock()
        cell = MagicMock()
        cell.row = 0
        cell.col = 0
        loc.cells = [cell]
        loc._text = "H"
        loc._terminal = MagicMock()
        loc._terminal._get_screen_text.return_value = ""

        char_mock = MagicMock()
        char_mock.bg = "blue"
        loc._terminal._get_char_at.return_value = char_mock

        assertions = LocatorAssertions(loc)
        with pytest.raises(AssertionError):
            assertions.to_have_bg_color("red", timeout=0.2)

    def it_to_have_bg_color_fails_when_no_cells():
        loc = MagicMock()
        loc.cells = []
        loc._text = "MISSING"
        loc._terminal = MagicMock()
        loc._terminal._get_screen_text.return_value = ""

        assertions = LocatorAssertions(loc)
        with pytest.raises(AssertionError):
            assertions.to_have_bg_color("red", timeout=0.2)


def _styled_locator(*chars: dict):
    loc = MagicMock()
    loc.cells = [MagicMock(row=0, col=i) for i in range(len(chars))]
    loc._text = "X"
    loc._terminal._get_screen_text.return_value = ""
    styled = [MagicMock(reverse=c.get("reverse", False), bg=c.get("bg", "default")) for c in chars]
    loc._terminal._get_char_at.side_effect = lambda _row, col: styled[col]
    return LocatorAssertions(loc)


def describe_highlight_assertions():

    def it_passes_for_reverse_video():
        _styled_locator({"reverse": True}).to_be_highlighted(timeout=0.2)

    def it_passes_for_non_default_background():
        _styled_locator({"bg": "blue"}).to_be_highlighted(timeout=0.2)

    def it_fails_when_any_cell_is_plain():
        with pytest.raises(AssertionError, match="to be highlighted"):
            _styled_locator({"reverse": True}, {}).to_be_highlighted(timeout=0.2)

    def it_fails_when_no_cells():
        with pytest.raises(AssertionError):
            _styled_locator().to_be_highlighted(timeout=0.2)

    def it_negative_passes_when_no_cell_is_highlighted():
        _styled_locator({}, {}).not_to_be_highlighted(timeout=0.2)

    def it_negative_fails_when_any_cell_is_highlighted():
        with pytest.raises(AssertionError, match="NOT to be highlighted"):
            _styled_locator({}, {"bg": "blue"}).not_to_be_highlighted(timeout=0.2)

    def it_negative_fails_when_no_cells():
        with pytest.raises(AssertionError):
            _styled_locator().not_to_be_highlighted(timeout=0.2)


def describe_terminal_assertions():

    def it_returns_snapshot():
        mock_terminal = MagicMock()
        mock_terminal.to_snapshot.return_value = "snapshot string"
        assertions = TerminalAssertions(mock_terminal)
        assert assertions.to_match_snapshot() == "snapshot string"

    def it_to_have_exited_passes_when_dead():
        mock_terminal = MagicMock()
        mock_terminal.is_alive = False
        mock_terminal._get_screen_text.return_value = ""
        assertions = TerminalAssertions(mock_terminal)
        assertions.to_have_exited(timeout=0.5)

    def it_to_have_exited_raises_when_alive():
        mock_terminal = MagicMock()
        mock_terminal.is_alive = True
        mock_terminal._get_screen_text.return_value = ""
        assertions = TerminalAssertions(mock_terminal)
        with pytest.raises(AssertionError, match="Expected process to have exited"):
            assertions.to_have_exited(timeout=0.2)


def describe_expect_function():

    def it_returns_locator_assertions_for_locator():
        from curtaincall.locator import Locator

        mock_terminal = MagicMock()
        loc = Locator(mock_terminal, "test")
        result = expect(loc)
        assert isinstance(result, LocatorAssertions)

    def it_returns_terminal_assertions_for_terminal():
        from curtaincall.terminal import Terminal

        term = Terminal("echo test")
        result = expect(term)
        assert isinstance(result, TerminalAssertions)

    def it_raises_for_invalid_type():
        with pytest.raises(TypeError, match="expect\\(\\) requires"):
            expect("not a locator")  # type: ignore[arg-type]
