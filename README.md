# Delícias Gourmet

Sistema de pedidos de um food truck: site público com cardápio e carrinho, painel
administrativo, API FastAPI, PostgreSQL, storage de imagens no SeaweedFS e
checkout com PIX via PagBank (com webhook e atualização em tempo real no painel).

O projeto **não tem mais** API própria no frontend (o antigo servidor Express +
SQLite foi removido). Tudo passa pela API em `backend/`.

## Estado atual (resumo)

- Site e painel rodam como duas SPAs React/Vite servidas pelo mesmo nginx.
- A API é a real: FastAPI + SQLAlchemy assíncrono + PostgreSQL + SeaweedFS (S3).
- Schema versionado com Alembic e aplicado no startup; banco e storage têm
  healthcheck e recuperação parcial automática.
- Carrinho com pedidos imediatos ou agendados, retirada/entrega, adicionais,
  estoque opcional e validação de horário (fuso `America/Sao_Paulo`).
- PIX com PagBank Order API: QR Code, copia-e-cola, webhook de confirmação e
  consulta de status pelo cliente.
- Painel com WebSocket autenticado para pedidos novos, mais refresh de segurança
  periódico.
- Backup/restore/reset de banco + imagens pelo `dev.sh`.
- **Não há testes automatizados nem CI/CD**; existem apenas exemplos HTTP manuais
  em `backend/test_main.http`.

## Arquitetura

```
                       ┌──────────────────────────────────┐
    navegador ───────▶ │ web (nginx:80)                    │
                       │ SPA pública + /admin + proxy /api │
                       └───────────────┬──────────────────┘
                                       │ http://api:8080
                       ┌───────────────▼──────────────────┐
   PagBank ──webhook──▶ │ webhook-proxy (nginx:80)          │
   (HTTPS público)     │ só POST /api/webhooks/pagbank     │
                       └───────────────┬──────────────────┘
                                       │
                       ┌───────────────▼──────────────────┐
                       │ api (FastAPI:8080)                │
                       └──────┬─────────────┬──────────────┘
                              │             │
                 ┌────────────▼─────┐ ┌─────▼──────────────────┐
                 │ postgres:5432    │ │ seaweedfs:8333 (S3)     │
                 │ volume pgdata    │ │ volume seaweedfs_data   │
                 └──────────────────┘ └────────────────────────┘
```

A stack do `compose.yaml` tem **5 serviços**: `web`, `webhook-proxy`, `api`,
`postgres` e `seaweedfs`. O `webhook-proxy` existe porque o PagBank precisa de
uma URL pública HTTPS; ele expõe apenas o endpoint de notificação na porta
`8090` do host e encaminha para a API. A terminação TLS/túnel é externa ao
repositório.

## Estrutura do repositório

