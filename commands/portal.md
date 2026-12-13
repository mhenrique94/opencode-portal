---
description: Executa um comando na sessão remota conectada via portal
---

Carregue a skill `portal` e siga o processo dela.

O usuário invocou `/portal` com: $ARGUMENTS

Se não houver conexão ativa, explique e ofereça conectar. Caso contrário, trate o
primeiro token como o nome do comando remoto e o restante como argumentos; execute com
`oc-portal command` e responda apenas com o texto final.
