# Política de Segurança

[English](SECURITY.md) | **Português (pt-BR)**

## Versões suportadas

Correções de segurança são aplicadas na linha `0.1.x` (versão atual do projeto).

## Como relatar uma vulnerabilidade

Use o relato privado do GitHub (Private Vulnerability Reporting): com o repositório
público, acesse **Security → Report a vulnerability** (GitHub Security Advisories). O
canal fica disponível após a publicação do repositório e a habilitação do Private
Vulnerability Reporting; enquanto isso, se precisar relatar algo, abra uma issue **sem
detalhes sensíveis** pedindo um canal privado.

Não abra issue pública com detalhes de uma vulnerabilidade explorável.

### O que nunca incluir

- Token de pareamento ou token de acesso ao host.
- Link de pareamento (inclusive o texto do QR code) ou cabeçalho `Authorization`.
- Conteúdo de arquivos de token (`~/.local/share/opencode/remote/<alias>.token`) ou de
  `.env`.

Se uma credencial vazar, considere-a comprometida e rotacione-a o quanto antes:
`oc-portal pair <alias> --url <url>` recebe o token novo pelo `stdin` (nunca em
argumento ou URL) e, após confirmar que `/api/info` responde 200, remova o arquivo
antigo.

### O que incluir no relato

- Versão do `oc-portal` (`oc-portal --version`).
- Versão do OpenCode no host (quando relevante para o problema).
- Sistema operacional do cliente e do host.
- Passos para reproduzir, comportamento esperado e impacto.
- Logs **redigidos**, sem tokens, links de pareamento ou cabeçalhos de autenticação.

## Expectativa de resposta

O suporte é best-effort, sem prazo garantido. Obrigado por relatar de forma privada e
ajudar a manter o Portal seguro.
