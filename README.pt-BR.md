# Portal — ponte remota entre instâncias OpenCode

[![tests](https://github.com/mhenrique94/opencode-portal/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/mhenrique94/opencode-portal/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue)

[English](README.md) | **Português (pt-BR)**

Assuma uma sessão aberta em outra instância do OpenCode — por exemplo, o desktop — e
continue a conversa neste chat, como se ela estivesse aqui.

## Índice

- [O que é](#o-que-é)
- [Início rápido](#início-rápido)
- [Como funciona](#como-funciona)
- [Requisitos](#requisitos)
- [Instalação](#instalação)
- [Uso](#uso)
- [Doctor](#doctor)
- [Segurança](#segurança)
- [Limitações](#limitações)
- [Troubleshooting](#troubleshooting)
- [Desenvolvimento](#desenvolvimento)
- [Como contribuir](#como-contribuir)
- [Smoke](#smoke)
- [Status](#status)
- [Licença](#licença)

## O que é

O Portal é uma ferramenta **global** do OpenCode, independente do projeto aberto no chat
local. Ele conecta este chat a uma instância remota do OpenCode para:

- parear um host por link;
- listar e escolher sessões existentes;
- criar uma sessão em uma pasta do host, com validação de caminho;
- enviar mensagens e comandos para a sessão remota;
- acompanhar o turno e receber apenas o texto final do agente, verbatim;
- responder perguntas, formulários e permissões sem sair do chat.

Quem executa o trabalho — LLM, ferramentas, leitura e escrita de arquivos — é o **host**.
O cliente local só envia a mensagem e mostra o resultado.

## Início rápido

1. Clone o repositório e crie os três symlinks — veja [Instalação](#instalação).
2. Anexe o [bloco global do AGENTS.md](#bloco-global-do-agentsmd) ao
   `~/.config/opencode/AGENTS.md`.
3. No host, gere um link de pareamento (`opencode pair` ou `opencode pair --remote`) e
   pareie passando o link pelo `stdin`:
   ```bash
   oc-portal pair <alias> < link.txt
   ```
4. Escolha a instância e a sessão:
   ```bash
   oc-portal list --json
   oc-portal sessions <alias> --json
   oc-portal use <alias> <sessionID>
   # ou crie uma sessão em uma pasta do host:
   oc-portal use <alias> --new-dir <caminho-absoluto-do-host>
   ```
5. No chat, use “conecte ao `<alias>`”, envie mensagens normalmente ou rode
   `/portal <comando> <args>`.

## Como funciona

```
┌──────────────────────────────┐         ┌──────────────────────────────┐
│ Cliente local (este chat)    │         │ Host remoto (OpenCode)       │
│                              │  HTTPS  │                              │
│ skill portal + /portal       │ + Basic │  /api/info, /api/session     │
│        │                     │ ──────► │  /api/project, /api/fs/list  │
│        ▼                     │         │  /api/command, /prompt,      │
│  oc-portal (Python)          │         │  /wait, formulários          │
│   ├─ registro/estado local   │         │  /api/permission             │
│   ├─ fila por chat           │ ◄────── │                              │
│   └─ prompt/wait/extração    │  texto  │  executa LLM e ferramentas   │
└──────────────────────────────┘  final  └──────────────────────────────┘
```

Fluxo:

1. O cliente local guarda o registro das instâncias e o estado ativo de cada chat,
   isolado por `OPENCODE_SESSION_ID`; dois chats podem manter sessões diferentes.
2. O pareamento troca o link por um token, gravado em arquivo com permissão `0600` e
   diretório `0700`.
3. Cada chat escolhe uma instância e uma sessão; o estado ativo fica isolado por chat.
4. Ao enviar, o script usa a API do host (`/prompt` + `/wait`/poll + `/message`) e
   aguarda o turno terminar. Se já houver um envio em andamento no chat, a nova mensagem
   entra em uma fila local FIFO e espera a vez.
5. O texto final da assistant volta verbatim; reasoning e tool calls ficam no host.
6. Formulários e permissões pendentes podem ser respondidos no próprio chat ou no host.

## Requisitos

- **Cliente:** Linux com Python 3.10+ (somente biblioteca padrão; sem `jq`, `curl`,
  `flock`, `sha256sum` ou `uuidgen`).
- **Preflight:** `oc-portal --version` e os comandos validam Python 3.10+ e `fcntl`;
  se faltar, retorna `missing_dependency` (exit 2).
- **Host:** OpenCode com a API HTTP habilitada, em Linux ou Windows. A versão 2.5.x é a
  referência do projeto.
- **Rede:** acesso HTTPS ao host. Em loopback ou rede privada/LAN, `http://` também é
  aceito, com aviso.
- **Autenticação:** Basic auth com usuário `opencode` e o token do pareamento como senha.
- **Instalação:** o clone pode ficar em qualquer diretório; a configuração global usa
  symlinks, nunca cópias.

## Instalação

O repositório é a fonte de verdade. Clone-o em qualquer diretório — os exemplos usam
`~/opencode-portal`; use o diretório que preferir:

```bash
git clone https://github.com/mhenrique94/opencode-portal ~/opencode-portal
```

Se já existir uma cópia antiga nos destinos abaixo, remova-a antes de criar os links.
Depois, crie os três symlinks:

```bash
mkdir -p ~/.local/bin ~/.config/opencode/skills ~/.config/opencode/commands
ln -s ~/opencode-portal/skills/portal ~/.config/opencode/skills/portal
ln -s ~/opencode-portal/commands/portal.md ~/.config/opencode/commands/portal.md
ln -s ~/opencode-portal/bin/oc-portal ~/.local/bin/oc-portal
```

Confirme que os links apontam para o repositório, que `~/.local/bin` está no `PATH` e que
o script responde:

```bash
readlink -f ~/.config/opencode/skills/portal
readlink -f ~/.config/opencode/commands/portal.md
readlink -f ~/.local/bin/oc-portal
oc-portal --version
```

### Preparar o host

O host é a instância do OpenCode que executa o trabalho (LLM, ferramentas e arquivos).
Ele precisa de:

- **OpenCode 2.5.x** em Linux ou Windows, com o servidor HTTP ativo — o mesmo servidor
  da Web UI e da API HTTP. Veja a documentação de Web/servidor do OpenCode em
  <https://opencode.ai/docs/cli/web/>.
- **Acesso a partir do cliente:** rede privada/LAN/VPN (por exemplo, Tailscale) ou um
  túnel público via [OpenTunnel](https://github.com/anomalyco/opentunnel). O túnel é
  público: proteja o host com senha e rotacione o token quando necessário; desligue
  o túnel quando não estiver em uso.

O host **não precisa** de `oc-portal`, desta skill nem deste comando: a paridade de
comandos e skills é manual e diagnosticada por `doctor` (veja [Doctor](#doctor)).

Gere o link de pareamento no host com `opencode pair` (acesso local) ou
`opencode pair --remote` (acesso remoto via OpenTunnel). O link é uma credencial de uso
único; passe-o em texto pelo `stdin` — imagens de QR code não são decodificadas.

### Bloco global do AGENTS.md

O agente só trata a ponte remota como ativa quando o bloco abaixo está no fim de
`~/.config/opencode/AGENTS.md` (arquivo local, fora do repositório). Anexe-o ao arquivo:

```markdown
## Portal (ponte remota)
- Se existir `oc-portal`, rode `oc-portal status --json` no início de cada mensagem.
  Exit 0 com `.active == true`: encaminhe a mensagem com `oc-portal send --json`, texto
  por arquivo/stdin, e responda somente com `.text`, sem comentários locais. Se já houver
  envio em voo, o `send` entra na fila e imprime `na fila…`.
- Exit 1 (sem conexão): comportamento local normal. Exit 2 ou `ok:false`: mostre o erro
  e **não** execute a mensagem localmente.
- Se `send` falhar: mostre `error.message` e não execute localmente. Em `question`/
  `permission_required`, mostre os detalhes e siga a skill `portal` (`answer`/`permit`
  após decisão explícita; `source:"precheck"` → envio normal; `source:"turn"` →
  `send --retry`). Nunca responda/decida sozinho.
- Comandos remotos usam `/portal <nome> <args>`; "desconecte" encerra com `oc-portal off`
  (funciona mesmo com `send` em andamento e limpa a fila).
```

Confirme que o bloco está presente:

```bash
grep -n 'Portal (ponte remota)' ~/.config/opencode/AGENTS.md
```

### Pareamento e rotação de token

Gere um link de pareamento novo no host (`opencode pair` ou `opencode pair --remote` para
acesso remoto). O link é uma credencial de uso único: gere na hora e não o reutilize.
Passe o link ou o texto do QR pelo `stdin`; imagens/PNG não são decodificadas:

```bash
oc-portal pair desktop < link.txt
```

- O alias usa apenas minúsculas, dígitos e hífens.
- Se o QR tiver várias URLs, elas são ordenadas (`https` público → `http` privado/LAN →
  loopback), deduplicadas e tentadas nessa ordem até uma redimir o código. Link que só
  aponta para loopback é rejeitado; gere-o com `opencode pair --remote`.
- Host público exige `https://`; `http://` é aceito apenas em loopback ou rede privada/LAN,
  com aviso no `stderr`.
- O texto e o `--json` mostram o alias, a URL escolhida, o hostname e a versão — nunca o
  token. Confirme com o usuário a URL/hostname escolhidos antes de usar a credencial.
- O token fica em `~/.local/share/opencode/remote/<alias>.token`, com modo `0600`, e é
  gravado pelo script sem aparecer na saída.

Para **rotacionar a URL/token** ou importar um token existente, use `pair --url` e passe o
token pelo `stdin` (nunca em `--url`, argumento ou variável de shell visível):

```bash
oc-portal pair desktop --url https://host.exemplo < token-antigo.token
```

O script valida `/api/info` **antes** de sobrescrever. Se o alias já existir e a validação
falhar (401 ou rede), a URL e o token antigos são preservados; alias novo não é gravado em
falha. Token puro só é aceito junto com `--url`.

A migração **não apaga** o arquivo de token antigo. Depois de confirmar que `/api/info`
responde 200 no alias, remova o arquivo antigo manualmente e confira que o novo está em
`0600`.

## Uso

Com a skill `portal` instalada, o fluxo no chat é:

1. Peça para conectar: “conecte ao desktop”. O agente lista as instâncias (`oc-portal list
   --json`) e as sessões-raiz do host (`sessions`), e você escolhe onde trabalhar.
2. Para uma sessão nova, o agente mostra até 5 projetos recentes (`projects`) e a opção
   “outra pasta”; a navegação usa `browse` (somente diretórios, com `..` e caminho atual)
   ou um caminho absoluto digitado. `use <alias> --new-dir <path>` valida a pasta via
   `fs/list` e cria a sessão. Use caminhos absolutos do host: `~` não é expandido, e
   pastas com espaços, outro drive e caminhos UNC do Windows são aceitos.
3. Depois de conectado, mensagens comuns são enviadas à sessão remota (`oc-portal send
   --json`, texto pelo `stdin`) e o agente mostra apenas o texto final, verbatim. O único
   feedback local é `processando…` (e `na fila…` quando houver envio em andamento).
4. `/portal <comando> <args>` executa um comando na sessão remota. Se o comando não
   existir no host (`command_not_found`), a tarefa é reenviada como prompt natural via
   `send`. Comandos com barra digitados **sem** `/portal` continuam sendo resolvidos pelo
   cliente local.
5. Perguntas e permissões pendentes são mostradas com detalhes; você decide no chat (e o
   agente usa `answer`/`permit`) ou no próprio host. Formulários, permissões `required` e
   pedidos negados exigem decisão explícita; no modo padrão (`--auto`), permissões não
   `required` podem ser auto-aprovadas como `once`; com `--ask`, nada é auto-aprovado.
6. Diga “desconecte” para encerrar, limpar a fila do chat e voltar ao comportamento local.

### Auto-aprovação e `--ask`

`use` grava `auto` no estado ativo. O padrão (`--auto`/`auto:true`) auto-aprova `once`
somente permissões **não** `required`; pedidos `required` e negados nunca são
auto-aprovados. Com `--ask` (`auto:false`), toda permissão é reportada e nada é
auto-aprovado. O usuário decide no chat via `permit` ou no host.

### Fila e concorrência

- A fila é local e FIFO **por chat**: um `send`/`command` por vez; o segundo entra como
  `queued`, imprime `na fila…` e espera a vez. Cada envio recebe seu próprio `idle` e seu
  próprio texto final, na ordem.
- `use` e `off` limpam a fila do chat (itens `queued` e registro em voo); o envio em
  andamento detecta a mudança no próximo poll e sai com `state_changed`/`not_connected`,
  sem regravar estado/fila. A sessão remota continua.
- `send --retry` reusa o `messageID`, o baseline e o tempo do item em voo/falho
  correspondente ao mesmo texto e sessão (`textHash`), evitando duplicar o prompt.
  `--retry` sem item correspondente retorna `invalid_usage`.
- `use --new-dir --retry` reusa o `id` da sessão em criação após timeout, evitando sessões
  duplicadas.
- `command` **não tem idempotência**: o endpoint não aceita `id`; em timeout, avise que o
  comando pode ter sido executado e **não repita automaticamente**. Após pergunta ou
  permissão de `source:"turn"`, não repita o comando; se precisar do texto final, continue
  com `send`. Se a pendência veio da pré-checagem (`source:"precheck"`), o comando ainda
  não foi enviado e pode ser executado depois da resposta.

### Formulários, perguntas e permissões

- `question` retorna o formulário com `{form, source}`. A skill renderiza o formulário de
  forma guiada: título/descrição, opções com labels, seleção única ou múltipla,
  `required`, `options`/`custom`, `when`/`hidden` e default. Após decisão explícita, monte
  o `Form.Answer` e envie o JSON pelo `stdin`:
  `oc-portal answer <formID> --session <sessionID> < resposta.json`.
- `permission_required` retorna `{permission, source}` com ação e recursos. Após decisão
  explícita: `oc-portal permit <requestID> --decision once|always|reject [--message M]`.
- `source` é `precheck` quando o prompt ainda **não** foi enviado: responda e envie
  normalmente (sem `--retry`). É `turn` quando o prompt já foi admitido: responda e use
  `send --retry`, que usa o baseline original e não duplica o prompt.
- `external` (por exemplo, um formulário que exige decisão no host) não é respondível no
  chat: a skill mostra a URL e instrui a resolver no host.
- `answer`/`permit` só aceitam ids da sessão ativa ou de filhas ativas; nunca respondem
  sem input explícito. Ids já resolvidos devolvem `settled:true`.

### Comandos remotos

- `/portal <nome> <args>` (ou `oc-portal command <nome> <args> --json`) executa na sessão
  ativa do host e entra na mesma fila FIFO do chat.
- O comando precisa existir no host; `command_not_found` orienta reenviar a tarefa como
  prompt natural via `send`.
- Em timeout, a ponte avisa que o comando pode ter sido executado e não repete
  automaticamente. Em pergunta/permissão durante o comando, siga a regra de `source`:
  `precheck` pode ser reexecutado após a resposta; `turn` não é repetido.
- `/portal` sem conexão ativa retorna erro claro com instrução para conectar.

### Tarefas longas e background

- `send`/`command` aguardam o término por `/wait` (long-poll) e polling, verificando
  jobs, inbox e sessões ativas; subagentes são aguardados antes do texto final.
- Não há timeout interno que mate a sessão remota. O agente pode rodar o `send` em
  background do harness e reportar o `.text` ao concluir; avise o usuário antes de iniciar
  a tarefa remota.
- Jobs de shell/imagem/vídeo/codemode que continuam rodando quando a sessão fica idle são
  reportados no campo `background` (com `kind`, `id` e título quando disponível), sem
  prender o `send` para sempre.
- Assistant com `finish:"length"` ou `"content-filter"` devolve o texto com aviso no
  `stderr`; `finish:"error"` vira `remote_error`; `no_response` ocorre após um idle novo
  `succeeded` sem texto, ou após `failed`/`interrupted` sem detalhe de erro — a ponte
  nunca inventa resposta nem devolve narração intermediária.

### Desconexão e status

- “desconecte” → `oc-portal off`: remove o estado ativo e a fila do chat; é idempotente e
  funciona mesmo com um `send` em andamento (o envio para no próximo poll; a sessão
  remota continua).
- `oc-portal status --json` lê o estado local **sem rede**: exit `0` quando ativo (com
  `alias`, `sessionID`, `title`, `directory` e contagem da fila), `1` quando inativo
  (inclusive sem `OPENCODE_SESSION_ID`) e `2` quando o estado é inválido.

### Resumo dos comandos

| Comando | Função |
|---------|--------|
| `oc-portal list [--json]` | Lista instâncias registradas e status online/offline/auth. |
| `oc-portal pair <alias> [--url <url>] [--json]` | Pareia por link no stdin ou importa/rotaciona token com `--url` + token no stdin. |
| `oc-portal sessions <alias> [--limit N] [--json]` | Lista sessões-raiz do host (default 20; 1..100). |
| `oc-portal projects <alias> [--json]` | Lista projetos recentes do host (exclui `global`). |
| `oc-portal browse <alias> [path] [--json]` | Navega pastas do host (somente diretórios). |
| `oc-portal use <alias> <sessionID> [--ask\|--auto] [--json]` | Ativa uma sessão existente no chat. |
| `oc-portal use <alias> --new-dir <path> [--title T] [--retry] [--ask\|--auto] [--json]` | Cria e ativa uma sessão em pasta absoluta do host. |
| `oc-portal send [--retry] [--json]` | Envia a mensagem do stdin à sessão ativa. |
| `oc-portal command <name> [args] [--json]` | Executa um comando remoto na sessão ativa. |
| `oc-portal answer <formID> [--session <id>] [--json]` | Responde um formulário com JSON pelo stdin. |
| `oc-portal permit <requestID> --decision once\|always\|reject [--message M] [--session <id>] [--json]` | Responde uma permissão localmente. |
| `oc-portal status [--json]` | Mostra o estado ativo do chat sem rede. |
| `oc-portal off [--json]` | Remove o estado ativo e a fila do chat. |
| `oc-portal doctor <alias> [--dir <path>] [--json]` | Compara comandos/skills locais e do host por nome. |

Flags globais: `--json` (um único documento JSON no stdout), `--help` e `--` (encerra as
flags; o restante vira argumento literal). `--version` é uso direto
(`oc-portal --version`), não flag de subcomando.

Exit codes: `0` sucesso; `1` `status` sem conexão ativa; `2` uso inválido, dependência
ausente ou pré-condição local (`not_connected`, `state_changed`, `unknown_alias`,
`invalid_url`, `invalid_state`, `invalid_answer`, `--retry` sem item, mensagem vazia); `3`
`offline`/`unauthorized`; `4` `remote_error`, `internal_error`, `busy`, `question`,
`permission_required`, `prompt_conflict`, `session_not_found`, `command_not_found` ou
`no_response`; `5` `timeout` de rede/espera.

## Doctor

`oc-portal doctor <alias> [--dir <path>] [--json]` compara os comandos e skills globais
locais com os do host **por nome**:

- comandos locais: `~/.config/opencode/commands/*.md` (nome = arquivo sem `.md`);
- skills locais: `~/.config/opencode/skills/*/SKILL.md` (nome = `name` do frontmatter);
- symlinks de arquivo/diretório são seguidos; o nome `portal` é excluído das listas locais
  e do host;
- consulta `GET /api/command` e `GET /api/skill` no diretório ativo, em `--dir` (caminho
  absoluto do host) ou sem `location` (global) quando não há estado ativo desse alias e
  nem `--dir`;
- reporta `local`, `host`, `missingOnHost`, `onlyOnHost` e `hostVersion` (versão obtida de
  `/api/info`; `null` se o host não informar `version`).

A comparação é **apenas por nome**: scripts, dependências e argumentos de comandos e
skills não são verificados. O comando sai com exit 0 quando o host respondeu, mesmo com
lacunas; o texto informa que a comparação é por nome e que scripts/dependências não são
verificados. A paridade de comandos/skills no host é manual: o host não precisa de
`oc-portal`; copie apenas os comandos/skills de destino para a instância remota. Rode
`doctor` quando um comando falhar no host ou o usuário perguntar o que falta.

## Segurança

- O token é uma credencial: fica apenas em
  `~/.local/share/opencode/remote/<alias>.token`, com modo `0600` e diretório `0700`;
  nunca é impresso, logado, passado em `argv` ou incluído em JSON.
- O link de pareamento é uma credencial de uso único: gere na hora e não reutilize.
- Links e tokens entram por `stdin`; o token fica armazenado em arquivo `0600`.
- Se o token estiver legível por outros usuários, o script tenta corrigir para `0600`; se
  não conseguir, recusa usá-lo.
- O repositório é a fonte de verdade: `~/.config/opencode` e `~/.local/bin` recebem
  apenas symlinks, sem cópias que possam divergir.
- Imagens de QR code não são decodificadas: o pareamento é feito pelo link em texto.
- O túnel OpenTunnel é público: prefira uma rede privada (por exemplo, Tailscale), rotacione
  o token quando necessário e desligue o túnel quando não estiver em uso.

## Limitações

- Cliente Linux apenas (macOS e Windows local estão fora de escopo); o host pode ser Linux
  ou Windows.
- Não há leitura nem edição de arquivos remotos pelo cliente local: todo o trabalho
  acontece no host.
- Reasoning, tool calls e eventos intermediários não são espelhados; o cliente local
  recebe apenas o texto final, exceto por perguntas/permissões pendentes e pelo campo
  `background` de tarefas longas.
- Comandos e skills são locais a cada instância: o host precisa ter os seus, e a paridade
  é manual e **por nome** (`doctor` diagnostica; scripts/dependências não são verificados).
- Comandos com barra digitados sem `/portal` continuam sendo resolvidos pelo cliente
  local (por exemplo, `/implement`).
- O host precisa estar acessível (LAN ou túnel) e previamente pareado; não há descoberta
  automática de rede.
- A criação de sessão com uma pasta nova (`POST /api/session`) **persiste o projeto** no
  host. `browse` (`fs/list`) não persiste, mas também não valida a existência futura da
  pasta: se ela desaparecer antes do primeiro request, o host responde 404 e é preciso
  escolher outra. `~` não é expandido pelo host; informe um caminho absoluto.
- Os endpoints `/api/experimental/session/{id}/wait` e `/api/experimental/job` são
  experimentais do host: se `/wait` não existir, a ponte cai para polling de
  `GET /api/session/{id}`; mudanças nesses endpoints podem exigir atualização. A ponte
  não usa `opencode run`, `GET /api/location` nem `experimental.machines`.
- `command` não tem `id` idempotente no contrato do host; em timeout pode ter sido
  executado e não é repetido automaticamente. `send` usa `messageID` idempotente e aceita
  `--retry`.
- A checagem de sessão ocupada (`busy`) é best-effort e não atômica: a API não tem recusa
  atômica e o host pode aceitar um `steer` concorrente.
- Formulários e permissões `required` nunca são respondidos automaticamente; pedidos
  negados nunca são auto-aprovados. Com `auto:true` (padrão), apenas permissões não
  `required` podem ser auto-aprovadas como `once`; com `--ask`, nada é auto-aprovado.
  `external` só pode ser resolvido no host.

## Troubleshooting

### `unauthorized` (HTTP 401, exit 3)

Token ausente, inválido ou revogado. O estado ativo e a fila são preservados e o token não
é apagado silenciosamente. Gere um link novo e refaça o pareamento
(`oc-portal pair <alias>`) ou rotacione com `oc-portal pair <alias> --url <url>` passando o
token pelo `stdin`. Depois de revalidar a sessão/token, retome com `oc-portal use` ou
`send --retry` conforme o caso.

### `offline` / túnel caído (exit 3)

O host ou o túnel não respondeu (erro de rede ou conexão recusada). Confira o host e o
túnel e rode `oc-portal list` para ver o status (online/offline/auth). Estado e fila são
preservados; quando o host voltar, `send --retry` reusa o `messageID` e não duplica o
prompt. Se o envio caiu no meio de um turno, `send --retry` retoma o item em voo; `--retry`
sem item retorna `invalid_usage`.

### `timeout` (exit 5)

Timeout de rede/espera. Em `send`, o turno remoto pode continuar rodando; o estado e a
fila são preservados. Use `send --retry` (mesmo `messageID`/baseline) ou aguarde o harness
reportar uma tarefa em background. Em `command`, a mensagem avisa que o comando pode ter
sido executado: **não repita automaticamente**; se precisar do resultado, use `send` em
prompt natural. `no_response` aparece quando o host termina sem texto (idle `succeeded` sem
texto, ou `failed`/`interrupted` sem detalhe de erro); reporte e não invente resposta.

### `busy` (exit 4)

A sessão remota está ocupada (`time.busy` presente e `time.idle` ausente ou anterior). A
checagem é best-effort; a ponte não envia o prompt quando detecta `busy`, mas a API não tem
recusa atômica e um `steer` concorrente pode ser aceito pelo host. Aguarde o host terminar
ou escolha outra sessão; não reenvie em loop.

### Formulário ou permissão pendente (`question`/`permission_required`, exit 4)

Não é falha da ponte: é uma decisão do usuário. O estado e o item da fila são preservados.
Mostre o formulário/permissão com detalhes e deixe o usuário decidir no chat
(`answer`/`permit`) ou no host; não responda formulários, permissões `required` nem
negadas sozinho. Use `source`: `precheck` significa que o prompt/comando ainda não foi
enviado — responda e envie normalmente; `turn` significa que o prompt foi admitido —
responda e use `send --retry` (não repita `command` já enviado). Formulários `external`
devem ser resolvidos no host. Com `--ask`, toda permissão é reportada; `required` e
negadas nunca são auto-aprovadas.

### Comando remoto (`command_not_found` e `command`)

Se `/portal <comando>` retornar `command_not_found`, o comando não existe no host:
avise e reenvie a tarefa como prompt natural com `send`. `/portal` sem conexão ativa pede
para conectar primeiro. Em pergunta/permissão durante um comando já enviado (`source` =
`turn`), responda e **não repita** o comando; use `send` se precisar do texto final. Em
timeout de `command`, avise que ele pode ter sido executado e não repita.

### Outros erros comuns

- `prompt_conflict`: o item da fila foi limpo; envie de novo **sem** `--retry`.
- `session_not_found`: a sessão ativa não existe mais no host; rode `oc-portal off` e
  selecione outra sessão.
- `state_changed` / `not_connected`: `use`/`off` mudou o estado ou a fila durante o envio;
  mostre o erro e peça nova conexão, sem regravar estado.
- `invalid_state`: estado ativo inválido ou corrompido; mostre o erro e rode
  `oc-portal off`; não execute a mensagem localmente.
- `invalid_usage`: por exemplo, mensagem vazia, `--retry` sem item, flags incompatíveis ou
  `--dir` não absoluto; corrija a chamada e tente de novo.
- `remote_error`: erro do host (por exemplo, `idle` com `outcome=failed`/`interrupted` e
  detalhe de erro, `finish:"error"` ou `outcome` inválido); mostre a mensagem sem inventar
  resposta.

### Paridade e `doctor`

Se um comando ou skill local não existir no host, rode `oc-portal doctor <alias>` (ou com
`--dir <caminho-absoluto-do-host>`). A comparação é por nome, segue symlinks locais e
exclui `portal`; o texto informa a versão do host (`hostVersion`) e as lacunas nos dois
sentidos. Scripts e dependências não são verificados. O exit é 0 mesmo com lacunas; a
paridade é manual (instale os arquivos de destino no host). Verifique também os symlinks
locais com `readlink -f ~/.config/opencode/skills/portal` e
`readlink -f ~/.config/opencode/commands/portal.md`.

## Desenvolvimento

Requisitos: Python 3.10+ e somente biblioteca padrão — sem dependências externas.
Cliente Linux; host Linux ou Windows.

```bash
# compila o script e os testes
python3 -m compileall bin/oc-portal tests

# suíte completa (410 testes; ~2,5 min)
python3 -m unittest discover -s tests

# um arquivo de teste isolado
python3 -m unittest discover -s tests -p 'test_queue.py' -v
```

Não é necessário instalar os symlinks para rodar os testes.

| Caminho | Conteúdo |
|---------|----------|
| `bin/oc-portal` | CLI e implementação (script Python único, biblioteca padrão) |
| `skills/portal/SKILL.md` | Skill `portal` usada pelo agente no chat |
| `commands/portal.md` | Comando `/portal` |
| `tests/` | Suíte `unittest`, servidor HTTP mock e fixtures de caminhos do Windows |
| `.github/workflows/tests.yml` | CI: `compileall` + `unittest` no Ubuntu com Python 3.10 |
| `README.md` / `README.pt-BR.md` / `LICENSE` | Documentação e licença MIT |

O CI roda em `push` para `main` e em `pull_request` para qualquer PR.

## Como contribuir

O guia completo está em [CONTRIBUTING.pt-BR.md](CONTRIBUTING.pt-BR.md); relatos privados de
vulnerabilidade seguem o [SECURITY.pt-BR.md](SECURITY.pt-BR.md).

O fluxo é: issue (com os templates) → branch a partir da `main` → PR focado → CI verde →
revisão e merge. Antes de abrir o PR, rode `python3 -m compileall bin/oc-portal tests` e
`python3 -m unittest discover -s tests`.

- Nunca commite tokens, links de pareamento reais, `.env` ou logs com `Authorization`;
  use valores dummy em exemplos e testes.
- A documentação canônica é em inglês, com espelho em pt-BR (`README.md` /
  `README.pt-BR.md`, `CONTRIBUTING.md` / `CONTRIBUTING.pt-BR.md`,
  `SECURITY.md` / `SECURITY.pt-BR.md`); issues, pull requests e mensagens de commit podem
  ser em inglês ou pt-BR. Mudanças de comportamento atualizam `README.md` e
  `README.pt-BR.md` e, quando aplicável, `skills/portal/SKILL.md` e
  `commands/portal.md`.

## Smoke

Checklist manual no host real (não roda no CI; use uma pasta temporária e uma sessão
descartável, e nunca imprima tokens):

- [ ] `oc-portal --version` sai 0; `oc-portal list --json` mostra a instância como
      `online`.
- [ ] `oc-portal sessions <alias> --json` lista as sessões-raiz do host, mais recentes
      primeiro.
- [ ] `oc-portal browse <alias> <caminho-absoluto-do-host>` lista somente diretórios,
      incluindo caminho com espaços/outro drive/UNC no Windows; `..` volta ao pai.
- [ ] Crie uma pasta temporária no host e rode
      `oc-portal use <alias> --new-dir <caminho-temporário>`; confirme com
      `oc-portal status --json` (exit 0 e sessão ativa).
- [ ] `printf '%s' 'responda apenas: pong' | oc-portal send --json` devolve `.text`
      igual a `pong`, verbatim; nenhum token aparece em stdout/stderr.
- [ ] Provoque uma pergunta/permissão no host: `send`/`command` retorna `source` e o agente
      mostra os detalhes; responda no chat com `answer`/`permit` (ou no host); `precheck`
      → envio normal, `turn` → `send --retry`; `command` não é repetido após `turn`.
- [ ] `/portal <comando> <args>` executa na sessão ativa; comando inexistente cai para
      `send`; timeout avisa e não repete.
- [ ] Com o modo ponte ativo, o agente remoto acessa uma pasta externa absoluta permitida
      pelas permissões do host.
- [ ] `oc-portal doctor <alias>` responde com a versão do host e as lacunas por nome,
      sem incluir `portal`; exit 0.
- [ ] `oc-portal off` remove estado e fila; `oc-portal status --json` sai 1; delete a
      sessão de teste no host (interface ou API); confirme que nenhum token foi impresso
      ou passado em `argv`.

## Status

Implementado na versão `0.1.0`: CLI completa (`list`, `pair`, `sessions`, `projects`,
`browse`, `use`, `send`, `command`, `answer`, `permit`, `status`, `off`, `doctor`), skill
`portal`, comando `/portal`, instalação por symlinks, testes unitários/integração com mock
no CI (Ubuntu, Python 3.10+) e documentação de uso, segurança, limitações, troubleshooting
e smoke.

## Licença

[MIT](LICENSE) © 2026 Marcelo Silva