```
.
├── compose.yaml                 # stack de produção/dev-infra (5 serviços)
├── compose-backup.yaml          # cópia antiga do compose (sem webhook-proxy)
├── dev.sh                       # dev local + backup/restore/reset
├── .env.example                 # modelo de configuração (copie para .env)
├── backend/
│   ├── main.py                  # entrypoint ASGI: app = create_app()
│   ├── requirements.txt         # dependências Python (versões fixadas)
│   ├── Containerfile            # imagem Python 3.14-slim, usuário não-root
│   ├── alembic.ini
│   ├── migrations/              # revisões do Alembic + env.py
│   │   └── versions/
│   ├── app/
│   │   ├── main.py              # app FastAPI, lifespan, health, WebSocket
│   │   ├── config.py            # pydantic-settings (variáveis de ambiente)
│   │   ├── database.py          # engine/session assíncronos
│   │   ├── models.py            # tabelas SQLAlchemy
│   │   ├── schemas.py           # validação Pydantic
│   │   ├── bootstrap.py         # alembic upgrade + seed idempotente
│   │   ├── seed.py              # categorias, horários e catálogo demo
│   │   ├── seed_assets/         # fotos do catálogo de demonstração
│   │   ├── business_hours.py    # horários e fuso horário
│   │   ├── security.py          # sessão admin (cookie sid), HMAC
│   │   ├── rate_limit.py        # limites de login e pedidos por IP
│   │   ├── storage.py           # S3 no SeaweedFS
│   │   ├── pagbank.py           # criação/consulta de cobranças PIX
│   │   ├── realtime.py          # manager de WebSocket em memória
│   │   └── routers/
│   │       ├── public.py        # cardápio, horários, pedidos, status PIX
│   │       ├── admin.py         # autenticação, cadastros, pedidos, vendas
│   │       ├── assets.py        # leitura de imagens no storage
│   │       └── payments.py      # webhook do PagBank
│   └── test_main.http           # exemplos manuais de requisições
├── frontend/
│   ├── package.json             # scripts e dependências
│   ├── package-lock.json        # lockfile local (versões resolvidas)
│   ├── vite.config.js           # proxy /api e /assets/uploads + rewrite /admin
│   ├── index.html               # SPA pública
│   ├── admin.html               # SPA do painel
│   ├── Containerfile            # build Vite (Node 22) + nginx 1.27
│   ├── nginx.conf               # SPA, proxy /api, /assets, WebSocket
│   ├── docker-entrypoint.sh     # substitui o DNS no nginx.conf
│   ├── public/assets/           # logo.png e food-truck.png
│   └── src/
│       ├── App.jsx, CartPage.jsx, HoursDialog.jsx, AddonDialog.jsx, parts.jsx
│       ├── styles.css, buttons.css
│       └── admin/
│           ├── Admin.jsx, api.js, Pedidos.jsx, Produtos.jsx
│           ├── Categorias.jsx, Administrativo.jsx, admin.css
└── infra/
    ├── seaweedfs/s3.json        # credenciais da API S3 do SeaweedFS
    └── webhook-proxy/default.conf  # nginx restrito ao webhook do PagBank
```

Arquivos que **não** fazem parte da aplicação: o `package-lock.json` da raiz
está vazio e não é usado pelo frontend; `compose-backup.yaml` é uma cópia
antiga — use sempre `compose.yaml`.

## Dependências e requisitos

### Runtime

| Componente | Versão / imagem | Onde |
|---|---|---|
| Python | 3.14 no container (requirements testados nela) | `backend/Containerfile` |
| FastAPI | `0.162.0` | `backend/requirements.txt` |
| Uvicorn | `0.54.0` (`standard`) | `backend/requirements.txt` |
| SQLAlchemy | `2.1.6` (asyncio) | `backend/requirements.txt` |
| Alembic | `1.20.1` | `backend/requirements.txt` |
| psycopg | `3.3.6` (binary) | `backend/requirements.txt` |
| boto3 | `1.43.120` | `backend/requirements.txt` |
| pydantic-settings | `2.16.2` | `backend/requirements.txt` |
| python-dotenv | `1.2.4` | `backend/requirements.txt` |
| httpx | `0.28.1` | `backend/requirements.txt` |
| cryptography | `50.0.2` | `backend/requirements.txt` |
| tzdata | `2026.6` | `backend/requirements.txt` |
| Node.js | 22 (build do Vite) | `frontend/Containerfile` |
| React | `18.3.1` | `frontend/package.json` |
| React Router DOM | `6.26.2+` (lock: `6.30.6`) | `frontend/package.json` |
| Vite | `5.4.8+` (lock: `5.4.21`) | `frontend/package.json` |
| @vitejs/plugin-react | `4.3.1+` (lock: `4.7.0`) | `frontend/package.json` |
| PostgreSQL | 16 alpine | `compose.yaml` |
| SeaweedFS | 4.22 | `compose.yaml` |
| nginx | 1.27 alpine | `frontend/Containerfile`, `webhook-proxy` |

Para desenvolver no host: Python 3 (3.14 recomendado; 3.15 também foi usado),
`npm`, e Podman com `podman compose`/`podman-compose` ou Docker Compose.
`dev.sh` detecta o compose automaticamente, mas algumas operações de
volume/exec chamam `podman` diretamente — **Podman é o caminho mais seguro**.

## Rodando em produção (stack completa)

```bash
cd /caminho/para/projetofinal-main
cp .env.example .env       # edite senhas, SECRET_KEY e dados do PagBank

# Podman: use o MESMO comando o tempo todo (recomendado: podman-compose,
# que é o preferido por dev.sh e não depende do podman.socket).
podman-compose -f compose.yaml up -d --build --force-recreate
podman-compose -f compose.yaml ps
podman-compose -f compose.yaml logs -f api
podman-compose -f compose.yaml down

# Alternativas (escolha apenas UMA):
#   podman compose up -d --build --force-recreate   # exige podman.socket ativo
#   docker compose up -d --build                    # detecta rebuild sem --force-recreate
```

