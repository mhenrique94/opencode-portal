---
name: portal
description: >-
  Use when the user wants to connect this chat to another OpenCode instance, send
  messages to a remote session, run a remote slash command, list remote
  sessions/projects/folders, or disconnect. Triggers: "conecte ao desktop", "conecte ao
  <alias>", "portal", "modo remoto", "desconecte".
---

# Portal — ponte remota

Esta skill conecta o chat atual a uma sessão aberta em outra instância do OpenCode. O
host executa o trabalho; este chat apenas envia mensagens e mostra o texto final.

## Conexão

1. Rode `oc-portal list --json` e apresente uma tabela numerada com alias, hostname,
   versão e status (online/offline/auth). Peça ao usuário para escolher uma instância.
2. Rode `oc-portal sessions <alias> --json` e apresente as sessões-raiz, mais recentes
   primeiro, com id, título, diretório e último uso. Inclua a opção de criar uma nova
   sessão.
3. Para uma nova sessão, mostre `oc-portal projects <alias> --json` (5 recentes) e a opção
   "outra pasta". Navegue com `oc-portal browse <alias> <path> --json`, usando `parent`
   para voltar (`..`), ou aceite um caminho absoluto digitado pelo usuário.
4. Feche com `oc-portal use <alias> <sessionID>` ou
   `oc-portal use <alias> --new-dir <path>`; use `--ask` quando o usuário quiser revisar
   todas as permissões. Em retry de uma sessão nova, use
   `oc-portal use <alias> --new-dir <path> --retry`.
5. Ao parear, mostre a URL/hostname escolhidos e peça confirmação antes de usar o token.
   Nunca imprima o token.

## Modo ponte

- A cada mensagem comum do usuário, rode `oc-portal send --json`, com o texto por
  arquivo temporário ou `stdin`; nunca passe o texto em `argv`.
- Exiba apenas o campo `.text`, verbatim, sem prefixo, resumo ou comentário local.
- O único feedback local permitido é `processando…` e, se já houver envio em voo no
  mesmo chat, `na fila…`.
- Não use ferramentas locais para executar o trabalho remoto.
- Com `--ask`, avise que as permissões serão reportadas para decisão.

## Comandos remotos

- `/portal <nome> <args>` vira `oc-portal command <nome> <args> --json`.
- Se o host responder `command_not_found`, avise que o comando não existe lá e reenvie a
  tarefa como prompt natural via `send`.
- Comandos com barra digitados sem `/portal` continuam locais (por exemplo, `/implement`).

## Formulário/permissão

- Em `question`, renderize o formulário de forma guiada: título/descrição, opções com
  labels, seleção única ou múltipla, `required`, `options`/`custom`, `when`/`hidden` e
  default.
- Pergunte ao usuário e monte a resposta com as chaves/valores exatos. Se a decisão for
  no chat, rode `oc-portal answer <formID> --session <id>` com o JSON por `stdin`.
- Em `permission_required`, mostre ação e recursos. Se o usuário decidir no chat, rode
  `oc-portal permit <requestID> --decision once|always|reject`.
- Permissões `required` e pedidos negados nunca são auto-aprovados, mesmo com
  `auto:true`; eles sempre exigem decisão explícita.
- Nunca responda nem decida sozinho. Use `error.source`: `precheck` → responda e envie
  normalmente; `turn` → `send --retry`. Para `command`, não repita se ele já foi enviado.
- `external` mostra a URL e instrui o usuário a resolver no host.

## Desconexão

- "desconecte" ou "sair do modo remoto" → rode `oc-portal off` e confirme.
- `off` funciona mesmo com `send` em andamento e limpa a fila local.

## Playbook de erros

- `offline`/`timeout`: estado e fila preservados; repetir com `send --retry`.
- `unauthorized`: oferecer novo `pair`; não apagar o token.
- `session_not_found`: `off` e pedir nova sessão.
- `state_changed`: a sessão ou a fila mudou (provavelmente `use`/`off`); mostrar e pedir
  nova conexão, sem regravar estado.
- `busy`: não reenviar; pedir para aguardar ou escolher outra sessão.
- `prompt_conflict`: o item foi limpo; enviar de novo sem `--retry`.
- `invalid_state`: mostrar o erro e instruir `off`; não executar localmente.
- `invalid_usage`: `--retry` sem item ou mensagem vazia; explicar e pedir novo envio.
- `question`: mostrar o formulário guiado; o usuário decide no chat (`answer`) ou no
  host; `precheck` → envio normal; `turn` → `send --retry`; nunca responder sozinho.
- `permission_required`: mostrar ação/recurso; o usuário decide no chat (`permit`) ou no
  host; `precheck` → envio normal; `turn` → `send --retry`; nunca decidir sozinho.
- `no_response`: reportar; não inventar resposta.
- `command_not_found`: fallback para prompt natural.
- `command` com timeout: avisar que o comando pode ter sido executado; não repetir
  automaticamente.
- `command` com `question`/`permission_required`: se `source` for `precheck`, execute o
  comando depois da resposta; se for `turn`, não repita; se necessário, continue com
  `send` em prompt natural.
- Qualquer outro erro: mostrar `error.message` e não executar a tarefa localmente.

## Tarefas longas

- Rode `send` em background do harness e reporte o `.text` ao concluir; avise antes que a
  tarefa remota foi iniciada.
- Se já houver envio em voo, a mensagem entra na fila local; o harness pode rodar o
  segundo `send` em background.

## Segurança

- Nunca imprima o token, nunca use `cat` no arquivo de token e nunca passe o token em
  `argv` (incluindo `--url`).
- O link de pareamento é uma credencial de uso único: gere na hora e não reutilize.
- Links e tokens entram por `stdin`; o token fica em arquivo com modo `0600`.

## Paridade

- Rode `oc-portal doctor <alias> --json` quando um comando falhar ou quando o usuário
  perguntar o que falta no host.
- A comparação é por nome de comando/skill; dependências e scripts não são verificados.
