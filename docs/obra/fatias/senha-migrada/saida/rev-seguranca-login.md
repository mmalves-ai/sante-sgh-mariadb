# Revisão adversarial: segurança do login (senha migrada, commit deae07a07)

5 achados: 1 alta, 2 médias, 2 baixas.

## 1. ALTA: a troca rápida (PIN) abre sessão completa sem trocar a senha migrada

- `apps/api/src/autorizacao/guarda.ts:155-161`: a trava libera toda rota cuja permissão é `acesso.senha.trocar`.
- `apps/api/src/modulos/acesso/acesso.controller.ts:806-808`: `POST sessao/pin` (definir o PIN da troca rápida) usa
  essa permissão, e `sessao/pin/retirar` (826) também.
- `apps/api/src/sessao/troca-rapida.ts:195`: a definição do PIN confere a senha por `reautenticar`. Em
  `servico-sessao.ts:1491`, `autenticar` dá `ok` para `migrada-ok` e para `forte-ok` com `migrada`.
- `apps/api/src/sessao/servico-sessao.ts:1320-1325`: `entrarPorTrocaRapida` abre a sessão com `trocaSenha = null`.
- Cenário (troca rápida ligada, posto compartilhado):
  1. A conta migrada entra no posto com a senha antiga. A sessão fica com `trocaSenha = 'senha-migrada'`, e o login
     forte fica anotado no posto (linha 1176).
  2. Ela chama `POST /api/sessao/pin` com a senha antiga e um PIN. O guarda passa (`valeu === senhaTrocar`) e o PIN é
     gravado.
  3. Outra pessoa entra no mesmo posto. A conta migrada faz a troca rápida com login e PIN.
  4. Resultado: abre uma sessão com todas as permissões do perfil e `trocaSenha` nula, sem nunca ter trocado a senha. A
     credencial continua com `troca_obrigatoria`, mas a troca rápida não a lê.
- Correção sugerida: com `senha-migrada`, o guarda deve aceitar só `POST sessao/senha` e `GET sessao/senha/politica`,
  e não a permissão inteira. Além disso, `entrarPorTrocaRapida` deve recusar a conta com troca obrigatória pendente,
  ou herdar o `trocaSenha`.

## 2. MÉDIA: a senha migrada vale como segundo profissional da dupla checagem

- `apps/api/src/sessao/servico-sessao.ts:1952`: `conferirSegundoProfissional` aceita qualquer `desfecho === 'ok'`.
  Com a senha migrada (`migrada-ok`, ou `forte-ok` com `migrada` depois da regravação), o desfecho é `ok`, com
  `trocaObrigatoria: true`, que ninguém confere.
- Cenário: a conta migrada que nunca trocou a senha é digitada como segundo profissional na sessão de outra pessoa.
  Ela confirma a operação crítica (`conferiu: true` com as permissões dela) usando só a senha do sistema anterior.
  Isso contraria a regra "a senha migrada vale só para entrar" (comentário em `servico-sessao.ts`, ramo `migrada-ok`).
  O comportamento já existia para a senha provisória, mas o desenho novo promete travar a migrada.
- Correção sugerida: recusar o segundo profissional quando `auth.conta.trocaObrigatoria`.

## 3. MÉDIA: o tempo de resposta revela a conta migrada ativa, e cada tentativa custa até 5 argon2id

- `apps/api/src/modulos/acesso/identidade/servico-identidade.ts:295-299`: a conta migrada bloqueada ou inativa faz
  um único `conferirSenha(senha, null)`, ou seja, 1 argon2id.
- `packages/dominio-acesso/src/identidade/senha-migrada.ts:98`: a conta migrada ativa com a senha errada percorre
  todas as fórmulas. Sem `FORMULA_SENHA_MIGRADA`, que é o padrão do `modulo.ts`, são 5 argon2id de 64 MiB.
- Cenário: com o padrão do ambiente, a senha errada em conta migrada ativa leva cerca de 5 vezes mais tempo do que em
  conta migrada bloqueada ou inativa, ou em conta comum.
  - O tempo distingue "migrada e ativa" das demais, ao contrário do que diz o comentário ("com o mesmo custo").
  - Também multiplica por 5 a CPU e a memória por tentativa. O limite de tentativas é por login, então girar entre
    os 924 logins migrados amplia o custo.
- Correção sugerida: igualar o custo do ramo impedido ao número de fórmulas (ou sempre `formulas.length`
  conferências). Fixar a fórmula logo após o primeiro login real conferido.

## 4. BAIXA: o reuso ignora as senhas da origem (credencial e histórico embrulhados)

- `apps/api/src/modulos/acesso/senha/porta-senha.ts:212` e `:218`: `reusoNoBanco` só lê `algoritmo = 'argon2id'`.
  - A credencial `sha1_argon2id`, quando a regravação no login falhou (falha só avisa), não entra.
  - As 5.105 linhas do histórico migrado, que o conector embrulha como `sha1_argon2id` (`senha_migrada.py`, regra 6),
    também não entram.
- Cenário: com `periodoReutilizacaoDias > 0`, a conta migrada troca a senha para uma senha que usou na origem dentro
  da janela, e a troca é aceita, porque nenhuma linha do histórico é conferida.
  - Sem a regravação, a única defesa contra repetir a atual é `senhaNova === senhaAtual`, por igualdade de texto.
  - Com a fórmula `-maiuscula`, a atual pode ser repetida em outra caixa. Exemplo: entrou com `abc123`, a senha
    guardada era `ABC123`, e a troca para `ABC123` passa.
- Correção sugerida: no reuso, conferir também as linhas `sha1_argon2id` por `conferirSenhaMigrada` com o sal da
  credencial.

## 5. BAIXA: sem a fórmula fixada, as fórmulas `-maiuscula` aceitam qualquer caixa para senhas da origem só em maiúsculas

- `packages/dominio-acesso/src/identidade/senha-migrada.ts:51` com `formulasSenhaMigrada` sem o parâmetro, que dá
  todas as candidatas.
- Cenário: a origem usa `sha1-sal-senha`, que diferencia caixa, e a senha guardada é `SENHA2020`. O login com
  `senha2020` ou `SeNhA2020` casa em `sha1-sal-senha-maiuscula`, porque o SHA-1 é o mesmo de `SENHA2020`, e entra.
  - O espaço de busca para essas contas encolhe.
  - O risco está documentado no comentário do arquivo, mas o padrão de produção (`modulo.ts`) é "todas".
- Correção sugerida: fixar `FORMULA_SENHA_MIGRADA` antes de abrir o login aos usuários migrados, ou registrar a
  fórmula em `credencial_usuario` pelo conector.

## Conferido sem achado

- Senha, sal, embrulho e hex não aparecem em log, aviso ou resposta: o aviso leva só `hospital` e `formula`.
- O contador de tentativas conta antes de conferir, e a falha migrada é registrada como `loginFalho`.
- A conta sem vínculo nem chega ao ramo migrado: `conta()` exige `SQL_VINCULO`.
- A senha fora do CP1252 tem o mesmo custo (confere `'-'`) e nunca casa.
- Regravação no 1º login: `primeiro-login` mantém `troca_obrigatoria` e `origem = 'migracao'`, então o próximo login
  continua com `senha-migrada`. A trilha leva só `origem` e `algoritmo`.
- `trocarSenha` com a migrada ainda não regravada confere a atual pelo ramo `migrada-ok`, e a porta da senha zera
  `sal_origem` e `regravar_no_login`.