> **Importante — não misture os comandos.** `podman-compose` cria containers
> `delicias-gourmet_api_1`, enquanto `podman compose`/Docker Compose cria
> `delicias-gourmet-api-1`. Se você alternar entre eles sem derrubar o anterior,
> o novo tenta publicar a mesma porta e falha com `bind: address already in
> use`. Antes de trocar, rode `down` com a ferramenta que subiu a stack.

> **Cuidado:** `down -v` apaga os volumes `pgdata` e `seaweedfs_data` — todos os
> produtos, pedidos e fotos. Para recomeçar com segurança use `./dev.sh reset`,
> que faz backup e pede confirmação.

### Endereços

| Serviço | URL / porta | Observação |
|---|---|---|
| Site | `http://localhost:8080` | painel em `/admin` |
| API direta | `http://localhost:8081` | docs em `/docs` |
| Webhook PagBank | `http://localhost:8090/api/webhooks/pagbank` | exponha via HTTPS público |
| PostgreSQL | `localhost:5432` | user/db padrão `delicias` |
| SeaweedFS S3 | `http://localhost:8333` | access key padrão `delicias` |
| SeaweedFS filer | `http://localhost:8888` | UI dos arquivos |
| SeaweedFS master | `http://localhost:9333` | UI de cluster/volumes |
| SeaweedFS volume | `localhost:8085` | porta do host mapeada para o container `8080` |

As portas vêm do `.env` (veja `.env.example`); o compose usa os mesmos valores
como padrão se o `.env` não existir.

### Checklist antes de publicar

1. Troque `ADMIN_PASSWORD`, `SECRET_KEY`, `POSTGRES_PASSWORD` e as chaves S3.
2. Atualize `infra/seaweedfs/s3.json` com as **mesmas** chaves do `.env` (esse
   arquivo é lido pelo SeaweedFS, não pelo compose).
3. Use `COOKIE_SECURE=true` atrás de HTTPS.
4. Configure `PAGBANK_TOKEN`, `PAGBANK_ENVIRONMENT=production` e
   `PAGBANK_NOTIFICATION_URL` com uma URL HTTPS pública terminando em
   `/api/webhooks/pagbank`, apontando para a porta `8090` do host.
5. Não exponha publicamente Postgres, S3 ou a API direta sem necessidade; o
   `webhook-proxy` aceita somente `POST` no caminho do webhook e devolve `404`
   para qualquer outro caminho.

### Detalhes de infra que aparecem na prática

- **DNS do nginx:** o `nginx.conf` resolve a API a cada requisição porque o IP
  muda quando o container é recriado. O entrypoint lê o `nameserver` do
  `/etc/resolv.conf` e substitui `__RESOLVER__` antes de iniciar o nginx
  (`127.0.0.11` no Docker, IP do aardvark-dns no Podman).
- **Mounts bind no Podman rootless/SELinux:** `infra/seaweedfs/s3.json` e
  `infra/webhook-proxy/default.conf` usam `:z`. Sem isso o SeaweedFS entra em
  loop de restart e o `webhook-proxy` morre com
  `open() "/etc/nginx/conf.d/default.conf" failed (13: Permission denied)`.
  No Docker a opção é ignorada.
- **Healthchecks:** `web` e `webhook-proxy` esperam a API ficar saudável; a API
  espera o Postgres (`pg_isready`) e o SeaweedFS. O check da API usa
  `/api/ready`, que só responde `200` quando banco **e** schema estão prontos.
- **Recuperação de schema:** se o volume do Postgres for recriado com a API no
  ar, as rotas respondem `503` com `Retry-After` e o handler de
  `undefined_table`/o `/api/health` chamam `ensure_schema()`; a API volta sem
  reiniciar.
- **Bucket:** a API cria `S3_BUCKET` (padrão `produtos`) automaticamente no
  startup e garante o bucket de novo antes de cada upload.
- **Assets:** o nginx serve `logo.png`/`food-truck.png` do build do SPA;
  `/assets/uploads/...` é encaminhado à API, que lê a imagem do SeaweedFS.

## Rodando em outros computadores

