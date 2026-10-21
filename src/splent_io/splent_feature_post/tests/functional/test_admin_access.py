"""Only the panel's accounts manage the posts.

The admin screens only asked for a login, so any registered account could
write, publish and delete posts and preview the drafts, and the sidebar
offered the link to everyone. Staff and admins get in, a plain account gets
403 and an anonymous visitor is sent to log in, while the public blog and
its styles open without an account. Another feature can decide for these
screens with an access policy, and the sidebar link follows it.

Every test here runs without the access policies other features register at
startup, so the product's own policies cannot open or close these screens
behind the test's back. They come back when each test ends.
"""

import re
from datetime import datetime, timedelta

import pytest
from flask import Flask
from flask_login import login_user

from splent_framework.db import db
from splent_framework.decorators.decorators import register_access_policy
from splent_io.splent_feature_auth.models import User
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_post import post_bp
from splent_io.splent_feature_post.models import Category, Post

pytestmark = pytest.mark.usefixtures("no_access_policies")

PACKAGE = "splent_io.splent_feature_post"

# The start of every feature's package, a refiner's included.
FEATURE_PACKAGES = "splent_io.splent_feature_"

# A file the blueprint's assets route serves.
ASSET = {"subfolder": "css", "filename": "post.css"}

FORM = {"title": "Written in the panel", "content": "<p>Body</p>", "status": "draft"}

ORIGINAL_TITLE = "A post of the panel"
ORIGINAL_SLUG = "a-post-of-the-panel"

# A post every visitor may read, filed under a category of the same slug.
PUBLIC_TITLE = "Open to every visitor"
PUBLIC_SLUG = "open-to-every-visitor"


def _titles():
    return sorted(p.title for p in Post.query.all())


def _untouched():
    """Only the panel's draft is there, as it was written."""
    return [(p.title, p.slug, p.status) for p in Post.query.all()] == [
        (ORIGINAL_TITLE, ORIGINAL_SLUG, "draft")
    ]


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

# Every other rule the feature serves, open to everyone, what a visitor
# without an account gets back and the text the page shows, if any. The
# index and the permalink follow the product's POST_INDEX_PATH and
# POST_PERMALINK, so they are filled in from its configuration. The assets
# route is the framework's and serves the blog's styles to every visitor.
PUBLIC_ENDPOINTS = [
    ("GET", "{index}", 200, PUBLIC_TITLE),
    ("GET", "{index}/category/<slug>", 200, PUBLIC_TITLE),
    ("GET", "{permalink}", 200, PUBLIC_TITLE),
    ("GET", "/post/<subfolder>/<path:filename>", 200, None),
]


def _ids(endpoint):
    method, rule, *_ = endpoint
    return f"{method} {rule}"


def _configured(app):
    from splent_io.splent_feature_post import (
        DEFAULT_PERMALINK,
        _index_path,
        _permalink_to_rule,
    )

    return {
        "index": _index_path(app),
        "permalink": _permalink_to_rule(
            app.config.get("POST_PERMALINK", DEFAULT_PERMALINK)
        ),
    }


def _in_package(module):
    return module == PACKAGE or module.startswith(PACKAGE + ".")


def _served(app):
    """(method, rule) for every rule this feature serves.

    A rule counts when its endpoint is on this feature's blueprint or its
    view lives in this feature's package. The endpoint brings in the assets
    route, whose view is the framework's BaseBlueprint, and the module
    brings in the permalink, which the feature adds to the app outside the
    blueprint. A view from another feature's package is left out even on
    this blueprint. A refiner adds it through extends.routes, and its own
    suite classifies it.
    """
    served = set()
    for rule in app.url_map.iter_rules():
        module = getattr(app.view_functions[rule.endpoint], "__module__", "") or ""
        ours = rule.endpoint.startswith(post_bp.name + ".") or _in_package(module)
        refined = module.startswith(FEATURE_PACKAGES) and not _in_package(module)
        if ours and not refined:
            for method in rule.methods - {"HEAD", "OPTIONS"}:
                served.add((method, rule.rule))
    return served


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
        post = Post(title=ORIGINAL_TITLE, slug=ORIGINAL_SLUG, status="draft")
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


def _public_call(test_client, method, rule):
    """Send the request for a post published yesterday, in its category."""
    published_at = datetime.utcnow() - timedelta(days=1)
    with test_client.application.app_context():
        category = Category(name="Open", slug=PUBLIC_SLUG)
        post = Post(
            title=PUBLIC_TITLE,
            slug=PUBLIC_SLUG,
            status="published",
            published_at=published_at,
            categories=[category],
        )
        db.session.add(post)
        db.session.commit()
    values = {
        "year": f"{published_at.year}",
        "month": f"{published_at.month:02d}",
        "day": f"{published_at.day:02d}",
        "slug": PUBLIC_SLUG,
        **ASSET,
    }
    url = re.sub(
        r"<(?:[^:>]+:)?([^>]+)>",
        lambda match: values[match.group(1)],
        rule.format(**_configured(test_client.application)),
    )
    return test_client.open(url, method=method)


