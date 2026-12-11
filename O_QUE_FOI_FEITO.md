# O que foi feito

## PostgreSQL e configuração do banco

O projeto usa somente PostgreSQL. A função `database_settings` em
`llm_interactive_rpg/config/database.py` aceita uma URL PostgreSQL ou as
variáveis `POSTGRES_*`; a configuração não recorre a SQLite quando faltam
valores.

O `docker-compose.yml` define os serviços `web` e `db`. Os dados do PostgreSQL
ficam no volume persistente `postgres_data`. O banco tem healthcheck com
`pg_isready`, e o serviço web usa `depends_on` com a condição
`service_healthy`, então aguarda o banco ficar pronto.

No `.env`, configure `POSTGRES_HOST`, `POSTGRES_USER`, `POSTGRES_PASSWORD`,
`POSTGRES_DB` e uma `DATABASE_URL` coerente com esses mesmos valores, por exemplo:

```dotenv
POSTGRES_USER=rpg
POSTGRES_PASSWORD=uma-senha-forte
POSTGRES_DB=rpg
POSTGRES_HOST=db
DATABASE_URL=postgres://rpg:uma-senha-forte@db:5432/rpg
```

Use `localhost` como `POSTGRES_HOST` ao executar Django fora do Docker; o
Compose substitui o host por `db` no serviço web. O banco é publicado somente
em loopback na porta 5432. O usuário, a senha e o nome do banco na URL precisam
corresponder aos valores `POSTGRES_*`. Use `.env.example` como referência e
não versione o `.env`.

## Migrações

O serviço web executa `migrate` antes do servidor, encadeados com `&&` dentro
de `sh -c`. O Compose só inicia o web quando o banco estiver saudável. Se a
migração falhar, o `runserver` não inicia.

`makemigrations` não roda automaticamente. Execute-o manualmente quando alterar
um model e versione os arquivos gerados:

```bash
python llm_interactive_rpg/manage.py makemigrations
```

O workflow `.github/workflows/tests.yml` já executa
`python llm_interactive_rpg/manage.py makemigrations --check --dry-run` antes
dos testes. Esse passo falha quando há mudanças nos models sem arquivos de
migração correspondentes.

## Páginas 404 e 500

- Templates: `llm_interactive_rpg/app/templates/error/404.html` e
  `500.html`.
- CSS: `llm_interactive_rpg/app/static/error/css/404.css` e `500.css`.
- JavaScript: `llm_interactive_rpg/app/static/error/js/404.js` e `500.js`.
- Os templates e arquivos estáticos são encontrados pelos carregadores de
  templates e arquivos estáticos da própria aplicação Django; não há
  `STATICFILES_DIRS` configurado.

Com `DEBUG=False`, `config/urls.py` registra handlers próprios para 404 e 500,
usando `django.views.defaults.page_not_found` e `server_error` com os templates
acima. O handler 404 fornece `request_path`. A rota `/teste-500/` e a view
`teste_500` geram uma exceção para exibir a página 500.

As duas páginas compartilham a paleta vinho, dourado e creme do site, a fonte
Georgia, mapa, textura, vinheta, brasas, moldura dupla, cantos e um único botão
de ação. As tochas e suas animações foram removidas. A página 404 mostra o
caminho solicitado, mantém o d20 clicável e oferece “Voltar ao início”. A 500
mostra a mensagem “O mestre da masmorra tropeçou nos próprios dados”, mantém os
d20 rachados com fallback em SVG e oferece “Tente novamente”, que recarrega a
página.

## Uso com Docker Compose

1. Suba os serviços:

   ```bash
   docker compose up -d --build
   ```

2. Confira o estado e os logs:

   ```bash
   docker compose ps
   docker compose logs web
   ```

3. Depois de mudar o `.env`, recrie o web:

   ```bash
   docker compose up -d --force-recreate web
   ```

4. Pare os serviços sem apagar os dados, ou remova os containers:

   ```bash
   docker compose stop
   docker compose down
   ```

5. Para começar com o banco zerado, remova também o volume (isso apaga os dados):

   ```bash
   docker compose down -v
   ```

6. Crie um usuário administrador:

   ```bash
   docker compose exec web python llm_interactive_rpg/manage.py createsuperuser
   ```

7. Confira as tabelas do banco:

   ```bash
   docker compose exec db psql -U <usuario> -d <banco> -c "\dt"
   ```

8. Teste a 404 abrindo uma URL que não existe. Para testar a 500, abra
   `http://localhost:8000/teste-500/`.

## Problemas comuns

- **Permissão do Docker:** adicione seu usuário ao grupo `docker` e reinicie a
  sessão:

  ```bash
  sudo usermod -aG docker $USER
  ```

