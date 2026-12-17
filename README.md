# User Auth API

[![ci](https://github.com/gabrielazeved1/user-auth-api/actions/workflows/ci.yml/badge.svg)](https://github.com/gabrielazeved1/user-auth-api/actions/workflows/ci.yml)
![tests](https://img.shields.io/badge/tests-51%20passing-brightgreen)
![coverage](https://img.shields.io/badge/coverage-100%25-brightgreen)
![python](https://img.shields.io/badge/python-3.11+-blue)
[![license](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

API REST de cadastro de usuários com autenticação JWT e refresh token revogável, construída com FastAPI, SQLAlchemy 2 e PostgreSQL.

## Objetivo

O objetivo não foi acumular funcionalidades, e sim construir uma API enxuta e bem feita: **segura**, **bem testada** e com **código limpo**. As seções abaixo mostram as práticas aplicadas em cada uma dessas frentes.

- [Segurança](#segurança)
- [Código limpo](#código-limpo)
- [Testes](#testes)
- [Automação](#automação)
- [Endpoints](#endpoints)
- [Como rodar](#como-rodar)

## Segurança

### Senhas

- armazenadas com hash **Argon2** (via `pwdlib`), nunca em texto puro
- mínimo de 8 caracteres, validado na entrada
- o hash nunca sai da API: as respostas usam um schema público (`UserPublic`) sem o campo de senha

### Tokens

- **access token** de vida curta (30 min) e **refresh token** de vida longa (7 dias)
- cada token carrega um claim `type`: refresh token é recusado nas rotas protegidas e access token é recusado na renovação
- o token identifica o usuário pelo `id`, que não muda, e não pelo email
- token inválido, expirado ou adulterado retorna sempre `401` com mensagem genérica, sem revelar o motivo

### Refresh token revogável

Cada refresh token tem um identificador único (`jti`) registrado na tabela `refresh_tokens`. O token em si nunca é salvo.

| Situação | Comportamento |
| --- | --- |
| uso do `/token/refresh` | o token usado é revogado e um novo é emitido (rotação) |
| reuso de um token já revogado | **todas** as sessões do usuário são revogadas, pois o token pode ter vazado |
| `POST /logout` | revoga só aquele token, sem afetar outras sessões |
| troca de senha | revoga todas as sessões do usuário |
| exclusão da conta | os tokens do usuário são apagados em cascata |

O access token é stateless: depois de revogar uma sessão, um access token já emitido segue válido até expirar. Por isso a validade dele é curta.

### Login

- mensagem de erro idêntica para email inexistente e senha errada
- **tempo de resposta constante**: quando o email não existe, a senha é verificada contra um hash falso. Sem isso, a diferença de tempo revelaria quais emails estão cadastrados

### Autorização e entrada

- listagem, edição e remoção exigem autenticação
- cada usuário só altera ou remove a própria conta (`403` caso contrário)
- toda entrada é validada com Pydantic: email válido, username de 3 a 30 caracteres (letras, números e `_`)
- paginação com limites (`skip >= 0`, `limit` entre 1 e 100), impedindo consultas que puxem a tabela inteira

### Segredos

- configuração por variáveis de ambiente com `pydantic-settings`
- `SECRET_KEY` e `DATABASE_URL` obrigatórias, sem valor padrão no código
- `.env` fora do git e da imagem Docker, com `.env.sample` como modelo

## Código limpo

- **separação de responsabilidades**: rotas HTTP em `routers/`, autenticação em `security.py`, persistência em `models.py`, contratos em `schemas.py`, configuração em `settings.py`
- **injeção de dependência** com `Annotated` e aliases (`SessionDep`, `CurrentUser`), deixando as assinaturas curtas e legíveis
- **tipagem completa**: todas as funções têm tipo de retorno
- **configuração centralizada** em uma única instância de `Settings`
- **semântica HTTP correta**: `201` na criação, `204` na remoção e no logout, `409` em conflito, `422` em validação, usando `HTTPStatus` em vez de números soltos
- **transações consistentes**: rollback explícito quando o banco recusa uma alteração
- **schema versionado** com Alembic: nenhuma tabela é criada à mão
- **lint e formatação** com Ruff (regras de imports, pyflakes, pycodestyle, pylint e pytest-style)
- **comentários só onde o motivo não é óbvio**, como no tempo constante do login e na detecção de reuso

## Testes

```bash
poetry run task test
```

- **51 testes** com **100% de cobertura**, e o CI falha se ela cair
- **isolamento total**: cada teste roda em um SQLite em memória novo, injetado via `dependency_overrides` do FastAPI
- **casos de erro, não só o caminho feliz**: conflitos, permissões, validação, paginação, tokens inválidos, expirados e do tipo errado
- **testes de segurança**: enumeração de usuários (verifica que o hash falso é usado), reuso de refresh token, refresh token usado como access token
- **testes de regressão** para bugs encontrados: token expirado que retornava `500` e sessão do banco que ficava inutilizada após um conflito
- **datas determinísticas**: os timestamps são fixados via eventos do SQLAlchemy, sem depender do relógio
- **fixtures reutilizáveis** (`user`, `other_user`, `token`) e `parametrize` para variações de entrada

| Arquivo | Testes | O que cobre |
| --- | --- | --- |
| `tests/test_app.py` | 27 | endpoints, permissões, conflitos, validação e paginação |
| `tests/test_security.py` | 13 | JWT, tokens inválidos e expirados, enumeração de usuários |
| `tests/test_refresh_token.py` | 9 | rotação, detecção de reuso, logout e revogação por troca de senha |
| `tests/test_db.py` | 2 | persistência dos modelos e exclusão em cascata |
| `tests/conftest.py` | - | fixtures de banco, cliente, usuários e token |

## Automação

- **CI no GitHub Actions** a cada push no `main` e em pull requests: `ruff check`, `ruff format --check` e testes com cobertura mínima de 100%
- **Docker Compose** com PostgreSQL, healthcheck do banco e migrations aplicadas automaticamente na subida
- **tarefas com taskipy**: `task test` roda o lint antes dos testes e gera o relatório de cobertura em `htmlcov/`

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
| `GET` | `/users/` | lista usuários (`skip`, `limit`) | access token |
| `PUT` | `/users/{id}` | atualiza o próprio usuário | access token |
| `DELETE` | `/users/{id}` | remove o próprio usuário (`204`) | access token |
| `POST` | `/token` | gera access e refresh token | não |
| `POST` | `/token/refresh` | renova os tokens | refresh token |
| `POST` | `/logout` | revoga o refresh token (`204`) | refresh token |

### Exemplo de uso

Criar um usuário:

```bash
curl -X POST http://localhost:8000/users/ \
  -H "Content-Type: application/json" \
  -d '{"username": "alice", "email": "alice@example.com", "password": "senha1234"}'
```

Fazer login. O endpoint segue o padrão OAuth2 (form data), e o **email** vai no campo `username`:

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

Acessar uma rota protegida:

```bash
curl http://localhost:8000/users/ \
  -H "Authorization: Bearer <access_token>"
```

Renovar os tokens e fazer logout:

```bash
curl -X POST http://localhost:8000/token/refresh \
  -H "Content-Type: application/json" \
  -d '{"refresh_token": "<refresh_token>"}'

curl -X POST http://localhost:8000/logout \
  -H "Content-Type: application/json" \
  -d '{"refresh_token": "<refresh_token>"}'
```

### Erros

| Situação | Status |
| --- | --- |
| token ausente, inválido, expirado ou revogado | `401 Unauthorized` |
| alterar ou remover outro usuário | `403 Forbidden` |
| username ou email já cadastrado | `409 Conflict` |
| senha curta, username inválido ou paginação fora do limite | `422 Unprocessable Entity` |

## Como rodar

### Com Docker (recomendado)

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

### Variáveis de ambiente

| Variável | Descrição | Padrão |
| --- | --- | --- |
| `DATABASE_URL` | URL de conexão do SQLAlchemy | obrigatória |
| `SECRET_KEY` | chave de assinatura dos tokens | obrigatória |
| `ALGORITHM` | algoritmo do JWT | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | validade do access token | `30` |
| `REFRESH_TOKEN_EXPIRE_DAYS` | validade do refresh token | `7` |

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
migrations/          # migrations Alembic
tests/               # testes
Dockerfile
compose.yaml
```

## Licença

[MIT](LICENSE)