def _sidebar_link(test_client, user_id):
    from splent_io.splent_feature_post.hooks import post_admin_link

    with test_client.application.test_request_context():
        login_user(db.session.get(User, user_id))
        return post_admin_link()


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_anonymous_is_sent_to_log_in(test_client, endpoint):
    method, rule, *_ = endpoint
    response, _post_id = _call(test_client, method, rule)
    assert response.status_code == 302
    assert "login" in response.headers["Location"]
    with test_client.application.app_context():
        assert _untouched()


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_a_plain_account_is_refused(test_client, endpoint):
    method, rule, *_ = endpoint
    _sign_in(test_client, "user")
    response, _post_id = _call(test_client, method, rule)
    assert response.status_code == 403
    with test_client.application.app_context():
        # Nothing was written, edited or removed on the way to the 403.
        assert _untouched()


@pytest.mark.parametrize("role", ["staff", "admin"])
@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_a_panel_account_gets_in(test_client, endpoint, role):
    method, rule, expected, changed = endpoint
    _sign_in(test_client, role)
    response, post_id = _call(test_client, method, rule)
    assert response.status_code == expected
    if expected == 302:
        assert "login" not in response.headers["Location"]
    with test_client.application.app_context():
        if changed is None:
            # A GET only reads, the preview of a draft included.
            assert _untouched()
        else:
            assert changed(post_id)


@pytest.mark.parametrize("endpoint", PUBLIC_ENDPOINTS, ids=_ids)
def test_a_public_route_opens_without_an_account(test_client, endpoint):
    method, rule, expected, shown = endpoint
    response = _public_call(test_client, method, rule)
    assert response.status_code == expected
    if shown is not None:
        assert shown in response.get_data(as_text=True)


def test_every_route_is_classified(test_app):
    """A new route of any kind fails here until it joins one of the two lists."""
    configured = _configured(test_app)
    served = _served(test_app)
    gated = {(method, rule) for method, rule, *_ in ADMIN_ENDPOINTS}
    public = {
        (method, rule.format(**configured)) for method, rule, *_ in PUBLIC_ENDPOINTS
    }
    assert all(rule.startswith("/admin") for _, rule in gated)
    assert not any(rule.startswith("/admin") for _, rule in public)
    assert sorted(served - gated - public) == [], "classify these routes"
    assert sorted((gated | public) - served) == [], "these routes are gone"


@pytest.mark.usefixtures("test_app")
def test_a_view_a_refiner_adds_is_left_to_its_own_suite():
    """A view from another feature's package on this blueprint is left out.

    The refiner's package starts as this one does, as a refiner's often
    does, so only this package and its modules count as the feature's own.
    The feature's views and the assets route stay in.
    """
    app = Flask(__name__)
    app.register_blueprint(post_bp)

    def refined():
        return ""

    refined.__module__ = PACKAGE + "_refined.routes"
    app.add_url_rule("/admin/posts/refined", f"{post_bp.name}.refined", refined)
    served = _served(app)
    assert ("GET", "/admin/posts/refined") not in served
    assert ("GET", "/admin/posts") in served
    assert ("GET", "/post/<subfolder>/<path:filename>") in served


@pytest.mark.parametrize(
    "role, shown", [("user", False), ("staff", True), ("admin", True)]
)
def test_the_sidebar_link_is_only_for_the_panel(test_client, role, shown):
    user_id = _account(test_client, f"sidebar-{role}-post@example.com", role)
    assert ("/admin/posts" in _sidebar_link(test_client, user_id)) is shown


def test_an_access_policy_decides_for_the_screens_and_the_link(
    test_client, no_access_policies
):
    editor_id = _account(test_client, "editor-post@example.com", "user")
    staff_id = _account(test_client, "staff-kept-out-post@example.com", "staff")
    preview = f"/admin/posts/{_post(test_client)}/preview"

    def blog_editors(user, endpoint, view_args):
        if user.id == editor_id:
            return True
        if user.id == staff_id:
            return False
        return None

    # Registered inside no_access_policies, so it goes when the test ends and
    # the policies other features registered at startup come back.
    register_access_policy("post.admin", blog_editors)

    # A plain account the policy lets in sees the link and opens the screen
    # and the preview of a draft.
    assert "/admin/posts" in _sidebar_link(test_client, editor_id)
    _sign_in_as(test_client, editor_id)
    assert test_client.get("/admin/posts").status_code == 200
    assert test_client.get(preview).status_code == 200

    # A staff account the policy refuses gets no link, and 403 on both.
    assert _sidebar_link(test_client, staff_id) == ""
    _sign_in_as(test_client, staff_id)
    assert test_client.get("/admin/posts").status_code == 403
    assert test_client.get(preview).status_code == 403
