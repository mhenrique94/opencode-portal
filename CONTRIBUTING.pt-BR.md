# Contribuindo com o Portal

[English](CONTRIBUTING.md) | **Português (pt-BR)**

Obrigado pelo interesse em contribuir! Issues e pull requests são bem-vindos.

## Escopo

- **Bugs e sugestões:** abra uma issue usando os templates em
  `.github/ISSUE_TEMPLATE/` — pt-BR
  ([`bug_report.pt-BR.md`](.github/ISSUE_TEMPLATE/bug_report.pt-BR.md),
  [`feature_request.pt-BR.md`](.github/ISSUE_TEMPLATE/feature_request.pt-BR.md)) ou inglês
  ([`bug_report.md`](.github/ISSUE_TEMPLATE/bug_report.md),
  [`feature_request.md`](.github/ISSUE_TEMPLATE/feature_request.md)).
- **Mudanças grandes** (novos comandos, mudanças de contrato com o host, refatorações
  amplas): abra uma issue antes para alinhar o desenho e evitar retrabalho.
- **Correções pequenas e documentação:** pode ir direto para o pull request.

## Requisitos

- Python 3.10+ e git.
- Nenhuma dependência externa: o projeto usa somente a biblioteca padrão.
- Cliente Linux; host OpenCode em Linux ou Windows.
- Para testar não é necessário instalar os symlinks descritos no
  [README.pt-BR.md](README.pt-BR.md).

## Rodando os testes

```bash
# compila o script e os testes
python3 -m compileall bin/oc-portal tests

# suíte completa (410 testes; ~2,5 min localmente)
python3 -m unittest discover -s tests

# um arquivo isolado (exemplo)
python3 -m unittest discover -s tests -p 'test_queue.py' -v
```

O CI (`.github/workflows/tests.yml`) roda `python3 -m compileall bin/oc-portal` e a
suíte completa no Ubuntu com Python 3.10 em `push` para `main` e em `pull_request`.

## Padrões do projeto

- `bin/oc-portal` é um script Python único, sem dependências de runtime; mantenha a
  compatibilidade com Python 3.10 e não adicione bibliotecas externas.
- Mudanças de comportamento exigem teste de regressão em `tests/` e atualização do
  `README.md` e do `README.pt-BR.md`; quando a mudança afetar o uso pelo agente, atualize
  também `skills/portal/SKILL.md` e/ou `commands/portal.md`.
- **Idioma:** documentação canônica em inglês; quando houver espelho em pt-BR, mudanças
  atualizam os dois arquivos do par. Issues, pull requests e mensagens de commit podem ser
  em inglês ou pt-BR; o histórico existente em pt-BR não é reescrito. Mudanças de
  comportamento atualizam `README.md` e `README.pt-BR.md` e, quando aplicável,
  `skills/portal/SKILL.md` e `commands/portal.md`. Código e identificadores seguem o padrão
  existente.
- Preserve a regra de segurança do projeto: o token nunca aparece em saída, log, `argv`,
  JSON ou mensagem de erro.

## Segredos e privacidade

- **Nunca** commite tokens, links de pareamento reais, arquivos `.env`, credenciais ou
  logs com cabeçalho `Authorization`.
- Use valores dummy evidentes em exemplos, testes e fixtures.
- Não leia nem imprima arquivos de token locais (por exemplo,
  `~/.local/share/opencode/remote/*.token`).
- Vulnerabilidades devem ser relatadas em privado, conforme o
  [SECURITY.pt-BR.md](SECURITY.pt-BR.md); não abra issue pública com detalhes sensíveis.

## Fluxo de branches e commits

1. Atualize a `main` local (`git switch main && git pull`).
2. Crie uma branch a partir dela com prefixo descritivo (`feat/`, `fix/`, `docs/`,
   `test/`, `refactor/`, `ci/`).
3. Faça commits pequenos e focados, com mensagem em inglês ou pt-BR.
4. Nunca faça push direto na `main`.
5. Antes do PR, rode `git diff --check`, `python3 -m compileall bin/oc-portal tests` e a
   suíte de testes.

## Pull request

Abra o PR contra a `main` seguindo o template em
[`.github/PULL_REQUEST_TEMPLATE/pull_request_template.pt-BR.md`](.github/PULL_REQUEST_TEMPLATE/pull_request_template.pt-BR.md)
(selecione com `?template=pull_request_template.pt-BR.md`); o template em inglês fica em
[`.github/PULL_REQUEST_TEMPLATE.md`](.github/PULL_REQUEST_TEMPLATE.md).
Inclua:

- resumo do que mudou e motivação (issue relacionada, se houver);
- como foi testado (`compileall`, suíte completa e/ou teste direcionado);
- checklist do template preenchido, incluindo a confirmação de que não há segredos.

O CI precisa ficar verde antes do merge.

## Licença

Ao contribuir, você concorda que suas contribuições serão licenciadas sob a
[MIT](LICENSE), a mesma licença do projeto.
