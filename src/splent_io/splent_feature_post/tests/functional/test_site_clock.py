"""The time typed in the editor is the one on the site's wall."""

from datetime import datetime

import pytest

from splent_framework.db import db
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_post.models import Post


def _signed_in(test_client):
    with test_client.application.app_context():
        user_id = (
            UserRepository()
            .create(
                email="clock@example.com",
                password="analytical",
                active=True,
                role="admin",
            )
            .id
        )
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


@pytest.fixture
def madrid(test_app, monkeypatch):
    monkeypatch.setitem(test_app.config, "TIMEZONE", "Europe/Madrid")


def test_a_post_for_ten_comes_out_at_ten(test_client, madrid):
    """It was kept as ten UTC, and came out at eleven, or at noon in summer."""
    _signed_in(test_client)
    test_client.post(
        "/admin/posts/new",
        data={"title": "At ten", "published_at": "2026-07-10T10:00"},
    )

    with test_client.application.app_context():
        post = Post.query.filter_by(title="At ten").one()
        assert post.published_at == datetime(2026, 7, 10, 8)
        post_id = post.id
    form = test_client.get(f"/admin/posts/{post_id}/edit").text
    assert 'value="2026-07-10T10:00"' in form


def test_a_date_that_is_not_one_publishes_nothing(test_client):
    _signed_in(test_client)
    answer = test_client.post(
        "/admin/posts/new", data={"title": "Someday", "published_at": "someday"}
    )

    assert answer.status_code == 400
    with test_client.application.app_context():
        assert db.session.query(Post).filter_by(title="Someday").count() == 0
