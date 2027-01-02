# LLM Interactive RPG

## Configuração

Crie o arquivo `.env` na raiz do projeto a partir do exemplo:

```bash
cp .env.example .env
```

Gere uma chave secreta com `python3 -c "import secrets; print(secrets.token_urlsafe(50))"` e coloque o resultado no `.env` como valor de `DJANGO_SECRET_KEY`. Não compartilhe nem envie esse arquivo para o Git.

Obtenha uma chave da Gemini API e configure `GEMINI_API_KEY` no mesmo arquivo. Opcionalmente, use `GEMINI_PARSER_MODEL` e `GEMINI_NARRATOR_MODEL` para escolher, respectivamente, os modelos da interpretação e da narração; ambos usam `gemini-3.5-flash-lite` quando omitidos.

O login exige Cloudflare Turnstile após três falhas consecutivas para o mesmo e-mail e IP. Configure `TURNSTILE_SITE_KEY` e `TURNSTILE_SECRET_KEY` no `.env`; a chave secreta só é usada no servidor. O contador expira após `LOGIN_FAILURE_WINDOW_SECONDS` (900 segundos por padrão). O limite por IP é configurado por `LOGIN_RATE_LIMIT_ATTEMPTS`, `LOGIN_RATE_LIMIT_WINDOW_SECONDS` e `LOGIN_RATE_LIMIT_BLOCK_SECONDS`. Para testar localmente, use as chaves de teste oficiais do Turnstile: site key `1x00000000000000000000AA` e secret key `1x0000000000000000000000000000000AA`; substitua-as por chaves próprias antes de publicar.

As duas etapas consultam os modelos ativos que suportam `generateContent` e ignoram variantes de imagem, preview e modelos não Gemini. Em falhas transitórias (indisponibilidade, limite de requisições ou erro temporário), o pipeline avança para outro modelo de texto ativo. Após o modelo principal, o parser prioriza os modelos mais econômicos: `flash-lite`, depois `flash` e, por fim, `pro` ou demais modelos. Erros definitivos e respostas inválidas do parser não são ocultados por outro modelo. A descoberta é armazenada em cache por um curto período e usa uma lista reserva se a consulta à API falhar.

## Executar localmente

O desenvolvimento local também usa PostgreSQL. Inicie o serviço do banco pelo
Compose antes do Django; o PostgreSQL fica disponível em `localhost:55432` e o
Redis em `localhost:6379`:

