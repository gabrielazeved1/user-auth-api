from datetime import datetime, timedelta
from http import HTTPStatus
from zoneinfo import ZoneInfo

from jwt import encode

from user_auth_api.settings import settings


def login(client, user):
    return client.post(
        "/token",
        data={"username": user.email, "password": user.clean_password},
    ).json()


def refresh(client, refresh_token):
    return client.post("/token/refresh", json={"refresh_token": refresh_token})


def test_refresh_rotates_token(client, user):
    old = login(client, user)["refresh_token"]

    first = refresh(client, old)
    second = refresh(client, first.json()["refresh_token"])

    assert first.status_code == HTTPStatus.OK
    assert second.status_code == HTTPStatus.OK


def test_used_refresh_token_cannot_be_reused(client, user):
    old = login(client, user)["refresh_token"]
    refresh(client, old)

    response = refresh(client, old)

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json() == {"detail": "Could not validate credentials"}


def test_reuse_of_revoked_token_revokes_all_sessions(client, user):
    stolen = login(client, user)["refresh_token"]
    other_session = login(client, user)["refresh_token"]
    current = refresh(client, stolen).json()["refresh_token"]

    refresh(client, stolen)

    assert refresh(client, current).status_code == HTTPStatus.UNAUTHORIZED
    assert (
        refresh(client, other_session).status_code == HTTPStatus.UNAUTHORIZED
    )


def test_refresh_with_unknown_jti_returns_401(client, user):
    expire = datetime.now(tz=ZoneInfo("UTC")) + timedelta(days=1)
    token = encode(
        {
            "sub": str(user.id),
            "jti": "desconhecido",
            "exp": expire,
            "type": "refresh",
        },
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )

    response = refresh(client, token)

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json() == {"detail": "Could not validate credentials"}


def test_logout_revokes_refresh_token(client, user):
    token = login(client, user)["refresh_token"]

    response = client.post("/logout", json={"refresh_token": token})

    assert response.status_code == HTTPStatus.NO_CONTENT
    assert refresh(client, token).status_code == HTTPStatus.UNAUTHORIZED


def test_logout_keeps_other_sessions(client, user):
    token = login(client, user)["refresh_token"]
    other_session = login(client, user)["refresh_token"]

    client.post("/logout", json={"refresh_token": token})

    assert refresh(client, other_session).status_code == HTTPStatus.OK


def test_logout_with_invalid_token_returns_401(client):
    response = client.post("/logout", json={"refresh_token": "invalido"})

    assert response.status_code == HTTPStatus.UNAUTHORIZED


def update_password(client, user, password):
    access = login(client, user)["access_token"]
    client.put(
        f"/users/{user.id}",
        headers={"Authorization": f"Bearer {access}"},
        json={
            "username": user.username,
            "email": user.email,
            "password": password,
        },
    )


def test_password_change_revokes_sessions(client, user):
    token = login(client, user)["refresh_token"]

    update_password(client, user, "novasenha123")

    assert refresh(client, token).status_code == HTTPStatus.UNAUTHORIZED


def test_update_with_same_password_keeps_sessions(client, user):
    token = login(client, user)["refresh_token"]

    update_password(client, user, user.clean_password)

    assert refresh(client, token).status_code == HTTPStatus.OK
