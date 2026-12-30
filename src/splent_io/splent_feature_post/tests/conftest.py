from splent_framework.fixtures.fixtures import *  # noqa: F401,F403

import pytest

from splent_framework.db import db


@pytest.fixture(scope="function")
def logged_in_client(test_client):
    """A test client authenticated as a fresh editor user.

    The post admin screens are for the panel's roles, so the editor is a
    staff account. The active product always ships auth (the admin panel is
    mandatory), so the user is created directly, the way the sibling
    features' test suites do.
    """
    from splent_io.splent_feature_auth.models import User

    email = "post-editor@example.com"
    with test_client.application.app_context():
        user = User.query.filter_by(email=email).first()
        if user is None:
            user = User(email=email, active=True)
            user.set_password("1234")
            db.session.add(user)
        user.role = "staff"
        db.session.commit()

    test_client.post(
        "/login",
        data={"email": email, "password": "1234"},
        follow_redirects=True,
    )
    return test_client


@pytest.fixture(autouse=True)
def site_in_english(request, monkeypatch):
    """The site speaks English, the language these tests assert, whatever the
    product they run in speaks. A test that reads another one asks for it."""
    if not {"test_app", "test_client", "test_client_module"} & set(
        request.fixturenames
    ):
        return
    config = request.getfixturevalue("test_app").config
    supported = list(config.get("BABEL_SUPPORTED_LOCALES") or ["en"])
    if "en" not in supported:
        monkeypatch.setitem(config, "BABEL_SUPPORTED_LOCALES", [*supported, "en"])
    monkeypatch.setitem(config, "BABEL_DEFAULT_LOCALE", "en")