1. Instale **Podman** (com `podman-compose`) **ou** Docker com Compose v2.
   Não é preciso instalar Node no host: o build da imagem e o `dev.sh` usam
   container Node quando `npm` não existe localmente. Para rodar a API
   manualmente, instale Python 3.14 (3.15 também funciona).
2. Libere as portas `8080`, `8081`, `8090`, `5432`, `8333`, `8888`, `9333` e
   `8085` (ou ajuste o `.env`).
3. Copie o projeto e crie a configuração:

   ```bash
   cp .env.example .env
   # edite ADMIN_PASSWORD, SECRET_KEY, POSTGRES_PASSWORD, chaves S3 e PAGBANK_*
   ```

   O `.env` é ignorado pelo git; **nunca** commite tokens.
4. Escolha **uma** ferramenta de compose e use-a consistentemente (veja o aviso acima):

   ```bash
   podman-compose -f compose.yaml up -d --build --force-recreate
   # ou: docker compose up -d --build
   ```

5. Valide:

   ```bash
   curl http://localhost:8081/api/health
   curl http://localhost:8080/
   curl http://localhost:8080/admin
   ```

   Login padrão do painel: `admin` / `1234` (troque antes de publicar).
6. Para PIX, aponte uma URL HTTPS pública (túnel, ingress ou reverse proxy)
   para a porta `8090` do host no caminho `/api/webhooks/pagbank` e preencha
   `PAGBANK_NOTIFICATION_URL`.
7. Para desenvolvimento local, use `./dev.sh`. Ele sobe só Postgres e
   SeaweedFS e roda API/Vite no host; `Ctrl+C` encerra API/Vite e mantém a
   infra. Use `./dev.sh backup` antes de mexer nos volumes.

### Problemas específicos de host encontrados nos testes

- **Podman rootless com SELinux:** todos os binds precisam de `:z` (já
  configurados para `s3.json` e `default.conf`).
- **`podman compose` sem socket:** o provider Docker Compose fala com
  `/run/user/$UID/podman/podman.sock`. Se ele não existir, rode
  `systemctl --user enable --now podman.socket` ou use `podman-compose`.
- **`crun` falhando em `exec`/healthcheck** com
  `write to /proc/self/oom_score_adj: Permission denied`: configure o runtime
  `runc` em `~/.config/containers/containers.conf`:

  ```toml
  [engine]
  runtime = "runc"
  ```

  Depois derrube e recrie os containers. Isso é uma limitação do
  runtime/host, não do projeto.

## Rodando em desenvolvimento

### Atalho: `./dev.sh`

```bash
./dev.sh
```

O script sobe PostgreSQL e SeaweedFS via compose e roda API e Vite no host:

- Site: <http://127.0.0.1:5173>
- Painel: <http://127.0.0.1:5173/admin> — login padrão `admin` / `1234`
- API: <http://127.0.0.1:8081/api/health>

O que ele faz:

1. encerra apenas processos que ele mesmo registrou (PIDs em `.dev/`);
2. recusa iniciar se `8081`/`5173` estiverem ocupados por outros processos;
3. sobe `postgres` e `seaweedfs` e espera o banco ficar saudável;
4. para os containers `api`/`web` do compose para liberar a porta `8081`;
5. cria/atualiza `backend/.venv` e instala `requirements.txt` (com cache por
   hash do arquivo);
6. inicia a API com `uvicorn main:app --reload --host 127.0.0.1 --port 8081` e
   espera `/api/ready`;
7. inicia o Vite em `127.0.0.1:5173` (usa `npm` local; se não houver, usa um
   container Node com volume de `node_modules`).

Logs: `.dev/api.log` e `.dev/front.log` (append, rotação em 5 MB por padrão).
`Ctrl+C` encerra API e Vite; Postgres/SeaweedFS continuam no ar.

Portas e opções:

```bash
API_PORT=8081 DEV_PORT=5173 ./dev.sh
SEED_DEMO_DATA=true ./dev.sh      # injeta catálogo de exemplo se o banco estiver vazio
```

Em dev, `COOKIE_SECURE` é forçado para `false` e `VITE_API_TARGET` aponta para
`http://127.0.0.1:${API_PORT}`. O seed padrão é `false`: categorias e horários
são criados, mas produtos/adicionais de exemplo só entram com `SEED_DEMO_DATA=true`.

