# Assertions

> Published version: [thekevinscott.github.io/curtaincall/guide/assertions/](https://thekevinscott.github.io/curtaincall/guide/assertions/)

Curtaincall's `expect()` function provides assertions with automatic polling.

## Visibility

```python
from curtaincall import expect

# Wait for text to appear (default timeout: 5s)
expect(term.get_by_text("Ready")).to_be_visible()

# Wait for text to disappear
expect(term.get_by_text("Loading")).not_to_be_visible()

# Custom timeout
expect(term.get_by_text("Slow operation")).to_be_visible(timeout=10.0)
```

## Color Assertions

```python
expect(term.get_by_text("ERROR")).to_have_fg_color("red")
expect(term.get_by_text("OK")).to_have_fg_color("green")
expect(term.get_by_text("HIGHLIGHT")).to_have_bg_color("blue")
```

Supported color names: `red`, `green`, `blue`, `yellow`, `cyan`, `magenta`, `white`, `black`, `default`.

## Highlight Assertions

Use these to test selection in menus and lists. A cell counts as highlighted when it is reverse video (SGR 7) or has a non-default background.

```python
term.key_down()
expect(term.get_by_text("Option B")).to_be_highlighted()
expect(term.get_by_text("Option A")).not_to_be_highlighted()
```

`to_be_highlighted` passes when every matched cell is highlighted. `not_to_be_highlighted` passes when the text is on screen and none of it is highlighted. If the app paints a background on every cell, use `to_have_bg_color` with the selection color instead.

## Text Content

```python
expect(term.get_by_text("Hello, World!")).to_contain_text("World")
```

## Failure Messages

When an assertion times out, the error includes the current screen content:

```
AssertionError: Expected text to be visible: 'MISSING'

Screen content:
$ python my_app.py
Hello, World!
$
```

If the process exits before a locator assertion passes, the assertion fails right away instead of waiting out the timeout. The error names the exit code or signal:

```
AssertionError: Expected text to be visible: 'Ready'

Process exited with code 1

Screen content:
Traceback (most recent call last):
  ...
RuntimeError: boom
```
