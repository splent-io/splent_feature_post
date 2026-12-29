"""A save the form refuses keeps what was typed, and the notices are in the
reader's language (splent_framework.admin.Panel)."""

import pytest

from splent_framework.db import db
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_post.models import Category, Post


@pytest.fixture
def admin(test_client, no_access_policies):
    with test_client.application.app_context():
        user_id = (
            UserRepository()
            .create(
                email="screens-post@example.com",
                password="analytical",
                active=True,
                role="admin",
            )
            .id
        )
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True
    return test_client


def _notices(client):
    with client.session_transaction() as session:
        return [text for _kind, text in session.pop("_flashes", [])]


def test_adding_editing_and_removing(admin):
    form = {"title": "First", "content": "Written", "order": "2"}
    assert admin.post("/admin/posts/new", data=form).status_code == 302
    (added,) = _notices(admin)
    assert "First" in added
    with admin.application.app_context():
        item = Post.query.one()
        item_id = item.id
        assert (item.title, item.content, item.order) == ("First", "Written", 2)
    path = f"/admin/posts/{item_id}"
    assert "Written" in admin.get(path + "/edit").get_data(as_text=True)
    admin.post(path + "/edit", data={**form, "title": "Second"})
    with admin.application.app_context():
        assert db.session.get(Post, item_id).title == "Second"
    admin.post(path + "/delete")
    with admin.application.app_context():
        assert Post.query.count() == 0
    updated, removed = _notices(admin)
    assert "Second" in updated and "Second" in removed


@pytest.mark.parametrize("screen", ["new", "edit"])
def test_a_refused_save_keeps_what_was_typed(admin, screen):
    with admin.application.app_context():
        item = Post(title="Stored", slug="stored")
        db.session.add(item)
        db.session.commit()
        path = f"{item.id}/edit" if screen == "edit" else "new"

    response = admin.post(
        f"/admin/posts/{path}", data={"title": "", "content": "Typed at length"}
    )

    assert response.status_code == 400
    assert "Typed at length" in response.get_data(as_text=True)
    with admin.application.app_context():
        assert Post.query.one().title == "Stored"


def test_a_draft_stays_a_draft_and_a_refusal_keeps_its_categories(admin):
    with admin.application.app_context():
        news = Category(name="News", slug="news")
        draft = Post(title="Draft", slug="draft", status="draft")
        db.session.add_all([news, draft])
        db.session.commit()
        news_id, draft_id = news.id, draft.id
    path = f"/admin/posts/{draft_id}/edit"
    admin.post(path, data={"title": "Draft", "categories": news_id})
    with admin.application.app_context():
        draft = db.session.get(Post, draft_id)
        assert draft.status == "draft"
        assert [category.name for category in draft.categories] == ["News"]

    page = admin.post(path, data={"title": "", "categories": news_id})
    assert f'id="category-{news_id}" checked' in page.get_data(as_text=True)


def test_save_and_preview_opens_the_preview(admin):
    answer = admin.post(
        "/admin/posts/new", data={"title": "Hello", "action": "preview"}
    )
    with admin.application.app_context():
        post_id = Post.query.one().id
    assert answer.location.endswith(f"/admin/posts/{post_id}/preview")
