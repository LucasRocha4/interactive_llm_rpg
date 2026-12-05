# LLM Interactive RPG

## Configuração

Crie o arquivo `.env` na raiz do projeto a partir do exemplo:

```bash
cp .env.example .env
```

Gere uma chave secreta com `python3 -c "import secrets; print(secrets.token_urlsafe(50))"` e coloque o resultado no `.env` como valor de `DJANGO_SECRET_KEY`. Não compartilhe nem envie esse arquivo para o Git.

Obtenha uma chave da Gemini API e configure `GEMINI_API_KEY` no mesmo arquivo. Opcionalmente, use `GEMINI_PARSER_MODEL` e `GEMINI_NARRATOR_MODEL` para escolher, respectivamente, os modelos da interpretação e da narração; ambos usam `gemini-3.5-flash-lite` quando omitidos.

As duas etapas consultam os modelos ativos que suportam `generateContent` e ignoram variantes de imagem, preview e modelos não Gemini. Em falhas transitórias (indisponibilidade, limite de requisições ou erro temporário), o pipeline avança para outro modelo de texto ativo. Após o modelo principal, o parser prioriza os modelos mais econômicos: `flash-lite`, depois `flash` e, por fim, `pro` ou demais modelos. Erros definitivos e respostas inválidas do parser não são ocultados por outro modelo. A descoberta é armazenada em cache por um curto período e usa uma lista reserva se a consulta à API falhar.

## Executar localmente

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python llm_interactive_rpg/manage.py runserver
```

Antes de criar contas, aplique as migrações com `python llm_interactive_rpg/manage.py migrate`.
A página inicial oferece cadastro e login; após entrar, o hub fica disponível em
`/hub/`. O hub apresenta uma demonstração visual: iniciar ou continuar jornadas e
convidar amigos ainda não estão conectados ao backend. O cadastro salva nome de
usuário, email e senha; o campo de gênero do protótipo não é persistido.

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

Consulte [ESTADO_ATUAL.md](ESTADO_ATUAL.md) para os contratos e limites atuais.

## Executar com Docker

O Compose inicia o Django e um PostgreSQL 16. O banco persiste no volume
`postgres_data`, e as migrações são aplicadas automaticamente antes de iniciar
o servidor. Para preparar uma máquina nova sem `.env`, copie `.env.example` para
`.env`. Gere uma `DJANGO_SECRET_KEY` própria e defina uma senha para
`POSTGRES_PASSWORD` antes de compartilhar o ambiente.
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
