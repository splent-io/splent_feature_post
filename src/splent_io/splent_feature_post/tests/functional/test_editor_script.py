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
        "iframe: 1",
        "object: 1",
        # Addresses are read the way the framework's is_safe_url reads them.
        'scheme === "http" || scheme === "https" || scheme === "mailto"',
    ],
)
def test_the_inert_tree_loses_what_could_run(script, what):
    assert what in script
