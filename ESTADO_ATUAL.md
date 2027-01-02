# Estado atual do projeto

Atualizado em 2027-01-02.

## Resumo

O projeto é um RPG interativo em português com Django, PostgreSQL, Redis,
Gemini, React em islas Vite e um motor Python de regras. Ele oferece uma
interface web, uma demonstração interativa em terminal e scripts de avaliação
da interpretadora e do narrador.

O ciclo principal é:

1. o jogador descreve uma ação;
2. o parser Gemini transforma o texto em uma intenção estruturada;
3. a bridge valida IDs e monta um `PedidoMotor`;
4. o motor aplica regras, rolagens, custos e efeitos;
5. o narrador Gemini recebe apenas o resultado mecânico e produz a narração;
6. o resultado final atualiza a ficha, a cena e o estado da campanha.

Nenhuma das chamadas ao Gemini calcula dano, decide dificuldade numérica,
rola dados ou altera diretamente personagem, cena ou inventário.

## O que está implementado

### Aplicação Django

- Cadastro e login com e-mail normalizado em minúsculas.
- Proteção de login com Turnstile após falhas consecutivas e bloqueio por IP.
- Hub do jogador, criação e exclusão de campanhas e cadastro de personagens.
- Limite de três campanhas por usuário, incluindo campanhas inativas.
- Campanhas próprias persistidas no PostgreSQL.
- Painel administrativo para consultar dados do jogo.
- Páginas personalizadas de erro 404 e 500.
- Arquivos estáticos organizados para desenvolvimento local e Docker.

### Fichas e equipamento

- Ficha persistida com atributos, pelagem, ofício, defeito, corações,
  infecção, ouro, dívidas, equipamentos, inventário, condições e técnicas.
- Criação de ficha vinculada a uma campanha própria ativa.
- Kits iniciais selecionados pela coluna do ofício.
- Campo de arma favorita adicionada à ficha.
- Ataques comuns sem arma explícita usam a arma favorita equipada quando ela
  for uma arma válida; caso contrário, procuram outra arma equipada adequada.
- Ataques sem arma disponível pedem esclarecimento em vez de selecionar um
  equipamento aleatório.
- Ação de equipar, inventário por ID com quantidades e catálogo de itens.
- Migração `0006_character_favorite_weapon.py` adiciona `arma_favorita_id`.

### Cenários e progressão

- Cenários disponíveis em Aúria, Obsidiana e Vesper.
- A cena atual contém local, saídas, sinais aceitos, NPCs, objetos e inimigos.
- Estado de missão separado da descrição narrativa:
  disponível, em andamento, concluída, recusada ou cancelada.
- Saídas podem exigir sinal, missão, combate ou outro bloqueio diegético.
- A progressão valida IDs vindos do parser antes de aplicar sinais.
- Sinais implícitos da saída são aplicados somente ao atravessar uma saída
  não bloqueada.
- Transições preservam estados de inimigos por cena e armam aparições baseadas
  em flags.
- O cenário demonstra missão de escolta, pagamento, conclusão e consequências.

### Regras do motor

- Dificuldades oficiais: Fácil 8, Média 12, Difícil 16 e Absurda 20.
- Teste com `d20 + atributo`, vantagem e desvantagem.
- Um 20 natural garante sucesso; um 1 natural é mancada.
- Ataques usam Defesa e proteção. Dano crítico é dobrado e proteção não deixa
  dano negativo.
- Estilingues consumem pedras; recolher pedra exige Manha contra Fácil.
- Personagem pode ficar Caído, levantar, usar bananas ou ativar Cura Dramática.
- Infecção máxima causa morte e zumbificação; três falhas ao levantar causam
  morte do personagem.
- NPC agredido pode ser convertido em inimigo. Quando seus corações chegam a
  zero, o estado é marcado como morto, em vez de deixá-lo somente Caído.
- Turnos, recargas, efeitos temporários e usos de técnicas avançam apenas para
  ações executadas.
- Inimigos vivos com configuração de ataque reagem após a ação e a confirmação
  da rolagem. Ações bloqueadas ou pendentes não consumem turno.
- NPCs sem configuração de ataque não são inimigos hostis automaticamente.

### Conversa, negociação e consequências

- NPCs possuem personalidade, interesses, resistência social e memória local.
- A memória guarda humor, fatos conhecidos, acordos e marcação de segredo.
- Humor varia de furioso a simpático e altera a dificuldade social.
- Abordagens implementadas: persuadir, intimidar, enganar e pechinchar.
- Persistência de negociação em `cena["social"]`, incluindo falhas e teto.
- Sucesso social pode revelar o segredo do NPC uma única vez.
- Ataques a NPCs deixam testemunhas desconfiadas e podem cancelar contratos.
- Consequências de agressão podem alterar flags e a missão do cenário.