### Operação (backup, restauração e reset)

```bash
./dev.sh status                 # containers, processos, portas, saúde e backups
./dev.sh stop                   # para API e Vite (infraestrutura continua)
./dev.sh backup                 # banco + imagens -> .dev/backups/*.tar.gz
./dev.sh restore                # restaura o backup mais recente
./dev.sh restore .dev/backups/delicias-20261030-120000.tar.gz
./dev.sh reset                  # backup + confirmação + apaga volumes
./dev.sh reset --yes            # sem confirmação (ainda faz backup)
./dev.sh reset --yes --no-backup
```

O backup contém `database.dump` (`pg_dump` custom), `revision.txt` (revisão do
Alembic) e o volume do SeaweedFS (fotos). O `restore` para API/Vite, restaura o
banco com `pg_restore --clean --if-exists --no-owner --no-privileges`, troca o
volume do SeaweedFS e aplica migrações pendentes; depois rode `./dev.sh` de novo.
`BACKUP_DIR` e `LOG_MAX_BYTES` podem ser sobrescritos por variáveis de ambiente.

### Manualmente (sem `dev.sh`)

```bash
podman-compose -f compose.yaml up -d postgres seaweedfs
podman-compose -f compose.yaml stop api web

cd backend
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --host 127.0.0.1 --port 8081
```

Em outro terminal:

```bash
cd frontend
npm install
npm run dev
```

O Vite faz proxy de `/api` e `/assets/uploads` para `http://127.0.0.1:8081`
(configurável por `VITE_API_TARGET`). Para testar a build de produção do
frontend localmente: `cd frontend && npm run build && npm run preview`.

Para subir a stack completa sem Vite, use
`podman-compose -f compose.yaml up -d --build --force-recreate` (site em
`:8080`, painel em `:8080/admin`, API em `:8081`).

## Como usar

### Site público

- Cardápio por categorias, destaques, fotos e adicionais.
- Popup **Horários** mostra a semana e destaca o dia atual.
- Carrinho: escolha **o quanto antes** ou **agendar** data/hora, além de
  retirada ou entrega com endereço e observação.
- Formas de pagamento: `dinheiro`, `cartao` e `pix`. O PIX só aparece habilitado
  quando `PAGBANK_TOKEN` e `PAGBANK_NOTIFICATION_URL` HTTPS estão configurados.
- Com PIX, o checkout mostra QR Code e código copia-e-cola e consulta o status
  do pedido a cada 5 s usando um token HMAC devolvido pela API.

Pedidos imediatos exigem a loja aberta. Agendamentos são aceitos mesmo com a
loja fechada, desde que o horário escolhido seja futuro e esteja dentro dos
turnos configurados (inclusive turnos que viram a noite). O servidor recalcula
todos os preços; o frontend nunca envia valores confiáveis.

### Painel administrativo (`/admin`)

Abas: **Pedidos**, **Empresa**, **Categorias**, **Produtos** e
**Administrativo**.

- Login via cookie HttpOnly (`sid`); todas as rotas `/api/admin/*` exceto
  login/logout exigem sessão.
- **Empresa:** dias abertos/fechados, horários de início/término e
  disponibilidade dos produtos.
- **Categorias/Produtos:** cadastro, edição, ordem, estoque opcional, custos,
  destaque e upload de foto (redimensionada no navegador para até 1200 px e
  convertida para JPEG; limite de 6 MB no servidor, 8 MB no nginx).
- **Adicionais:** sugestões por categoria, criação e exclusão; preço por
  produto.
- **Pedidos:** filtros por `open`/`done`/`canceled`, ficha de produção,
  conclusão/reabertura e cancelamento com decisão de devolução ao estoque ou
  registro de prejuízo. Atualização em tempo real por WebSocket com reconexão
  exponencial e refresh de segurança a cada 60 s.
- **Administrativo:** planilha de vendas, filtros, gráficos, totais e CSV. O
  lucro considera o custo snapshot de cada item; prejuízo vem de pedidos
  cancelados já produzidos.

Pedidos PIX só podem ser concluídos depois que o webhook confirmar `PAID`.

### Configuração (.env)

Copie `.env.example` para `.env`. Principais variáveis:

