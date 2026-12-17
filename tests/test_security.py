from datetime import datetime, timedelta
from http import HTTPStatus
from zoneinfo import ZoneInfo

from jwt import decode, encode
from sqlalchemy import select

from user_auth_api import security
from user_auth_api.models import RefreshToken
from user_auth_api.security import (
    create_access_token,
    create_refresh_token,
)
from user_auth_api.settings import settings


def test_create_access_token():
    data = {"test": "test"}
    token = create_access_token(data)

    decoded = decode(
        token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
    )

    assert decoded["test"] == data["test"]
    assert decoded["type"] == "access"
    assert "exp" in decoded


def test_create_refresh_token(session, user):
    token = create_refresh_token(session, user)
    session.commit()

    decoded = decode(
        token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
    )
    db_token = session.scalar(select(RefreshToken))

    assert decoded["sub"] == str(user.id)
    assert decoded["type"] == "refresh"
    assert decoded["jti"] == db_token.jti
    assert db_token.user_id == user.id
    assert not db_token.revoked


def test_invalid_token_returns_401(client):
    response = client.delete(
        "/users/1", headers={"Authorization": "Bearer token-invalido"}
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json() == {"detail": "Could not validate credentials"}


def test_token_without_sub_returns_401(client):
    data = {"no-email": "test"}
    token = create_access_token(data)

    response = client.delete(
        "/users/1",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json() == {"detail": "Could not validate credentials"}


def test_token_for_missing_user_returns_401(client):
    data = {"sub": "999"}
    token = create_access_token(data)

    response = client.delete(
        "/users/1",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json() == {"detail": "Could not validate credentials"}


def test_expired_token_returns_401(client, user):
    expired = datetime.now(tz=ZoneInfo("UTC")) - timedelta(minutes=1)
    token = encode(
        {"sub": str(user.id), "exp": expired},
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )

    response = client.delete(
        f"/users/{user.id}",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json() == {"detail": "Could not validate credentials"}


def test_refresh_token_returns_new_tokens(client, user):
    tokens = client.post(
        "/token",
        data={"username": user.email, "password": user.clean_password},
    ).json()

    response = client.post(
        "/token/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    new_tokens = response.json()

    assert response.status_code == HTTPStatus.OK
    assert new_tokens["token_type"] == "bearer"
    assert "refresh_token" in new_tokens

    users = client.get(
        "/users/",
        headers={"Authorization": f"Bearer {new_tokens['access_token']}"},
    )
    assert users.status_code == HTTPStatus.OK


def test_refresh_with_access_token_returns_401(client, token):
    response = client.post("/token/refresh", json={"refresh_token": token})

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json() == {"detail": "Could not validate credentials"}


def test_refresh_with_invalid_token_returns_401(client):
    response = client.post(
        "/token/refresh", json={"refresh_token": "token-invalido"}
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json() == {"detail": "Could not validate credentials"}


def test_refresh_token_on_protected_route_returns_401(client, session, user):
    refresh = create_refresh_token(session, user)

    response = client.get(
        "/users/", headers={"Authorization": f"Bearer {refresh}"}
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json() == {"detail": "Could not validate credentials"}


def test_login_with_unknown_email_still_verifies_password(client, monkeypatch):
    calls = []
    original = security.verify_password

    def spy(*args):
        calls.append(args)
        return original(*args)

    monkeypatch.setattr(security, "verify_password", spy)

    response = client.post(
        "/token",
        data={"username": "naoexiste@test.com", "password": "senha1234"},
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert calls == [("senha1234", security.DUMMY_PASSWORD_HASH)]


def test_token_with_non_numeric_sub_returns_401(client):
    token = create_access_token({"sub": "teste@test.com"})

    response = client.get(
        "/users/", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json() == {"detail": "Could not validate credentials"}


def test_token_stays_valid_after_email_change(client, user, token):
    headers = {"Authorization": f"Bearer {token}"}
    client.put(
        f"/users/{user.id}",
        headers=headers,
        json={
            "username": user.username,
            "email": "novoemail@test.com",
            "password": "senha1234",
        },
    )

    response = client.get("/users/", headers=headers)

    assert response.status_code == HTTPStatus.OK
