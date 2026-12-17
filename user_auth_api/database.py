from collections.abc import Generator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from user_auth_api.settings import settings

engine = create_engine(settings.DATABASE_URL)


def get_session() -> Generator[Session, None, None]:  # pragma: no cover
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