| Variável | Padrão | Para quê |
|---|---|---|
| `WEB_PORT` / `API_PORT` | `8080` / `8081` | portas do site e da API no host |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` / `POSTGRES_PORT` | `delicias` / `delicias_dev_pwd` / `delicias` / `5432` | banco |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY` / `S3_BUCKET` | `delicias` / `delicias_dev_secret_key` / `produtos` | SeaweedFS (devem bater com `infra/seaweedfs/s3.json`) |
| `S3_PORT` / `FILER_PORT` / `MASTER_PORT` / `VOLUME_PORT` | `8333` / `8888` / `9333` / `8085` | portas do SeaweedFS |
| `SEED_DEMO_DATA` | `false` | catálogo de demonstração (só com tabelas vazias) |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | `admin` / `1234` | login do painel |
| `SECRET_KEY` | `delicias_dev_secret_change_me` | assinatura do cookie e tokens de status |
| `COOKIE_SECURE` | `false` | `true` somente atrás de HTTPS |
| `PAGBANK_TOKEN` | vazio | token da conta PagBank |
| `PAGBANK_ENVIRONMENT` | `sandbox` | `sandbox` ou `production` |
| `PAGBANK_NOTIFICATION_URL` | vazio | URL HTTPS pública do webhook |
| `PAGBANK_PIX_EXPIRATION_MINUTES` | `30` | validade do PIX (5–1440 min) |

Variáveis extras usadas por `dev.sh`/compose (não estão todas no
`.env.example`): `DEV_PORT` (padrão `5173`), `VITE_API_TARGET`, `BACKUP_DIR`,
`LOG_MAX_BYTES`, `COMPOSE_PROJECT_NAME`, `DATABASE_URL`, `DATABASE_POOL_SIZE`,
`S3_ENDPOINT`, `S3_REGION`, `S3_FORCE_PATH_STYLE`, `TZ`/`PGTZ` e os limites
`LOGIN_RATE_LIMIT`/`LOGIN_RATE_WINDOW` (5/600 s) e
`ORDER_RATE_LIMIT`/`ORDER_RATE_WINDOW` (10/600 s).

> O default de `SECRET_KEY` no código do backend é
> `delicias-dev-secret-change-me` (com hífens), diferente do `.env`/compose
> (com underscores). Padronize antes de usar em produção para não invalidar
> sessões/tokens entre ambientes.

## PagBank — análise e pontos de atenção

O fluxo implementado está coerente: preços calculados no servidor, cobrança com
`x-idempotency-key`, QR/copia-e-cola devolvidos ao checkout, webhook com
validação de autenticidade/assinatura, consulta autoritativa ao PagBank, token
HMAC para o cliente consultar o status e bloqueio de conclusão no painel enquanto
o PIX não estiver `paid`.

Validações feitas na stack de teste (sem chamadas reais de cobrança):

- `GET /api/payment-options` devolveu `{"pix_enabled":true}` porque o `.env` tem
  token e URL HTTPS configurados.
- `GET` no webhook-proxy devolve `403`; qualquer outro caminho devolve `404`
  (somente `POST /api/webhooks/pagbank` é permitido).
- `POST /api/orders` com `dinheiro` e pedido agendado funcionou (201) e o
  status apareceu no painel.
- `POST /api/orders` com PIX e CPF inválido (`11111111111`) devolveu `502`
  genérico: o PagBank rejeita o documento, mas a mensagem real
  (`40002 must be a valid CPF or CNPJ`) não é repassada ao cliente.
- `GET /api/orders/{id}/payment-status` exige `X-Order-Token`; token errado
  devolve `404`.
- `/api/health` e `/api/ready` responderam
  `{"database":true,"schema":true,"storage":"ok"}`.

Lacunas importantes antes de habilitar `PAGBANK_ENVIRONMENT=production`:

1. **URL do webhook validada só por prefixo `https://`.** O código não exige que
   ela termine em `/api/webhooks/pagbank`. Use `AnyHttpUrl` + path exato e
   valide no startup (em `config.py` e `public.py`).
2. **Token presente não significa token válido.** Com token expirado, o checkout
   mostra PIX habilitado e a criação falha com `502` genérico.
3. **CPF/CNPJ validado apenas por quantidade de dígitos.** CPFs com dígitos
   verificadores inválidos passam localmente e falham no PagBank; CNPJ (14
   dígitos) é rejeitado pela UI/backend. Traduza `error_messages` do PagBank
   para erros de campo.
