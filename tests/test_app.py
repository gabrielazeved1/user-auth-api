from http import HTTPStatus

import pytest
from sqlalchemy import select

from user_auth_api.models import User
from user_auth_api.schemas import UserPublic


def test_health_check(client):
    response = client.get("/health")

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"status": "ok"}


def test_create_user(client):
    response = client.post(
        "/users/",
        json={
            "username": "alice",
            "email": "alice@example.com",
            "password": "senha1234",
        },
    )
    assert response.status_code == HTTPStatus.CREATED
    assert response.json() == {
        "username": "alice",
        "email": "alice@example.com",
        "id": 1,
    }


def test_read_users_without_token_returns_401(client):
    response = client.get("/users/")

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json() == {"detail": "Not authenticated"}


def test_read_users(client, user, token):
    user_schema = UserPublic.model_validate(user).model_dump()
    response = client.get(
        "/users/", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"users": [user_schema]}


def test_update_user(client, user, token):
    response = client.put(
        f"/users/{user.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "username": "bob",
            "email": "bob@example.com",
            "password": "mynewpassword",
        },
    )
    assert response.status_code == HTTPStatus.OK
    assert response.json() == {
        "username": "bob",
        "email": "bob@example.com",
        "id": user.id,
    }


def test_update_user_with_existing_username_returns_409(client, user, token):
    client.post(
        "/users",
        json={
            "username": "fausto",
            "email": "fausto@example.com",
            "password": "senha1234",
        },
    )

    response_update = client.put(
        f"/users/{user.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "username": "fausto",
            "email": "bob@example.com",
            "password": "mynewpassword",
        },
    )

    assert response_update.status_code == HTTPStatus.CONFLICT
    assert response_update.json() == {
        "detail": "Username or Email already exists"
    }


def test_delete_user(client, session, user, token):
    response = client.delete(
        f"/users/{user.id}",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"message": "User deleted"}
    assert session.scalar(select(User).where(User.id == user.id)) is None


def test_get_token(client, user):
    response = client.post(
        "/token",
        data={"username": user.email, "password": user.clean_password},
    )
    token = response.json()

    assert response.status_code == HTTPStatus.OK
    assert "access_token" in token
    assert "refresh_token" in token
    assert token["token_type"] == "bearer"


def test_create_user_with_existing_username_returns_409(client, user):
    response = client.post(
        "/users/",
        json={
            "username": user.username,
            "email": "novo@example.com",
            "password": "senha1234",
        },
    )

    assert response.status_code == HTTPStatus.CONFLICT
    assert response.json() == {"detail": "Username already exists"}


def test_create_user_with_existing_email_returns_409(client, user):
    response = client.post(
        "/users/",
        json={
            "username": "novo",
            "email": user.email,
            "password": "senha1234",
        },
    )

    assert response.status_code == HTTPStatus.CONFLICT
    assert response.json() == {"detail": "Email already exists"}


def test_update_user_changes_password(client, user, token):
    client.put(
        f"/users/{user.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "username": user.username,
            "email": user.email,
            "password": "novasenha",
        },
    )

    old = client.post(
        "/token",
        data={"username": user.email, "password": user.clean_password},
    )
    new = client.post(
        "/token",
        data={"username": user.email, "password": "novasenha"},
    )

    assert old.status_code == HTTPStatus.UNAUTHORIZED
    assert new.status_code == HTTPStatus.OK


def test_update_other_user_returns_403(client, other_user, token):
    response = client.put(
        f"/users/{other_user.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "username": "bob",
            "email": "bob@example.com",
            "password": "mynewpassword",
        },
    )

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json() == {"detail": "Not enough permissions"}


def test_delete_other_user_returns_403(client, other_user, token):
    response = client.delete(
        f"/users/{other_user.id}",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json() == {"detail": "Not enough permissions"}


def test_get_token_with_unknown_email_returns_401(client):
    response = client.post(
        "/token",
        data={"username": "naoexiste@test.com", "password": "senha1234"},
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json() == {"detail": "Incorrect email or password"}


def test_get_token_with_wrong_password_returns_401(client, user):
    response = client.post(
        "/token",
        data={"username": user.email, "password": "senhaerrada"},
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json() == {"detail": "Incorrect email or password"}


def test_create_user_with_short_password_returns_422(client):
    response = client.post(
        "/users/",
        json={
            "username": "alice",
            "email": "alice@example.com",
            "password": "curta",
        },
    )

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_update_user_with_short_password_returns_422(client, user, token):
    response = client.put(
        f"/users/{user.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "username": user.username,
            "email": user.email,
            "password": "curta",
        },
    )

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_read_users_with_pagination(client, user, other_user, token):
    headers = {"Authorization": f"Bearer {token}"}

    first = client.get("/users/?limit=1", headers=headers).json()
    second = client.get("/users/?skip=1&limit=1", headers=headers).json()

    assert [u["id"] for u in first["users"]] == [user.id]
    assert [u["id"] for u in second["users"]] == [other_user.id]


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "skip=-1"])
def test_read_users_with_invalid_pagination_returns_422(client, token, query):
    response = client.get(
        f"/users/?{query}", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


@pytest.mark.parametrize(
    "username", ["", "ab", "a" * 31, "com espaco", "alice!"]
)
def test_create_user_with_invalid_username_returns_422(client, username):
    response = client.post(
        "/users/",
        json={
            "username": username,
            "email": "alice@example.com",
            "password": "senha1234",
        },
    )

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_update_conflict_keeps_session_usable(client, user, other_user, token):
    headers = {"Authorization": f"Bearer {token}"}
    client.put(
        f"/users/{user.id}",
        headers=headers,
        json={
            "username": other_user.username,
            "email": user.email,
            "password": "senha1234",
        },
    )

    response = client.get("/users/", headers=headers)

    assert response.status_code == HTTPStatus.OK
    assert user.username == "Teste"
