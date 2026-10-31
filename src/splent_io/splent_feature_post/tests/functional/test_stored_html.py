"""A post's stored HTML reaches every page cleaned, and the confirm stays data.

The post page, its preview, the blog index and the latest posts section of
the home page printed the content and the excerpt with | safe, so anyone
who could write a post could put a script on the public site and in the
panel's preview. They now go through the framework's rich_text filter, which
keeps the formatting an editor writes and drops scripts, event handlers and
javascript: links.

The delete button in the panel wrote its question inside its inline
confirm(), so a translation with a quote ended the script's string. The
question now travels in a data attribute the confirm reads. A translation
is markup to the template, which writes it as it is, so the question goes
through striptags, whose plain text the template then escapes, and a
quote in it no longer ends the attribute.
"""

from datetime import datetime
from html.parser import HTMLParser

import pytest
from flask import url_for

from splent_framework.db import db
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_post import build_permalink
from splent_io.splent_feature_post.models import Post

# Ordinary formatting, then the three ways a stored body could run a script.
# Each hostile part carries a marker the page must not show.
BODY = (
    "<p>Plain <strong>bold</strong> and <em>italic</em> text with "
    '<a href="https://example.org/docs">a link</a>.</p>'
    "<ul><li>One item</li></ul>"
    '<script>document.title = "stored-script"</script>'
    '<img src="/static/photo.png" alt="A photo" '
    "onerror=\"alert('stored-onerror')\">"
    "<a href=\"javascript:alert('stored-js-link')\">A bad link</a>"
)

# What the cleaned body keeps, as the page writes it.
KEPT = (
    "<strong>bold</strong>",
    "<em>italic</em>",
    'href="https://example.org/docs"',
    "<li>One item</li>",
    'src="/static/photo.png"',
    "A bad link",
)

DROPPED = ("stored-script", "stored-onerror", "stored-js-link")

# The question the delete button asks, before translation.
REMOVE_QUESTION = "Remove this post?"


class _Forms(HTMLParser):
    """The attributes of every form on a page, decoded as a browser does."""

    def __init__(self):
        super().__init__()
        self.forms = []

    def handle_starttag(self, tag, attrs):
        if tag == "form":
            self.forms.append(dict(attrs))


def _form(html, action):
    parser = _Forms()
    parser.feed(html)
    return next(form for form in parser.forms if form.get("action") == action)


def _assert_cleaned(html):
    for kept in KEPT:
        assert kept in html
    for marker in DROPPED:
        assert marker not in html


@pytest.fixture(autouse=True)
def _own_gate(no_access_policies):
    """The panel's own roles decide, with no access policy."""


def _post(test_client, slug="stored-html", status="published", **fields):
    """A post dated in the past, and its public address."""
    app = test_client.application
    with app.app_context():
        post = Post(
            title="Stored HTML",
            slug=slug,
            status=status,
            published_at=datetime(2026, 1, 15, 10, 0),
            **fields,
        )
        db.session.add(post)
        db.session.commit()
        return post.id, build_permalink(app, post)


def _sign_in_as_admin(test_client):
    with test_client.application.app_context():
        user = UserRepository().create(
            email="stored-html-post@example.com",
            password="analytical",
            active=True,
            role="admin",
        )
        user_id = user.id
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def test_the_post_page_cleans_the_stored_content(test_client):
    _post_id, address = _post(test_client, content=BODY)
    response = test_client.get(address)
    assert response.status_code == 200
    _assert_cleaned(response.get_data(as_text=True))


def test_the_preview_cleans_the_stored_content(test_client):
    post_id, _address = _post(test_client, status="draft", content=BODY)
    _sign_in_as_admin(test_client)
    response = test_client.get(f"/admin/posts/{post_id}/preview")
    assert response.status_code == 200
    _assert_cleaned(response.get_data(as_text=True))


def test_the_index_cleans_the_stored_excerpt(test_client):
    _post(test_client, excerpt=BODY)
    with test_client.application.test_request_context():
        index = url_for("post.index")
    response = test_client.get(index)
    assert response.status_code == 200
    _assert_cleaned(response.get_data(as_text=True))


def test_the_latest_posts_section_cleans_the_stored_excerpt(test_client):
    """Asked of the hook, since the home page belongs to the public feature."""
    from splent_io.splent_feature_post.hooks import latest_posts_section

    app = test_client.application
    _post(test_client, excerpt=BODY)
    original = app.config.get("POST_HOME_COUNT", 3)
    app.config["POST_HOME_COUNT"] = 3
    try:
        with app.test_request_context("/"):
            html = str(latest_posts_section())
    finally:
        app.config["POST_HOME_COUNT"] = original
    _assert_cleaned(html)


def test_the_delete_confirm_reads_its_question_as_data(test_client):
    from flask_babel import gettext

    post_id, _address = _post(test_client, content="<p>x</p>")
    _sign_in_as_admin(test_client)
    response = test_client.get("/admin/posts")
    assert response.status_code == 200
    form = _form(response.get_data(as_text=True), f"/admin/posts/{post_id}/delete")
    with test_client.application.test_request_context():
        question = gettext(REMOVE_QUESTION)
    # The script is the same in every language, and the question is its text.
    assert "onsubmit" not in form  # the framework's data-confirm asks
    assert form["data-confirm"] == question


def test_a_translated_question_with_a_quote_stays_inside_the_confirm(
    test_client, monkeypatch
):
    """A catalog may word the question with quotes, and it stays one value."""
    import flask_babel

    quoted = 'Remove the "Hello" post? It can\'t be undone.'
    real = flask_babel.get_translations

    class _Quoted:
        def __init__(self, translations):
            self._translations = translations

        def ugettext(self, message):
            if message == REMOVE_QUESTION:
                return quoted
            return self._translations.ugettext(message)

        def __getattr__(self, name):
            return getattr(self._translations, name)

    post_id, _address = _post(test_client, content="<p>x</p>")
    _sign_in_as_admin(test_client)
    monkeypatch.setattr(flask_babel, "get_translations", lambda: _Quoted(real()))
    response = test_client.get("/admin/posts")
    assert response.status_code == 200
    form = _form(response.get_data(as_text=True), f"/admin/posts/{post_id}/delete")
    assert "onsubmit" not in form  # the framework's data-confirm asks
    assert form["data-confirm"] == quoted
