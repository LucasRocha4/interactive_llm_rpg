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

- Templates: `llm_interactive_rpg/templates/404.html` e `500.html`.
- CSS: `llm_interactive_rpg/static/css/404.css` e `500.css`.
- JavaScript: `llm_interactive_rpg/static/js/404.js` e `500.js`.
- `TEMPLATES[0]['DIRS']` aponta para a pasta `templates`; `STATICFILES_DIRS`
  aponta para `static`.

Com `DEBUG=False`, o Django escolhe `404.html` e `500.html` automaticamente.
O handler 404 padrão fornece `request_path`; não foi necessário criar um
`handler404` próprio. A rota temporária `/teste-500/` levanta uma exceção para
exibir a página 500. Remova a rota e a view `teste_500` depois do teste.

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
