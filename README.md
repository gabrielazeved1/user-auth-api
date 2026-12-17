# User Auth API

[![ci](https://github.com/gabrielazeved1/user-auth-api/actions/workflows/ci.yml/badge.svg)](https://github.com/gabrielazeved1/user-auth-api/actions/workflows/ci.yml)
![coverage](https://img.shields.io/badge/coverage-100%25-brightgreen)
![python](https://img.shields.io/badge/python-3.11+-blue)
[![license](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

API REST para cadastro e gerenciamento de usuários com autenticação JWT, construída com FastAPI, SQLAlchemy 2 e PostgreSQL.

## Objetivo

O objetivo não foi acumular funcionalidades, e sim construir uma API enxuta e bem feita: **segura**, **bem testada** e com **código limpo**.

## Destaques

- **100% de cobertura** de testes, exigida no CI
- pipeline de CI no GitHub Actions (lint, formatação e testes)
- Docker Compose com PostgreSQL e migrations aplicadas na subida
- refresh token revogável, com rotação a cada uso e detecção de reuso
- tokens tipados: access e refresh não são intercambiáveis
- login com tempo de resposta constante, evitando descobrir emails cadastrados
- código organizado em routers, com dependências via `Annotated` e tipagem completa

## Funcionalidades

- cadastro de usuários com senha armazenada em hash **Argon2**
- login via OAuth2 password flow, retornando **access token** (30 min) e **refresh token** (7 dias)
- renovação de sessão via refresh token, sem precisar da senha
- logout que revoga o refresh token no servidor
- troca de senha encerra todas as sessões abertas
- validação de entrada: senha com no mínimo 8 caracteres, username de 3 a 30 caracteres (letras, números e `_`)
- paginação com limites (`skip >= 0`, `limit` entre 1 e 100)
- token identifica o usuário pelo `id`, continuando válido após troca de email
- listagem, edição e remoção protegidas: cada usuário só altera a própria conta
- respostas de erro consistentes: `401`, `403`, `409`, `422`
- health check em `/health`
- migrations versionadas com Alembic
- documentação interativa gerada automaticamente (Swagger / ReDoc)

## Stack

| Ferramenta | Uso |
| --- | --- |
| FastAPI | framework web e OpenAPI |
| SQLAlchemy 2 | ORM |
| Alembic | migrations |
| Pydantic / pydantic-settings | validação e configuração |
| PyJWT | geração e validação de tokens |
| pwdlib (Argon2) | hash de senhas |
| PostgreSQL / SQLite | banco (Docker / desenvolvimento local) |
| Pytest + pytest-cov | testes e cobertura |
| Ruff | lint e formatação |
| Docker Compose | ambiente de execução |
| GitHub Actions | CI |

## Endpoints

| Método | Rota | Descrição | Auth |
| --- | --- | --- | --- |
| `GET` | `/health` | health check | não |
| `POST` | `/users/` | cria usuário | não |
| `GET` | `/users/` | lista usuários (`skip`, `limit`) | sim |
| `PUT` | `/users/{id}` | atualiza o próprio usuário | sim |
| `DELETE` | `/users/{id}` | remove o próprio usuário (`204`) | sim |
| `POST` | `/token` | gera access e refresh token | não |
| `POST` | `/token/refresh` | renova os tokens | refresh token |
| `POST` | `/logout` | revoga o refresh token (`204`) | refresh token |

## Fluxo de autenticação

### 1. Criar um usuário

```bash
curl -X POST http://localhost:8000/users/ \
  -H "Content-Type: application/json" \
  -d '{"username": "alice", "email": "alice@example.com", "password": "senha1234"}'
```

```json
{"id": 1, "username": "alice", "email": "alice@example.com"}
```

### 2. Gerar o token

O endpoint segue o padrão OAuth2 (form data). O **email** vai no campo `username`:

```bash
curl -X POST http://localhost:8000/token \
  -d "username=alice@example.com&password=senha1234"
```

```json
{
  "access_token": "eyJhbGciOi...",
  "refresh_token": "eyJhbGciOi...",
  "token_type": "bearer"
}
```

### 3. Usar o access token nas rotas protegidas

```bash
curl http://localhost:8000/users/ \
  -H "Authorization: Bearer <access_token>"
```

```bash
curl -X PUT http://localhost:8000/users/1 \
  -H "Authorization: Bearer <access_token>" \
  -H "Content-Type: application/json" \
  -d '{"username": "alice", "email": "alice@example.com", "password": "nova-senha"}'
```

### 4. Renovar os tokens

Quando o access token expirar, use o refresh token para obter um novo par:

```bash
curl -X POST http://localhost:8000/token/refresh \
  -H "Content-Type: application/json" \
  -d '{"refresh_token": "<refresh_token>"}'
```

Cada token carrega um claim `type`: o refresh token é recusado nas rotas protegidas e o access token é recusado no `/token/refresh`.

### 5. Logout

```bash
curl -X POST http://localhost:8000/logout \
  -H "Content-Type: application/json" \
  -d '{"refresh_token": "<refresh_token>"}'
```

### Como a revogação funciona

Cada refresh token tem um identificador único (`jti`) registrado na tabela `refresh_tokens`. O token em si nunca é salvo.

- **rotação**: cada uso do `/token/refresh` revoga o token usado e emite um novo
- **detecção de reuso**: se um token já revogado for apresentado de novo, todas as sessões do usuário são revogadas, porque isso indica que o token vazou
- **logout**: revoga só o token informado, sem afetar outras sessões
- **troca de senha**: revoga todas as sessões do usuário
- **exclusão de conta**: os tokens do usuário são apagados junto

O access token continua stateless: depois de revogar uma sessão, um access token já emitido segue válido até expirar (30 minutos por padrão).

### Erros

| Situação | Status |
| --- | --- |
| token ausente, inválido ou expirado | `401 Unauthorized` |
| tentar alterar outro usuário | `403 Forbidden` |
| username ou email já cadastrado | `409 Conflict` |
| senha curta, username inválido ou paginação fora do limite | `422 Unprocessable Entity` |

## Como rodar

### Com Docker (recomendado)

Pré-requisito: Docker com Compose.

```bash
git clone https://github.com/gabrielazeved1/user-auth-api.git
cd user-auth-api
cp .env.sample .env
```

Gere uma chave e coloque em `SECRET_KEY` no `.env`:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

```bash
docker compose up --build
```

A API sobe com PostgreSQL e as migrations são aplicadas automaticamente.

### Local

Pré-requisitos: Python 3.11+ e [Poetry](https://python-poetry.org/).

```bash
poetry install
cp .env.sample .env          # ajuste o SECRET_KEY
poetry run alembic upgrade head
poetry run task run
```

Localmente o banco padrão é SQLite (`DATABASE_URL` no `.env`).

### Documentação interativa

- Swagger: <http://localhost:8000/docs>
- ReDoc: <http://localhost:8000/redoc>

## Variáveis de ambiente

| Variável | Descrição | Padrão |
| --- | --- | --- |
| `DATABASE_URL` | URL de conexão do SQLAlchemy | obrigatória |
| `SECRET_KEY` | chave de assinatura dos tokens | obrigatória |
| `ALGORITHM` | algoritmo do JWT | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | validade do access token | `30` |
| `REFRESH_TOKEN_EXPIRE_DAYS` | validade do refresh token | `7` |

## Testes

```bash
poetry run task test
```

Roda lint, testes com cobertura e gera o relatório HTML em `htmlcov/`. Os testes usam SQLite em memória, isolado a cada teste, via `dependency_overrides` do FastAPI.

| Arquivo | O que cobre |
| --- | --- |
| `tests/test_app.py` | endpoints, permissões, conflitos, validação e paginação |
| `tests/test_security.py` | JWT, tokens inválidos e expirados, enumeração de usuários |
| `tests/test_refresh_token.py` | rotação, detecção de reuso, logout e revogação por troca de senha |
| `tests/test_db.py` | persistência dos modelos e exclusão em cascata |
| `tests/conftest.py` | fixtures de banco, cliente, usuários e token |

Lint e formatação:

```bash
poetry run task lint
poetry run task format
```

## Estrutura

```text
user_auth_api/
├── app.py           # criação da app e health check
├── routers/
│   ├── auth.py      # login, refresh e logout
│   └── users.py     # crud de usuários
├── database.py      # engine e sessão
├── models.py        # modelos SQLAlchemy
├── schemas.py       # schemas Pydantic
├── security.py      # hash de senha, JWT, revogação e usuário autenticado
└── settings.py      # configuração via variáveis de ambiente
migrations/        # migrations Alembic
tests/             # testes
Dockerfile
compose.yaml
```

## Licença

[MIT](LICENSE)
