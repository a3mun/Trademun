from types import SimpleNamespace

import pytest
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient

from api import deps


class _TrackedSession:
    def __init__(self):
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.closed = True


def _credentials():
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials="valid-token")


def test_detached_dependency_closes_session_before_stream_generator(monkeypatch):
    tracked = _TrackedSession()
    user = SimpleNamespace(is_admin=True)
    monkeypatch.setattr(deps.settings, "ENFORCE_AUTH", True)
    monkeypatch.setattr(deps, "Session", lambda _engine: tracked)
    monkeypatch.setattr(deps, "get_current_user", lambda _credentials, _session: user)

    app = FastAPI()

    @app.get("/stream")
    def stream(_user=Depends(deps.require_access_detached)):
        def generate():
            assert tracked.closed
            yield "data: ready\\n\\n"

        return StreamingResponse(generate(), media_type="text/event-stream")

    with TestClient(app) as client:
        response = client.get("/stream", headers={"Authorization": "Bearer valid-token"})

    assert response.status_code == 200
    assert response.text == "data: ready\\n\\n"
    assert tracked.closed


def test_detached_dependency_rejects_invalid_or_revoked_token(monkeypatch):
    tracked = _TrackedSession()
    monkeypatch.setattr(deps.settings, "ENFORCE_AUTH", True)
    monkeypatch.setattr(deps, "Session", lambda _engine: tracked)

    def reject(_credentials, _session):
        raise HTTPException(status_code=401, detail="invalid token")

    monkeypatch.setattr(deps, "get_current_user", reject)
    with pytest.raises(HTTPException) as error:
        deps.require_access_detached(_credentials())

    assert error.value.status_code == 401
    assert tracked.closed


def test_authenticated_user_dependency_closes_session_before_returning_user(monkeypatch):
    tracked = _TrackedSession()
    user = SimpleNamespace(is_admin=True)
    monkeypatch.setattr(deps, "Session", lambda _engine: tracked)
    monkeypatch.setattr(deps, "get_current_user", lambda _credentials, _session: user)

    assert deps.get_current_user_detached(_credentials()) is user
    assert tracked.closed


def test_standard_access_dependency_closes_session_before_returning_user(monkeypatch):
    tracked = _TrackedSession()
    user = SimpleNamespace(is_admin=True)
    monkeypatch.setattr(deps.settings, "ENFORCE_AUTH", True)
    monkeypatch.setattr(deps, "Session", lambda _engine: tracked)
    monkeypatch.setattr(deps, "get_current_user", lambda _credentials, _session: user)

    assert deps.require_access(_credentials()) is user
    assert tracked.closed


def test_detached_dependency_rejects_expired_subscription(monkeypatch):
    tracked = _TrackedSession()
    user = SimpleNamespace(is_admin=False)
    monkeypatch.setattr(deps.settings, "ENFORCE_AUTH", True)
    monkeypatch.setattr(deps, "Session", lambda _engine: tracked)
    monkeypatch.setattr(deps, "get_current_user", lambda _credentials, _session: user)
    monkeypatch.setattr(deps, "user_has_access", lambda _user, _session: False)

    with pytest.raises(HTTPException) as error:
        deps.require_access_detached(_credentials())

    assert error.value.status_code == 403
    assert tracked.closed