- **`password authentication failed`:** a senha no `.env` pode ter mudado após
  a criação do volume. Para recriar o banco com as credenciais atuais, use
  `docker compose down -v` e depois suba os serviços novamente. Esse comando
  apaga os dados persistidos.

## Antes de produção

- Configure `DJANGO_DEBUG=False`.
- Remova `--insecure` do comando `runserver` e use um servidor WSGI/ASGI de
  produção com arquivos estáticos servidos corretamente.
- Remova a rota `/teste-500/` e a view `teste_500`.
- Troque a senha do PostgreSQL por uma senha forte e exclusiva.
- Não versione o `.env`.

## Autenticação e checagens de inicialização

- O rascunho de `User` e `UserManager` já existia em
  `llm_interactive_rpg/app/models/auth_user_model.py`, mas não estava ativo. Foi
  conectado com `AUTH_USER_MODEL = 'app.User'` em `config/settings.py` e
  exportado por `app/models/__init__.py`. O manager cria usuários e
  superusuários; o e-mail é único, obrigatório e normalizado em minúsculas.
- O registro dos modelos do painel foi movido de `app/admin.py` para
  `config/admin.py`; `config/urls.py` carrega esse registro e publica o painel
  em `/admin/`.
- `app/forms.py` usa `get_user_model()` no `RegisterForm`, que pede e-mail e as
  duas senhas. Mensagens de cadastro não revelam se o e-mail existe. O login em
  `app/templates/accounts/login.html` aceita e-mail.
- As senhas usam PBKDF2 e os validadores padrão do Django. As sessões e o CSRF
  usam cookies seguros fora de modo debug; `app/auth.py` limita tentativas
  repetidas de login.
- As migrations antigas foram refeitas: `app/migrations/0001_initial.py`
  cria o usuário customizado e `0002_popular_catalogo_de_itens.py` repovoa os
  itens. Foram aplicadas em um PostgreSQL vazio, sem dados a preservar.
- Já havia uma validação de segredo e configuração PostgreSQL, middleware CSRF,
  hash padrão do Django e healthcheck `pg_isready` no Compose com `web`
  aguardando `db` saudável. Não havia validação agregada das variáveis nem
  teste de conexão no início.
- Foram adicionadas checagens de `DJANGO_SECRET_KEY` e das credenciais
  PostgreSQL ou `DATABASE_URL`, além de conexão com timeout de 3 segundos.
  `config/startup_checks.py` registra sucesso em `info` e falhas em `critical`,
  sem imprimir valores de segredos. `app/apps.py` as executa ao iniciar;
  `manage.py check` também verifica a conexão. `app/main.py` registra falhas
  sem incluir a mensagem potencialmente sensível da exceção.
- O healthcheck e `depends_on: service_healthy` já existiam em
  `docker-compose.yml`; foram mantidos. O arquivo `.env` é ignorado pelo Git.

### Arquivos alterados ou criados

`config/settings.py`, `config/startup_checks.py`, `config/admin.py`,
`config/urls.py`, `app/apps.py`, `app/auth.py`, `app/forms.py`,
`app/models/auth_user_model.py`, `app/models/__init__.py`, `app/main.py`,
`app/signals.py`, `app/templates/accounts/login.html`,
`app/templates/app/hub.html`, migrations do app, `docker-compose.yml`,
`.env.example`, `README.md`, `app/pipeline/test_gemini_dados_banco.py` e testes
em `app/tests.py` e `tests/`. `app/admin.py` foi removido após a mudança.
`config/database.py` não foi alterado.

## Como rodar os testes

Na raiz do projeto, com ambiente e PostgreSQL configurados:

```bash
python llm_interactive_rpg/manage.py test tests --verbosity 2
```

Um arquivo ou um teste específico:

```bash
python llm_interactive_rpg/manage.py test tests.test_startup_checks --verbosity 2
python llm_interactive_rpg/manage.py test tests.test_startup_checks.TestStartupChecks.test_conexao_postgres_falha_sem_registrar_mensagem_sensivel
```

No Docker Compose, suba o serviço PostgreSQL antes de executar os testes:

```bash
docker compose up -d db
docker compose build web
docker compose run --rm --no-deps web python llm_interactive_rpg/manage.py test tests --verbosity 2
```

Testes locais precisam de `DJANGO_SECRET_KEY` e `DATABASE_URL`, ou de
`POSTGRES_HOST`, `POSTGRES_DB`, `POSTGRES_USER` e `POSTGRES_PASSWORD`. No
Compose, `POSTGRES_HOST` é fornecido pelo serviço; o `.env` precisa de
`DJANGO_SECRET_KEY`, `POSTGRES_DB`, `POSTGRES_USER` e `POSTGRES_PASSWORD`.
`GEMINI_API_KEY` só é necessária para habilitar o teste que chama a API real.

A última execução terminou com **71 testes aprovados**; `manage.py check`
identificou **nenhum problema**.
