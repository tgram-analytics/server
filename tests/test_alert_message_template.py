"""Alert message templates: pick which event properties the ping shows."""

import pytest

from app.models.alert import cap_message, render_message_template, validate_message_template

TEMPLATE = (
    "photographer: {photographer}\n\n"
    "spot: {spot}\n"
    "shooting_date: {shooting_date}\n\n"
    "price_per_photo: {price_per_photo}\n"
    "album_price: {album_price}\n"
    "currency: {currency}\n\n"
    "photo_count: {photo_count}\n"
    "url: {url}"
)

PROPS = {
    "country": "PT",
    "plan": "free",
    "days_since_signup": 0,
    "sports": "surf,bodyboard",
    "spot": "Son Serra de Marina",
    "shooting_date": "2026-12-12",
    "currency": "EUR",
    "price_per_photo": "3.00",
    "album_price": "30.00",
    "photo_count": 500,
    "url": "https://example.com/albums/x",
    "photographer": "someone",
    "photographer_handle": "someone",
}


def test_renders_only_template_fields_in_order():
    body, used = render_message_template(TEMPLATE, PROPS)
    assert body == (
        "photographer: someone\n\n"
        "spot: Son Serra de Marina\n"
        "shooting_date: 2026-12-12\n\n"
        "price_per_photo: 3.00\n"
        "album_price: 30.00\n"
        "currency: EUR\n\n"
        "photo_count: 500\n"
        "url: https://example.com/albums/x"
    )
    assert "country" not in used
    assert "photographer" in used


def test_escapes_text_and_values():
    body, _ = render_message_template("<b>{a}</b> & {b}", {"a": "<x>", "b": "1"})
    assert body == "&lt;b&gt;&lt;x&gt;&lt;/b&gt; &amp; 1"


def test_drops_lines_with_only_missing_values_and_collapses_blanks():
    body, _ = render_message_template("a: {a}\n\nb: {b}\n\nc: {c}", {"a": 1, "c": 3})
    assert body == "a: 1\n\nc: 3"


def test_partial_line_kept_and_none_is_missing():
    body, _ = render_message_template("{price} {currency}\n{gone}", {"price": 3, "gone": None})
    assert body == "3"


def test_non_scalar_values_render_as_json():
    body, _ = render_message_template("{tags} {ok}", {"tags": ["a", "b"], "ok": True})
    assert body == "[&quot;a&quot;, &quot;b&quot;] true"


def test_attribute_lookup_is_just_a_missing_key():
    body, _ = render_message_template("{a.__class__}", {"a": "x"})
    assert body == ""


@pytest.mark.parametrize("bad", ["no placeholder", "x" * 2001 + "{a}"])
def test_validate_rejects(bad):
    with pytest.raises(ValueError):
        validate_message_template(bad)


def test_validate_accepts():
    validate_message_template(TEMPLATE)


def test_cap_message_short_unchanged():
    assert cap_message("a\nb", limit=10) == "a\nb"


def test_cap_message_cuts_at_line_boundary():
    msg = "<b>head</b>\n" + "\n".join(f"line{i}: &amp;" for i in range(50))
    out = cap_message(msg, limit=100)
    assert len(out) <= 102
    assert out.endswith("\n…")
    assert out.startswith("<b>head</b>\n")
    assert all(line.endswith("&amp;") for line in out.split("\n")[1:-1])


def test_cap_message_repeated_placeholder_stays_under_telegram_limit():
    body, _ = render_message_template("{a}\n" * 400, {"a": "x" * 50})
    assert len(cap_message("header\n" + body)) <= 4096