```bash
docker compose up -d db redis
```

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python llm_interactive_rpg/manage.py runserver
```

Antes de criar contas, aplique as migrações com `python llm_interactive_rpg/manage.py migrate`.
A página inicial oferece cadastro e login; após entrar, o hub fica disponível em
`/hub/`. Em "Nova Jornada", crie uma ficha em `/fichas/nova/`, vinculando-a a
uma campanha ativa própria sem ficha ou criando uma campanha. Escolha um kit da
coluna do ofício; ofícios com itens fixos não precisam de kit. "Continuar Jogo"
abre a lista de campanhas, mas a partida com a ficha salva e os convites ainda não
estão conectados ao backend. O cadastro salva e-mail e senha; o campo de gênero
do protótipo não é persistido. O e-mail também é usado para entrar e é salvo em
minúsculas; tentativas repetidas de login são temporariamente bloqueadas.

Em `/campanhas/`, consulte e exclua suas campanhas. Cada usuário pode ter até
três campanhas, incluindo as inativas; campanhas existentes acima do limite são
mantidas, mas novas só podem ser criadas após reduzir o total abaixo do limite.
A exclusão permanente também remove a ficha e os NPCs associados, sem alterar
o catálogo geral de itens. Campanhas ativas sem ficha podem receber uma mesmo
quando o limite foi atingido.

As páginas personalizadas de erros 404 e 500 aparecem quando `DJANGO_DEBUG=False`
no `.env` e o endereço acessado está em `DJANGO_ALLOWED_HOSTS`. Com debug ativado,
o Django exibe suas páginas técnicas de erro. Após alterar o `.env`, reinicie o
servidor; no Docker, recrie o serviço com `docker compose up -d --force-recreate web`.
Para testá-las, acesse uma rota inexistente ou `/teste-500/`. O `.env.example`
habilita `DJANGO_SERVE_STATIC_DEV=True` para que o servidor local sirva CSS e
JavaScript mesmo com debug desativado. Essa opção é exclusivamente para
desenvolvimento: em produção, desative-a e configure um servidor próprio para os
arquivos estáticos. O Compose também usa `runserver --insecure` para desenvolvimento.
Os arquivos estáticos da aplicação e das páginas de erro ficam em
`llm_interactive_rpg/app/static/`, organizados nos diretórios `app/` e `error/`.

O link "Experimentar partida de demonstração" no hub abre `/jogo/`. Descreva
uma ação e ative o dado: o Gemini interpreta a ação, o motor executa as regras e
o narrador recebe o resultado do motor. A demonstração usa Bongo Chulé e uma
cena de exemplo; seu estado fica na sessão de login e não altera campanhas.
Algumas ações não exigem rolagem ou precisam de esclarecimento. É necessário
configurar `GEMINI_API_KEY` para interpretar ações.

O dado 3D usa Three.js 0.160.0 carregado pela CDN unpkg; sem acesso à CDN ou
sem WebGL2, a tela usa o dado 2D. Para experimentar os estilos do dado, acrescente
`?estilo=realista`, `?estilo=meio-termo` ou `?estilo=cartoon` à URL do jogo.
Se uma requisição expirar, recarregue a página antes de tentar novamente: a ação
pode ter sido processada pelo servidor.

Para testar o pipeline atual no terminal:

```bash
python main.py
```

O terminal mantém a ficha e a cena simuladas em memória durante a sessão. A primeira
etapa Gemini interpreta a intenção e classifica dificuldades; o motor em Python aplica
regras, rola os dados e atualiza personagem e alvos. Uma segunda etapa Gemini recebe
somente o resultado final do motor e o transforma em uma narração curta, sem permissão
para recalcular ou alterar o estado. Configure `GEMINI_API_KEY` para usar o terminal.
Depois de cada ação executada, inimigos vivos configurados reagem uma vez: o motor
resolve o teste contra a Defesa, aplica dano e proteção e inclui a reação na narração.
Uma rolagem pendente não provoca ataque até ser confirmada; ações bloqueadas não
consomem turno. Inimigos sem configuração de ataque e reações táticas de NPCs ainda
não agem.
Se a narração falhar de forma transitória, o pipeline tenta uma vez outro modelo ativo;
se continuar falhando, o terminal usa um fallback baseado nos fatos mecânicos. A ficha e os inimigos de exemplo são apenas dados de demonstração.
Por padrão, a ficha de teste selecionada é `bongo_chule`, carregada de
`llm_interactive_rpg/app/regras/exemplos_de_ficha.json` ao iniciar. Os
corações, a infecção inicial e as técnicas disponíveis são inicializados com
base nas regras; as alterações durante a sessão não são gravadas no arquivo.

As regras oficiais ficam em `llm_interactive_rpg/app/regras/`. O inventário
usa um mapa de IDs para quantidades, separado da lista de equipamentos. Ações
incompletas são interrompidas sem consumir recursos. Para levantar quando Caído,
solicite explicitamente levantar; ataques e movimentos são bloqueados. O objetivo
da cena de demonstração é derrotar o rato, e uma transição solicitada depois
disso encerra a cena. Dormir avança o dia apenas sem evento pendente.

Execute os testes sem acesso à API Gemini e valide os dados:

```bash
python -m unittest discover -s tests -v
python llm_interactive_rpg/app/regras/validar.py
```

Para avaliar as frases da interpretadora com a API Gemini:

```bash
python evals/rodar_interpretadora.py
```

Para jogar conversas inteiras, com fala, memória, negociação e violência, e
comparar modelos de narrador:

```bash
python evals/rodar_conversas.py --conversa C01_mil_pecas --narrador gemini-3.5-flash-lite
```

Na cota gratuita, rode uma ou duas conversas por vez: o script espera o limite
por minuto, mas não o diário. Leia também os textos; a nota só cobre falhas objetivas.

Os dois comandos fazem chamadas reais ao Gemini e consomem cota. O primeiro também aceita
`--categoria`, `--limite` e `--pausa` para filtrar ou espaçar as chamadas; não
faz parte do CI.

Consulte [ESTADO_ATUAL.md](ESTADO_ATUAL.md) para os contratos e limites atuais.

## Frontend (ilhas React + Vite)

O Django continua renderizando todas as páginas. O React entra como "ilhas" montadas só onde existe o
container (`#tetragon-bg-root`, `#tetragon-intro-carousel-root`, `#tetragon-dice-root`). Sem build (ou com JS
desligado) as páginas degradam para o HTML do servidor.

```bash
cd llm_interactive_rpg/frontend
npm install
npm run build     # gera app/static/dist/ (+ .vite/manifest.json), lido pela template tag {% vite_assets %}
npm run dev       # HMR em http://localhost:5173; rode o Django com TETRAGON_VITE_DEV=1
```

- Componentes do React Bits ficam em `frontend/src/components/reactbits/` (código-fonte copiado do registro oficial).
- O dado expõe `window.TetragonDice.roll({ sides, result, label, modifier, onSettled })`; `result` pode ser
  um número, uma Promise ou uma função chamada quando o jogador arremessa. O número vem sempre do motor de regras.
- `app/static/dist/` não é versionado: rode `npm run build` no deploy.

## Executar com Docker

O Compose inicia o Django e um PostgreSQL 16. O banco persiste no volume
`postgres_data`, e as migrações são aplicadas automaticamente antes de iniciar
o servidor. O serviço web usa os resolvedores DNS públicos do Google e da
Cloudflare para acessar a API Gemini mesmo quando o DNS encaminhado pelo Docker
estiver indisponível. Para preparar uma máquina nova sem `.env`, copie
`.env.example` para `.env`. Gere uma `DJANGO_SECRET_KEY` própria e defina uma
senha para `POSTGRES_PASSWORD` antes de compartilhar o ambiente.
O Compose lê esses valores do ambiente ou do arquivo `.env`; não coloque o
arquivo `.env` no Git.

```bash
test -f .env || cp .env.example .env
docker compose up --build
```

A aplicação fica disponível em http://localhost:8000.

Para parar os serviços sem apagar os dados, use `docker compose down`. Para
apagar também o banco persistido, use `docker compose down -v`.

Para testar o fluxo de leitura no terminal dentro do mesmo ambiente:

```bash
docker compose run --rm web python main.py
```

As configurações atuais são para desenvolvimento e não são adequadas para produção.