4. **Webhook aceita corpo sem assinatura.** O status vem de uma consulta
   autoritativa ao PagBank, mas o endpoint se torna um gatilho público de
   chamadas autenticadas; não há rate limit nele nem no `payment-status`.
   Prefira ECDSA como mecanismo obrigatório, com chave pública em cache, e
   tente ambos os mecanismos em vez de `if/elif`.
5. **Sem reconciliação/expiração no servidor.** `pix_expires_at` é salvo, mas
   nenhum job marca `expired`, cancela a charge ou devolve estoque. Pedidos
   `pending` podem ficar assim indefinidamente; pagamentos tardios podem cair em
   pedido cancelado.
6. **Chamada HTTP dentro da transação com lock de estoque.** A criação da
   cobrança pode levar ~50 s segurando conexão do pool e `SELECT ... FOR UPDATE`;
   use outbox/fila com idempotência persistida e compensação.
7. **Idempotência cobre só o ID local do pedido.** Um retry do cliente cria
   outro pedido e outra cobrança. Não há cancelamento/estorno quando a
   transação local falha depois que a charge foi criada.
8. **Transições de status incompletas.** `PAID → CANCELED` é ignorado e
   `CANCELED → PAID` é aceito; não há tabela de eventos nem `CHECK` em
   `payment_status`.
9. **`Administrativo` ignora `payment_status`.** Pedido PIX pago e não
   concluído não entra no faturamento; pedido "na entrega" concluído entra como
   receita.
10. **Rate limits e segredos.** `--forwarded-allow-ips "*"` permite spoof de
    `X-Forwarded-For`; defaults de `ADMIN_PASSWORD`/`SECRET_KEY` são fracos e a
    mesma chave assina cookie e token de status. Restrinja aos IPs do proxy,
    rotacione chaves e separe as chaves de sessão e status.

Antes de produção também são recomendados logs estruturados sem CPF/e-mail nem
`response.text` cru, métricas de webhooks e pedidos `pending` vencidos, alertas
de cobrança órfã e uma suíte de testes com `httpx.MockTransport` e fixtures de
assinatura ECDSA.

## API

FastAPI com documentação automática em `/docs` e `/openapi.json`. No startup,
`app/bootstrap.py` aplica `alembic upgrade head`, roda o seed idempotente e
garante o bucket S3.

### Rotas públicas

| Método | Rota | Para quê |
|---|---|---|
| `GET` | `/` | identificação do serviço |
| `GET` | `/api/health` | status da API, banco, schema e storage (`503` se banco/schema falham) |
| `GET` | `/api/ready` | mesmo payload do health, para healthcheck/load balancer |
| `GET` | `/api/payment-options` | informa se o PIX está habilitado |
| `GET` | `/api/categories` | categorias na ordem do cardápio |
| `GET` | `/api/products` | produtos disponíveis, com categoria e adicionais |
| `GET` | `/api/business-hours` | horários + `is_open_now`, timezone e dia atual |
| `GET` | `/api/hours` | array simples de horários para o popup |
| `POST` | `/api/orders` | cria pedido imediato ou agendado (201) |
| `GET` | `/api/orders/{order_id}/payment-status` | status PIX (exige `X-Order-Token`) |
| `POST` | `/api/webhooks/pagbank` | notificação de pagamento do PagBank |
| `GET` | `/assets/{key:path}` | lê imagem do SeaweedFS |

### Rotas administrativas

Exigem o cookie de sessão, exceto login/logout.

| Método | Rota | Para quê |
|---|---|---|
| `POST` | `/api/admin/login` / `/api/admin/logout` | entrar / sair |
| `GET` | `/api/admin/me` | usuário logado |
| `GET` | `/api/admin/days` (`/hours`, `/business-hours`) | horários da semana |
| `PUT` | `/api/admin/days/{weekday}` (`/hours`, `/business-hours`) | editar horário (`0`=domingo … `6`=sábado) |
| `GET/POST` | `/api/admin/categories` | listar / criar categoria |
| `PUT/PATCH/DELETE` | `/api/admin/categories/{id}` | editar/ordenar/excluir (só sem produtos) |
| `GET/POST` | `/api/admin/products` | listar / criar produto |
| `PUT/PATCH/DELETE` | `/api/admin/products/{id}` | editar, disponibilidade/estoque, excluir |
| `GET/POST` | `/api/admin/addons` | listar / criar adicional |
| `PATCH/DELETE` | `/api/admin/addons/{id}` | editar preço / excluir |
| `GET` | `/api/admin/orders?status=open\|done\|canceled` | pedidos (limite 100) |
| `PATCH` | `/api/admin/orders/{order_id}` | transição de status e estoque |
| `GET` | `/api/admin/sales` | exportação de vendas (limite 5000) |
| `POST` | `/api/admin/uploads` | enviar imagem para o SeaweedFS |
| `WS` | `/api/admin/ws/orders` | eventos de pedidos em tempo real |

