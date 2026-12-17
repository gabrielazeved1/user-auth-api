from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select

from user_auth_api.database import SessionDep
from user_auth_api.models import User
from user_auth_api.schemas import RefreshTokenRequest, Token
from user_auth_api.security import (
    get_user_from_token,
    issue_tokens,
    verify_password,
)

router = APIRouter(tags=["auth"])


@router.post("/token", response_model=Token)
def login_for_access_token(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: SessionDep,
) -> dict[str, str]:
    user = session.scalar(select(User).where(User.email == form_data.username))

    if not user:
        raise HTTPException(
            status_code=HTTPStatus.UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    if not verify_password(form_data.password, user.password):
        raise HTTPException(
            status_code=HTTPStatus.UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    return issue_tokens(user)


@router.post("/token/refresh", response_model=Token)
def refresh_access_token(
    body: RefreshTokenRequest, session: SessionDep
) -> dict[str, str]:
    user = get_user_from_token(session, body.refresh_token, "refresh")

    return issue_tokens(user)
