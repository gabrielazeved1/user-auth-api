from datetime import datetime, timedelta
from http import HTTPStatus
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from jwt import InvalidTokenError, decode, encode
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from user_auth_api.database import SessionDep
from user_auth_api.models import User
from user_auth_api.settings import settings

pwd_context = PasswordHash.recommended()
DUMMY_PASSWORD_HASH = pwd_context.hash("dummy-password")


def _create_token(
    data: dict, expires_delta: timedelta, token_type: str
) -> str:
    to_encode = data.copy()
    expire = datetime.now(tz=ZoneInfo("UTC")) + expires_delta
    to_encode.update({"exp": expire, "type": token_type})
    return encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_access_token(data: dict) -> str:
    return _create_token(
        data,
        timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        "access",
    )


def create_refresh_token(data: dict) -> str:
    return _create_token(
        data,
        timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        "refresh",
    )


def issue_tokens(user: User) -> dict[str, str]:
    data = {"sub": user.email}

    return {
        "access_token": create_access_token(data),
        "refresh_token": create_refresh_token(data),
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


def get_user_from_token(session: Session, token: str, token_type: str) -> User:
    credentials_exception = HTTPException(
        status_code=HTTPStatus.UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
    except InvalidTokenError:
        raise credentials_exception

    subject_email = payload.get("sub")

    if not subject_email or payload.get("type") != token_type:
        raise credentials_exception

    user = session.scalar(select(User).where(User.email == subject_email))

    if not user:
        raise credentials_exception

    return user


def get_current_user(
    session: SessionDep,
    token: Annotated[str, Depends(oauth2_scheme)],
) -> User:
    return get_user_from_token(session, token, "access")


CurrentUser = Annotated[User, Depends(get_current_user)]
