from datetime import datetime, timedelta
from http import HTTPStatus
from typing import Annotated
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from jwt import InvalidTokenError, decode, encode
from pwdlib import PasswordHash
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from user_auth_api.database import SessionDep
from user_auth_api.models import RefreshToken, User
from user_auth_api.settings import settings

pwd_context = PasswordHash.recommended()
DUMMY_PASSWORD_HASH = pwd_context.hash("dummy-password")


def _now() -> datetime:
    return datetime.now(tz=ZoneInfo("UTC"))


def _encode_token(data: dict, expire: datetime, token_type: str) -> str:
    payload = {**data, "exp": expire, "type": token_type}
    return encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_access_token(data: dict) -> str:
    expire = _now() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return _encode_token(data, expire, "access")


def create_refresh_token(session: Session, user: User) -> str:
    jti = uuid4().hex
    expire = _now() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    session.add(RefreshToken(jti=jti, user_id=user.id, expires_at=expire))
    return _encode_token({"sub": str(user.id), "jti": jti}, expire, "refresh")


def issue_tokens(session: Session, user: User) -> dict[str, str]:
    refresh_token = create_refresh_token(session, user)
    session.commit()

    return {
        "access_token": create_access_token({"sub": str(user.id)}),
        "refresh_token": refresh_token,
        "token_type": "bearer",
    }


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def authenticate_user(
    session: Session, email: str, password: str
) -> User | None:
    user = session.scalar(select(User).where(User.email == email))

    if not user:
        # mantém o tempo de resposta igual para emails inexistentes
        verify_password(password, DUMMY_PASSWORD_HASH)
        return None

    if not verify_password(password, user.password):
        return None

    return user


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")


def _credentials_exception() -> HTTPException:
    return HTTPException(
        status_code=HTTPStatus.UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def decode_token(token: str, token_type: str) -> dict:
    try:
        payload = decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
    except InvalidTokenError:
        raise _credentials_exception()

    if payload.get("type") != token_type:
        raise _credentials_exception()

    if not payload.get("sub", "").isdigit():
        raise _credentials_exception()

    return payload


def get_current_user(
    session: SessionDep,
    token: Annotated[str, Depends(oauth2_scheme)],
) -> User:
    payload = decode_token(token, "access")
    user = session.get(User, int(payload["sub"]))

    if not user:
        raise _credentials_exception()

    return user


def _get_refresh_token(session: Session, token: str) -> RefreshToken:
    payload = decode_token(token, "refresh")
    db_token = session.scalar(
        select(RefreshToken).where(RefreshToken.jti == payload.get("jti"))
    )

    if not db_token:
        raise _credentials_exception()

    return db_token


def revoke_user_refresh_tokens(session: Session, user_id: int) -> None:
    session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id)
        .values(revoked=True)
    )


def revoke_refresh_token(session: Session, token: str) -> None:
    db_token = _get_refresh_token(session, token)
    db_token.revoked = True
    session.commit()


def rotate_refresh_token(session: Session, token: str) -> User:
    db_token = _get_refresh_token(session, token)

    if db_token.revoked:
        # reuso de token revogado indica vazamento: derruba todas as sessões
        revoke_user_refresh_tokens(session, db_token.user_id)
        session.commit()
        raise _credentials_exception()

    db_token.revoked = True

    return session.get_one(User, db_token.user_id)


CurrentUser = Annotated[User, Depends(get_current_user)]
