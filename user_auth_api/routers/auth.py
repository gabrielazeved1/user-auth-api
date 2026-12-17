from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm

from user_auth_api.database import SessionDep
from user_auth_api.schemas import RefreshTokenRequest, Token
from user_auth_api.security import (
    authenticate_user,
    issue_tokens,
    revoke_refresh_token,
    rotate_refresh_token,
)

router = APIRouter(tags=["auth"])


@router.post("/token", response_model=Token)
def login_for_access_token(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: SessionDep,
) -> dict[str, str]:
    user = authenticate_user(session, form_data.username, form_data.password)

    if not user:
        raise HTTPException(
            status_code=HTTPStatus.UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    return issue_tokens(session, user)


@router.post("/token/refresh", response_model=Token)
def refresh_access_token(
    body: RefreshTokenRequest, session: SessionDep
) -> dict[str, str]:
    user = rotate_refresh_token(session, body.refresh_token)

    return issue_tokens(session, user)


@router.post("/logout", status_code=HTTPStatus.NO_CONTENT)
def logout(body: RefreshTokenRequest, session: SessionDep) -> None:
    revoke_refresh_token(session, body.refresh_token)
