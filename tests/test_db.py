from dataclasses import asdict
from datetime import datetime

from sqlalchemy import select

from user_auth_api.models import RefreshToken, User


def test_create_user_in_db(session, mock_db_time):
    with mock_db_time(model=User) as time:
        new_user = User(
            username="alice", password="secret", email="teste@test"
        )
        session.add(new_user)
        session.commit()

    user = session.scalar(select(User).where(User.username == "alice"))

    assert asdict(user) == {
        "id": 1,
        "username": "alice",
        "password": "secret",
        "email": "teste@test",
        "created_at": time,
        "updated_at": time,
        "refresh_tokens": [],
    }


def test_delete_user_removes_refresh_tokens(session, user):
    session.add(
        RefreshToken(
            jti="abc", user_id=user.id, expires_at=datetime(2030, 1, 1)
        )
    )
    session.commit()

    session.delete(user)
    session.commit()

    assert session.scalars(select(RefreshToken)).all() == []
