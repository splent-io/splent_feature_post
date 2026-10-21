"""The admin editor never lets the page parse stored or pasted markup.

splent-editor.js put the stored body into the editing surface with
innerHTML, and parsed pasted HTML and its own serialized copy the same way
in a <div> of the page. A stored <img onerror> or a javascript: iframe then
ran in the browser of the admin who opened the post, with their session.

The script now parses markup with DOMParser into an inert document, where
nothing runs or loads, strips what could run there, and moves the nodes
into the surface. Its behaviour needs a browser, so these tests read the
script the panel serves and check that every way markup reached the page
is gone and the inert parsing is there.

An iframe is the one element that loads something and still stays, since
posts embed YouTube and Vimeo players in one and the editor deleted them on
save while it dropped iframes. It keeps an https src only.
"""

import re

import pytest
from flask import url_for


@pytest.fixture
def script(test_client):
    with test_client.application.test_request_context():
        address = url_for(
            "post.assets", subfolder="vendor", filename="splent-editor.js"
        )
    response = test_client.get(address)
    assert response.status_code == 200
    return response.get_data(as_text=True)


def test_markup_is_parsed_in_an_inert_document(script):
    assert "new DOMParser().parseFromString(" in script
    assert "adoptNode(" in script


def test_innerhtml_is_only_ever_given_a_fixed_string(script):
    """Assigning markup to innerHTML parses it in the page, where it runs."""
    assignments = re.findall(r"\.innerHTML\s*=\s*(\S+)", script)
    assert assignments, "the empty placeholder is still set with innerHTML"
    assert all(value.startswith('"') for value in assignments), assignments


def test_no_element_of_the_page_parses_markup(script):
    # The old paste and serialize parsed into a <div> of the page, whose
    # images load and fire their handlers even while it is detached.
    assert 'createElement("div")' not in script
    assert "insertAdjacentHTML" not in script
    assert "outerHTML =" not in script


@pytest.mark.parametrize(
    "what",
    [
        # Every on* handler and the style attribute are stripped.
        'name.indexOf("on") === 0',
        'name === "style"',
        # The elements that run or load something are dropped.
        "script: 1, style: 1",
        "object: 1",
        # Addresses are read the way the framework's is_safe_url reads them.
        'scheme === "http" || scheme === "https" || scheme === "mailto"',
    ],
)
def test_the_inert_tree_loses_what_could_run(script, what):
    assert what in script


def _object_literal(script, name):
    """The text between the braces of ``var <name> = { ... };``."""
    match = re.search(r"var %s = \{(.*?)\};" % name, script, re.S)
    assert match, name
    return match.group(1)


def _keys(script, name):
    return set(re.findall(r'"?([\w:-]+)"?\s*:', _object_literal(script, name)))


def test_an_embedded_player_survives_loading_and_saving(script):
    """Dropping iframes deleted every YouTube or Vimeo embed on save."""
    dropped = _keys(script, "DROPPED_TAGS")
    assert "iframe" not in dropped
    # The other elements that load another document still go.
    assert {"frame", "frameset", "object", "embed", "portal"} <= dropped


def test_a_kept_iframe_only_loads_an_https_address(script):
    assert 'return urlScheme(value) === "https";' in script
    # neutralize, which the stored body, the paste and the save all pass,
    # takes the src off an iframe that is not https and keeps the frame.
    assert 'tag === "iframe" && name === "src" && !isFrameUrl(' in script
    # The paste filter checks it again on the whitelisted copy.
    assert 'tag === "iframe" && !isFrameUrl(' in script


def test_a_pasted_iframe_keeps_what_the_server_keeps(script):
    assert "iframe" in _keys(script, "PASTE_TAGS")
    match = re.search(r"iframe:\s*\[([^\]]*)\]", _object_literal(script, "PASTE_ATTRS"))
    assert match
    assert re.findall(r'"([^"]+)"', match.group(1)) == [
        "src",
        "width",
        "height",
        "title",
        "allow",
        "allowfullscreen",
    ]
