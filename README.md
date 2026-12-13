# Portal — ponte remota entre instâncias OpenCode

Assuma uma sessão aberta em outra instância do OpenCode — por exemplo, o desktop — e
continue a conversa neste chat, como se ela estivesse aqui.

> **Status: em construção.**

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

Fluxo previsto, ainda não implementado:

1. O cliente local guarda o registro das instâncias e o estado ativo de cada chat.
2. O pareamento troca o link por um token, gravado em arquivo com permissão `0600`.
3. Cada chat escolhe uma instância e uma sessão; o estado fica isolado por chat.
4. Ao enviar, o script usa a API do host (`/prompt` + `/wait`/poll + `/message`) e
   aguarda o turno terminar.
5. O texto final da assistant volta verbatim; reasoning e tool calls ficam no host.
6. Formulários e permissões pendentes podem ser respondidos no próprio chat ou no host.

## Requisitos

- **Cliente:** Linux com Python 3.10+ (somente biblioteca padrão; sem `jq`, `curl`,
  `flock`, `sha256sum` ou `uuidgen`).
- **Host:** OpenCode com a API HTTP habilitada, em Linux ou Windows. A versão 2.5.x é a
  referência do projeto.
- **Rede:** acesso HTTPS ao host. Em loopback ou rede privada/LAN, `http://` também é
  aceito.
- **Autenticação:** Basic auth com usuário `opencode` e o token do pareamento como senha.
- **Instalação:** o clone do repositório precisa ficar em `~/Github/opencode-portal`; a
  configuração global usa symlinks, nunca cópias.

## Status

Em construção. Hoje o repositório tem apenas a licença MIT e este README. Ainda faltam:
script `oc-portal`, skill `portal`, comando `/portal`, testes, CI, documentação de
uso/instalação e validação de ponta a ponta.

## Segurança

- O token é uma credencial: fica apenas em
  `~/.local/share/opencode/remote/<alias>.token`, com modo `0600` e diretório `0700`;
  nunca é impresso, logado, passado em `argv` ou incluído em JSON.
- O link de pareamento é uma credencial de uso único: gere na hora e não reutilize.
- Tokens e links entram por `stdin`; o token fica armazenado em arquivo `0600`.
- Se o token estiver legível por outros usuários, o script tenta corrigir para `0600`;
  se não conseguir, recusa usá-lo.
- O repositório é a fonte de verdade: `~/.config/opencode` e `~/.local/bin` recebem
  apenas symlinks, sem cópias que possam divergir.
- Imagens de QR code não são decodificadas: o pareamento é feito pelo link em texto.

## Limitações

- Cliente apenas **Linux**; macOS e Windows local estão fora de escopo. O host pode ser
  Linux ou Windows.
- Não há leitura nem edição de arquivos remotos pelo cliente local: todo o trabalho
  acontece no host.
- Reasoning, tool calls e eventos intermediários não são espelhados; o cliente local
  recebe apenas o texto final, exceto por perguntas/permissões pendentes.
- Comandos e skills são locais a cada instância: o host precisa ter os seus, e a paridade
  é manual.
- Comandos com barra digitados sem `/portal` continuam sendo resolvidos pelo cliente
  local.
- O host precisa estar acessível (LAN ou túnel) e previamente pareado; não há descoberta
  automática de rede.
- A criação de sessão com uma pasta nova também registra o projeto no host.

## Licença

[MIT](LICENSE) © 2026 Marcelo Silva
