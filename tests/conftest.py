import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nafes.app import create_app  # noqa: E402
from nafes import db as dbm, auth  # noqa: E402


class Client:
    """عميل اختبار يدير ملف الارتباط ورمز CSRF."""

    def __init__(self, app):
        self.app = app
        self.c = app.test_client()
        self.csrf = None
        self.user = None

    def login(self, username, password):
        r = self.c.post("/api/auth/login", json={"username": username, "password": password})
        if r.status_code == 200:
            self.csrf = r.get_json()["csrf"]
            self.user = r.get_json()["user"]
        return r

    def _h(self, extra=None):
        h = {"X-CSRF-Token": self.csrf} if self.csrf else {}
        h.update(extra or {})
        return h

    def get(self, url, **kw):
        return self.c.get(url, headers=self._h(kw.pop("headers", None)), **kw)

    def post(self, url, json=None, **kw):
        return self.c.post(url, json=json, headers=self._h(kw.pop("headers", None)), **kw)

    def patch(self, url, json=None, **kw):
        return self.c.patch(url, json=json, headers=self._h(kw.pop("headers", None)), **kw)

    def delete(self, url, **kw):
        return self.c.delete(url, headers=self._h(kw.pop("headers", None)), **kw)


def make_admin(app, username="admin", password="Admin12345"):
    c = dbm.connect(app.config["DB_PATH"])
    r = dbm.Repo(c, None)
    if not c.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
        auth.create_user(r, username, password, "مسؤول نافس (اختبار)", "naafes_admin")
    c.close()


@pytest.fixture()
def app(tmp_path):
    a = create_app(data_dir=str(tmp_path / "data"), testing=True)
    make_admin(a)
    return a


@pytest.fixture()
def admin(app):
    cl = Client(app)
    assert cl.login("admin", "Admin12345").status_code == 200
    return cl


def new_client(app):
    return Client(app)
