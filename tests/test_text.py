from jobboard.text import shorten, strip_html


def test_strip_html_keeps_text_and_drops_tags():
    assert strip_html("<p>Hello <b>world</b></p>") == "Hello world"


def test_strip_html_splits_blocks_into_lines():
    assert strip_html("<p>First</p><p>Second</p>") == "First\nSecond"


def test_strip_html_decodes_entities():
    assert strip_html("<p>Python &amp; SQL &lt;3</p>") == "Python & SQL <3"


def test_strip_html_removes_script_and_style_content():
    assert strip_html("<p>Keep</p><script>var x = 1;</script><style>.a{}</style>") == "Keep"


def test_strip_html_handles_empty_and_none():
    assert strip_html("") == ""
    assert strip_html(None) == ""


def test_strip_html_passes_plain_text_through():
    assert strip_html("Plain   text\n\nwith blanks") == "Plain text\nwith blanks"


def test_shorten_collapses_and_truncates():
    assert shorten("a\n  b", 10) == "a b"
    assert shorten("abcdefghij", 6) == "abc..."
    assert shorten("short", 10) == "short"


def test_markup_that_arrived_double_escaped_is_cleared():
    # Some feeds escape their HTML twice, so the tags reach us as "&lt;p&gt;".
    assert strip_html("&lt;p&gt;&lt;strong&gt;Title&lt;/strong&gt;&lt;/p&gt;") == "Title"
    assert strip_html("&lt;p&gt;One&lt;/p&gt;&lt;p&gt;Two&lt;/p&gt;") == "One\nTwo"


def test_plain_angle_brackets_survive():
    assert strip_html("5 < 6 and 7 > 2") == "5 < 6 and 7 > 2"