### Parser, narrador e segurança

- Parser classificado em intenção, alvo, ação, equipamento, dificuldade,
  sinais, destino e abordagem social.
- Perguntas pendentes impedem o motor até haver esclarecimento.
- Para ataques comuns com alvo claro, o parser não deve pedir arma: o motor
  escolhe a arma favorita ou outra arma equipada.
- IDs do parser são validados contra catálogos e entidades da cena.
- O narrador recebe dados mecânicos estruturados, não instruções para recalcular.
- Divergências entre a narração e o resultado mecânico são detectadas em casos
  objetivos, como ataque que acerta mas foi narrado como erro ou NPC morto que
  foi narrado apenas como derrotado.
- O narrador tenta outro modelo Gemini em falhas transitórias e usa fallback
  determinístico em falha persistente.
- Há proteções contra prompt injection e contra conteúdo não autorizado.

### Interface web

- Django renderiza todas as páginas; React é usado como islas Vite.
- Islas existentes: fundo Tetragon, carrossel de introdução e dado 3D.
- O dado usa Three.js pela CDN. Sem WebGL2 ou CDN disponível, degrada para 2D.
- Os estilos podem ser testados por `?estilo=realista`, `?estilo=meio-termo`
  ou `?estilo=cartoon`.
- Sem build do frontend ou com JavaScript desligado, a página mantém o HTML
  servido pelo Django.
- `app/static/dist/` não é versionado e deve ser gerado no deploy.

## Estrutura relevante

- `llm_interactive_rpg/app/motor/regras_engine.py`: motor mecânico.
- `llm_interactive_rpg/app/motor/progressao.py`: cenas e status de missão.
- `llm_interactive_rpg/app/motor/social.py`: humor, memória e negociação.
- `llm_interactive_rpg/app/pipeline/parser_ia.py`: interpretação do texto.
- `llm_interactive_rpg/app/pipeline/motor_bridge.py`: validação e pedido ao motor.
- `llm_interactive_rpg/app/pipeline/narrador_ia.py`: narração e checagem objetiva.
- `llm_interactive_rpg/app/views.py`: fluxos web e persistência da campanha.
- `llm_interactive_rpg/app/cenarios/*.json`: cenários de Aúria, Obsidiana e Vesper.
- `llm_interactive_rpg/app/regras/*.json`: tabelas oficiais do sistema.
- `llm_interactive_rpg/frontend/src`: islas React.
- `tests/`: testes unitários e de integração.
- `evals/`: avaliações reais da interpretadora e de conversas completas.

## Como validar

Sem Gemini:

```bash
python -m unittest discover -s tests -v
python llm_interactive_rpg/app/regras/validar.py
```

Dentro do projeto Django:

```bash
python llm_interactive_rpg/manage.py check
python llm_interactive_rpg/manage.py makemigrations --check --dry-run
python llm_interactive_rpg/manage.py migrate
python llm_interactive_rpg/manage.py test tests --verbosity 2
```

Com Docker:

```bash
docker compose run --rm --no-deps web python -m unittest discover -s tests -v
docker compose run --rm --no-deps web python llm_interactive_rpg/app/regras/validar.py
docker compose run --rm --no-deps web python llm_interactive_rpg/manage.py check
```

Build do frontend:

```bash
cd llm_interactive_rpg/frontend
npm install
npm run build
```

## Verificações já realizadas

- Validação dos arquivos JSON oficiais concluída com sucesso.
- Build de produção das islas React concluído com sucesso.
- Docker: PostgreSQL e Redis estão ativos; o serviço web está em execução.
- Django não estava instalado no Python local usado para a conferência.
- Uma execução direta de `python -m unittest discover -s tests -v` precisou
  ser feita com o diretório Django no `PYTHONPATH`; sem isso, módulos
  `app` e `config` podem não ser encontrados.
- Há alterações locais não commitadas em código, testes e um JSON de outbox.
  Também existe a migração não rastreada `0006_character_favorite_weapon.py`.

## Limitações atuais

- A partida web persistida guarda ficha e estado da campanha, mas a demonstração
  continua usando estado de sessão e não é retomada como uma jornada completa.
- O terminal mantém personagem e cena em memória apenas durante a execução.
- Técnicas táticas, eventos ambientais e reações autônomas completas ainda não
  estão implementadas.
- NPCs não têm uma árvore completa de rotina ou geração de jornada.
- Algumas ações dependem de contexto suficiente ou de um alvo presente na cena.
- "Continuar Jogo" ainda não conecta a partida com ficha e convites do backend.
- As configurações atuais do Compose são voltadas a desenvolvimento e não
  substituem as configurações necessárias para produção.