### Pagamentos (PIX)

- Integração com a Order API do PagBank. Sandbox:
  `https://sandbox.api.pagseguro.com`; produção:
  `https://api.pagseguro.com`.
- A cobrança usa preços do servidor, idempotency key por pedido, dados do
  cliente e `notification_urls` configuradas.
- O webhook valida `x-authenticity-token` (SHA-256 com o token da conta) ou
  assinatura ECDSA; como fallback, consulta o status direto na API do PagBank.
- Valores conferidos: ID do pedido, ID da cobrança e total em centavos.
  Status mapeados: `PAID → paid`, `CANCELED → canceled`, `DECLINED → declined`.
- O cliente consulta o status com token HMAC; o painel bloqueia a conclusão de
  pedidos PIX não pagos.

### Migrações

Revisões em `backend/migrations/versions/`:

| Revisão | O que faz |
|---|---|
| `1a5b0a2b25d9` | schema inicial (7 tabelas, constraints e índices) |
| `7c2f5d9a4b10` | adiciona `categories` e troca `products.category` por `category_id` |
| `a3e8f1b2c4d6` | move preço/custo do adicional para `product_addons` |
| `b8c1d4e6f901` | campos de pagamento, PIX, IDs PagBank e constraint única |

```bash
cd backend
. .venv/bin/activate
export DATABASE_URL=postgresql://delicias:delicias_dev_pwd@127.0.0.1:5432/delicias

alembic current
alembic upgrade head
alembic revision --autogenerate -m "descrição da mudança"
alembic check            # detecta divergência entre models e banco
```

Bancos legados sem `alembic_version` são marcados no baseline
`a3e8f1b2c4d6` e depois atualizados até `head`, para não pular a migração de
pagamentos. Se alguma tabela esperada faltar, o bootstrap recria apenas as
ausentes como reparo de emergência.

## O que já foi feito / pontos de atenção

### Pronto

- Stack completa com healthchecks, volumes persistentes e proxy restrito para
  webhook.
- SPA pública e admin com build duplo (`index.html` e `admin.html`) servidas na
  mesma origem (sem CORS; cookie `SameSite=Strict` funciona).
- Catálogo, categorias, adicionais por produto, estoque, horários e pedidos
  imediatos/agendados com validação no servidor.
- Painel com cadastros, pedidos em tempo real, planilha/CSV, gráficos e upload
  de imagens.
- PIX com PagBank, webhook, consulta de status e bloqueio de conclusão antes do
  pagamento.
- Build do frontend com `npm ci` e `frontend/package-lock.json` (reproduzível).
- Alembic aplicado no startup, seed idempotente e recuperação de schema/bucket.
- `dev.sh` com backup/restore/reset de banco + fotos.

### Pendências e limitações conhecidas

- Sem testes automatizados e sem CI/CD; os exemplos em
  `backend/test_main.http` são manuais.
- O manager de WebSocket e os rate limits são **em memória** e assumem uma
  única instância da API. Para múltiplas réplicas/workers, use Redis Pub/Sub e
  um store compartilhado para limites.
- O rodapé público ainda tem texto placeholder de contato/WhatsApp e a aba
  “Administrativo” do painel mantém um texto genérico de área em
  desenvolvimento em parte da UI.
- `dev.sh` detecta Docker Compose, mas chama `podman` diretamente em várias
  rotinas de volume/exec; prefira Podman.
- `compose-backup.yaml` está desatualizado (sem `webhook-proxy`); use
  `compose.yaml`.
- O `package-lock.json` da raiz está vazio e não deve ser considerado manifesto
  do projeto.
