from http import HTTPStatus

from fastapi import FastAPI

from user_auth_api.routers import auth, users
from user_auth_api.schemas import HealthCheck

app = FastAPI(
    title="User Auth API",
    description="API REST de usuários com autenticação JWT.",
    version="0.1.0",
)

app.include_router(auth.router)
app.include_router(users.router)


@app.get("/health", status_code=HTTPStatus.OK, response_model=HealthCheck)
def health_check() -> dict[str, str]:
    return {"status": "ok"}
