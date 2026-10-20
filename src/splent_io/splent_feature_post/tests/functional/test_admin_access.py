"""Only the panel's accounts manage the posts.

The admin screens only asked for a login, so any registered account could
write, publish and delete posts and preview the drafts, and the sidebar
offered the link to everyone. Staff and admins get in, a plain account gets
403 and an anonymous visitor is sent to log in.
"""

import re

import pytest
from flask_login import login_user

from splent_framework.db import db
from splent_io.splent_feature_auth.models import User
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_post.models import Post

# Every admin route of the feature and what a panel account gets back. The
# id in a rule is replaced with a real post. test_every_admin_route_is_listed
# keeps the list complete, so a new route cannot skip these checks.
ADMIN_ENDPOINTS = [
    ("GET", "/admin/posts", 200),
    ("GET", "/admin/posts/new", 200),
    ("POST", "/admin/posts/new", 302),
    ("GET", "/admin/posts/<int:post_id>/edit", 200),
    ("POST", "/admin/posts/<int:post_id>/edit", 302),
    ("GET", "/admin/posts/<int:post_id>/preview", 200),
    ("POST", "/admin/posts/<int:post_id>/delete", 302),
]

FORM = {"title": "Written in the panel", "content": "<p>Body</p>", "status": "draft"}

ORIGINAL_TITLE = "A post of the panel"


def _ids(endpoint):
    method, rule, _ = endpoint
    return f"{method} {rule}"


def _account(test_client, email, role):
    with test_client.application.app_context():
        user = UserRepository().create(
            email=email, password="analytical", active=True, role=role
        )
        return user.id


def _sign_in(test_client, role):
    user_id = _account(test_client, f"{role}-post@example.com", role)
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def _post(test_client):
    with test_client.application.app_context():
        post = Post(title=ORIGINAL_TITLE, slug="a-post-of-the-panel", status="draft")
        db.session.add(post)
        db.session.commit()
        return post.id


def _call(test_client, method, rule):
    url = re.sub(r"<[^>]+>", str(_post(test_client)), rule)
    if method == "POST":
        return test_client.post(url, data=FORM)
    return test_client.get(url)


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_anonymous_is_sent_to_log_in(test_client, endpoint):
    method, rule, _ = endpoint
    response = _call(test_client, method, rule)
    assert response.status_code == 302
    assert "login" in response.headers["Location"]


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_a_plain_account_is_refused(test_client, endpoint):
    method, rule, _ = endpoint
    _sign_in(test_client, "user")
    assert _call(test_client, method, rule).status_code == 403
    with test_client.application.app_context():
        # Nothing was written, edited or removed on the way to the 403.
        assert [p.title for p in Post.query.all()] == [ORIGINAL_TITLE]


@pytest.mark.parametrize("role", ["staff", "admin"])
@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_a_panel_account_gets_in(test_client, endpoint, role):
    method, rule, expected = endpoint
    _sign_in(test_client, role)
    response = _call(test_client, method, rule)
    assert response.status_code == expected
    if expected == 302:
        assert "login" not in response.headers["Location"]


def test_every_admin_route_is_listed(test_app):
    served = {
        (method, rule.rule)
        for rule in test_app.url_map.iter_rules()
        if rule.endpoint.startswith("post.") and rule.rule.startswith("/admin")
        for method in rule.methods - {"HEAD", "OPTIONS"}
    }
    assert served == {(method, rule) for method, rule, _ in ADMIN_ENDPOINTS}


@pytest.mark.parametrize(
    "role, shown", [("user", False), ("staff", True), ("admin", True)]
)
def test_the_sidebar_link_is_only_for_the_panel(test_client, role, shown):
    from splent_io.splent_feature_post.hooks import post_admin_link

    user_id = _account(test_client, f"sidebar-{role}-post@example.com", role)
    with test_client.application.test_request_context():
        login_user(db.session.get(User, user_id))
        assert ("/admin/posts" in post_admin_link()) is shown
