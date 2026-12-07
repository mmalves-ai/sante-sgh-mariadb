# Brief: revisão adversarial da senha migrada

Decisão do dono (07/12/2026): na migração, o usuário entra com a senha que usava no sistema de origem e é obrigado a
escolher uma nova na entrada. O desenho e os mapas que guiaram a construção estão em
`docs/obra/fatias/senha-migrada/brief.md` e `saida/{login-api,consumidores,conector}.md` (leia só se a sua lente
precisar).

O diff completo está em `docs/obra/fatias/senha-migrada/diff.patch` (commit `deae07a07`, branch `senha-migrada`).
Leia-o num comando; abra outro arquivo só se a sua lente exigir. Raiz:
`/home/mmalves/workspace/redesante/sante-sgh-wt/senha-migrada`. Não edite nada fora da sua saída.

Resumo do que mudou:
- Migração `db/migracoes/02_ADM/99zx_credencial_senha_migrada_tabelas.sql`: algoritmo `sha1_argon2id`, coluna
  `sal_origem`, CHECKs.
- Domínio `packages/dominio-acesso/src/identidade/senha-migrada.ts`: fórmulas candidatas, CP1252,
  `conferirSenhaMigrada`, parâmetro `FORMULA_SENHA_MIGRADA`.
- API: `porta-identidade-propria.ts` (contaDe, autenticarMigrada, forteDe 'senha-migrada', gravarForte),
  `servico-identidade.ts` (ramo migrada-ok), `servico-sessao.ts` (trocaSenha 'senha-migrada'), `guarda.ts` (403
  troca-senha-pendente), `porta-senha.ts` e `portal-medico/porta-propria.ts` (zeram regravar_no_login e sal_origem,
  origem 'sistema'), `modulo.ts` (fórmulas e aviso).
- Web: `roteador.ts` (leva à troca), i18n.
- Conector: `senha_migrada.py` (etapa), ligação em `motor.py` e no reparo `cli.py`.
- Testes novos ou estendidos em cada camada.

Fatos medidos (só agregados): 924 usuários com SHA-1 de 40 hex e sal de 20; 163 sem senha; 5.105 linhas no
histórico, já gravadas pelo mapa com o SHA-1 solto (`algoritmo` 'sha1_sal_externo' ou 'sha1').

Saída: grave os achados em `docs/obra/fatias/senha-migrada/saida/rev-<lente>.md`, um por item, com arquivo:linha,
cenário concreto de falha (entrada -> resultado errado) e gravidade (alta, média ou baixa). Só achado real e
demonstrável; o que você não conseguir demonstrar, não entra. Devolva até 6 linhas: quantos achados, por gravidade, e
o título de cada um.

Regras do projeto que valem aqui: nada de dado real de pessoa em saída (só contagens); nada de senha, sal ou hash em
log, trilha ou resposta; regra de negócio no domínio; a decisão do cliente no produto vence a origem no Sincronizar;
nomes de negócio em português, sem nome do sistema de origem no produto.

ECONOMIA (regras): leitura em poucos comandos, saída em arquivo, devolução curta, no máximo 40 ferramentas.
