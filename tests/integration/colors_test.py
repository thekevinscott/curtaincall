"""Integration tests for color/style assertions."""

import pytest

from curtaincall import expect


def describe_color_assertions():

    def it_detects_red_foreground(terminal, fixture_cmd):
        term = terminal(fixture_cmd("colors.py"))
        expect(term.get_by_text("ERROR")).to_be_visible()
        expect(term.get_by_text("ERROR")).to_have_fg_color("red")

    def it_detects_green_foreground(terminal, fixture_cmd):
        term = terminal(fixture_cmd("colors.py"))
        expect(term.get_by_text("OK")).to_be_visible()
        expect(term.get_by_text("OK")).to_have_fg_color("green")

    def it_detects_blue_background(terminal, fixture_cmd):
        term = terminal(fixture_cmd("colors.py"))
        expect(term.get_by_text("HIGHLIGHT")).to_be_visible()
        expect(term.get_by_text("HIGHLIGHT")).to_have_bg_color("blue")

    def it_raises_on_wrong_fg_color(terminal, fixture_cmd):
        term = terminal(fixture_cmd("colors.py"))
        expect(term.get_by_text("ERROR")).to_be_visible()
        with pytest.raises(AssertionError):
            expect(term.get_by_text("ERROR")).to_have_fg_color("green", timeout=0.5)

    def it_raises_on_wrong_bg_color(terminal, fixture_cmd):
        term = terminal(fixture_cmd("colors.py"))
        expect(term.get_by_text("HIGHLIGHT")).to_be_visible()
        with pytest.raises(AssertionError):
            expect(term.get_by_text("HIGHLIGHT")).to_have_bg_color("red", timeout=0.5)

    def it_detects_reverse_video_highlight(terminal, fixture_cmd):
        term = terminal(fixture_cmd("colors.py"))
        expect(term.get_by_text("SELECTED")).to_be_highlighted()

    def it_detects_background_highlight(terminal, fixture_cmd):
        term = terminal(fixture_cmd("colors.py"))
        expect(term.get_by_text("HIGHLIGHT")).to_be_highlighted()

    def it_detects_plain_text_is_not_highlighted(terminal, fixture_cmd):
        term = terminal(fixture_cmd("colors.py"))
        expect(term.get_by_text("reversed")).not_to_be_highlighted()

    def it_raises_when_plain_text_is_expected_highlighted(terminal, fixture_cmd):
        term = terminal(fixture_cmd("colors.py"))
        expect(term.get_by_text("reversed")).to_be_visible()
        with pytest.raises(AssertionError):
            expect(term.get_by_text("reversed")).to_be_highlighted(timeout=0.5)
