"""Only the panel's accounts manage the posts.

The admin screens only asked for a login, so any registered account could
write, publish and delete posts and preview the drafts, and the sidebar
offered the link to everyone. Staff and admins get in, a plain account gets
403 and an anonymous visitor is sent to log in. Another feature can decide
for these screens with an access policy, and the sidebar link follows it.
"""

import re

import pytest
from flask_login import login_user

from splent_framework.db import db
from splent_framework.decorators.decorators import register_access_policy
from splent_io.splent_feature_auth.models import User
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_post.models import Post

FORM = {"title": "Written in the panel", "content": "<p>Body</p>", "status": "draft"}

ORIGINAL_TITLE = "A post of the panel"


def _titles():
    return sorted(p.title for p in Post.query.all())


def _created(post_id):
    return _titles() == sorted([ORIGINAL_TITLE, FORM["title"]])


def _edited(post_id):
    return db.session.get(Post, post_id).title == FORM["title"]


def _deleted(post_id):
    return db.session.get(Post, post_id) is None


# Every admin route of the feature, what a panel account gets back and, for
# a POST, what it must have changed. The id in a rule is replaced with a
# real post. test_every_route_is_classified keeps the list complete, so a new
# route cannot skip these checks.
ADMIN_ENDPOINTS = [
    ("GET", "/admin/posts", 200, None),
    ("GET", "/admin/posts/new", 200, None),
    ("POST", "/admin/posts/new", 302, _created),
    ("GET", "/admin/posts/<int:post_id>/edit", 200, None),
    ("POST", "/admin/posts/<int:post_id>/edit", 302, _edited),
    ("GET", "/admin/posts/<int:post_id>/preview", 200, None),
    ("POST", "/admin/posts/<int:post_id>/delete", 302, _deleted),
]

# Every other rule the feature serves, open to everyone. The index and the
# permalink follow the product's POST_INDEX_PATH and POST_PERMALINK, so they
# are filled in from its configuration.
PUBLIC_ENDPOINTS = [
    ("GET", "{index}"),
    ("GET", "{index}/category/<slug>"),
    ("GET", "{permalink}"),
    ("GET", "/post/<subfolder>/<path:filename>"),
]


def _ids(endpoint):
    method, rule, *_ = endpoint
    return f"{method} {rule}"


def _account(test_client, email, role):
    with test_client.application.app_context():
        user = UserRepository().create(
            email=email, password="analytical", active=True, role=role
        )
        return user.id


def _sign_in_as(test_client, user_id):
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def _sign_in(test_client, role):
    _sign_in_as(test_client, _account(test_client, f"{role}-post@example.com", role))


def _post(test_client):
    with test_client.application.app_context():
        post = Post(title=ORIGINAL_TITLE, slug="a-post-of-the-panel", status="draft")
        db.session.add(post)
        db.session.commit()
        return post.id


def _call(test_client, method, rule):
    """Send the request against a fresh post and return it with the post's id."""
    post_id = _post(test_client)
    url = re.sub(r"<[^>]+>", str(post_id), rule)
    if method == "POST":
        return test_client.post(url, data=FORM), post_id
    return test_client.get(url), post_id


def _sidebar_link(test_client, user_id):
    from splent_io.splent_feature_post.hooks import post_admin_link

    with test_client.application.test_request_context():
        login_user(db.session.get(User, user_id))
        return post_admin_link()


@pytest.fixture
def access_policy(monkeypatch):
    """register_access_policy on an empty registry, put back after the test.

    The policies other features registered at startup come back untouched.
    """
    from splent_framework.decorators import decorators

    monkeypatch.setattr(decorators, "_policies", {})
    return register_access_policy


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_anonymous_is_sent_to_log_in(test_client, endpoint):
    method, rule, *_ = endpoint
    response, _post_id = _call(test_client, method, rule)
    assert response.status_code == 302
    assert "login" in response.headers["Location"]
    with test_client.application.app_context():
        assert _titles() == [ORIGINAL_TITLE]


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_a_plain_account_is_refused(test_client, endpoint):
    method, rule, *_ = endpoint
    _sign_in(test_client, "user")
    response, _post_id = _call(test_client, method, rule)
    assert response.status_code == 403
    with test_client.application.app_context():
        # Nothing was written, edited or removed on the way to the 403.
        assert _titles() == [ORIGINAL_TITLE]


@pytest.mark.parametrize("role", ["staff", "admin"])
@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_a_panel_account_gets_in(test_client, endpoint, role):
    method, rule, expected, changed = endpoint
    _sign_in(test_client, role)
    response, post_id = _call(test_client, method, rule)
    assert response.status_code == expected
    if expected == 302:
        assert "login" not in response.headers["Location"]
    if changed is not None:
        with test_client.application.app_context():
            assert changed(post_id)


def test_every_route_is_classified(test_app):
    """A new route of any kind fails here until it joins one of the two lists."""
    from splent_io.splent_feature_post import (
        DEFAULT_PERMALINK,
        _index_path,
        _permalink_to_rule,
    )

    package = "splent_io.splent_feature_post"
    served = set()
    for rule in test_app.url_map.iter_rules():
        module = getattr(test_app.view_functions[rule.endpoint], "__module__", "")
        if (
            rule.endpoint.startswith("post.")
            or module == package
            or module.startswith(package + ".")
        ):
            for method in rule.methods - {"HEAD", "OPTIONS"}:
                served.add((method, rule.rule))

    configured = {
        "index": _index_path(test_app),
        "permalink": _permalink_to_rule(
            test_app.config.get("POST_PERMALINK", DEFAULT_PERMALINK)
        ),
    }
    gated = {(method, rule) for method, rule, *_ in ADMIN_ENDPOINTS}
    public = {(method, rule.format(**configured)) for method, rule in PUBLIC_ENDPOINTS}
    assert all(rule.startswith("/admin") for _, rule in gated)
    assert not any(rule.startswith("/admin") for _, rule in public)
    assert sorted(served - gated - public) == [], "classify these routes"
    assert sorted((gated | public) - served) == [], "these routes are gone"


@pytest.mark.parametrize(
    "role, shown", [("user", False), ("staff", True), ("admin", True)]
)
def test_the_sidebar_link_is_only_for_the_panel(test_client, role, shown):
    user_id = _account(test_client, f"sidebar-{role}-post@example.com", role)
    assert ("/admin/posts" in _sidebar_link(test_client, user_id)) is shown


def test_an_access_policy_decides_for_the_screens_and_the_link(
    test_client, access_policy
):
    editor_id = _account(test_client, "editor-post@example.com", "user")
    staff_id = _account(test_client, "staff-kept-out-post@example.com", "staff")

    def blog_editors(user, endpoint, view_args):
        if user.id == editor_id:
            return True
        if user.id == staff_id:
            return False
        return None

    access_policy("post.admin", blog_editors)

    # A plain account the policy lets in opens the screen and sees the link.
    assert "/admin/posts" in _sidebar_link(test_client, editor_id)
    _sign_in_as(test_client, editor_id)
    assert test_client.get("/admin/posts").status_code == 200

    # A staff account the policy refuses gets 403 and no link.
    assert _sidebar_link(test_client, staff_id) == ""
    _sign_in_as(test_client, staff_id)
    assert test_client.get("/admin/posts").status_code == 403
