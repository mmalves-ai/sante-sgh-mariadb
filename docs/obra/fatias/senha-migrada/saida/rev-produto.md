# Revisão adversarial: lente produto (senha migrada, commit deae07a07)

Os caminhos conferidos sem achado foram estes:
- 1º login com a senha antiga: migrada-ok, regravação em argon2id que mantém `origem='migracao'` e a troca obrigatória.
- 2º login antes de trocar: a regravada volta como 'senha-migrada' e a trava continua.
- A troca: porta-senha grava `origem='sistema'`, e o `gravarForte` seguinte não faz nada porque a credencial já é forte.
- A redefinição pelo gestor, a recuperação por e-mail e a troca do portal médico: zeram `sal_origem` e
  `regravar_no_login` e não violam o CHECK novo.
- A migração 99zx sobre um banco existente: o CHECK anterior só tinha algoritmos que continuam aceitos.
- A ficha do usuário: `senhaDefinida` conta as credenciais e dá verdadeiro.
- O i18n `senha.motivo.senha-migrada` e `erros.troca-senha-pendente`.
- As rotas `/senha` e `/senha/politica`: ambas pedem `acesso.senha.trocar`, concedida a todos os perfis de pessoa.

## 1. A API não compila: falta o título do tipo novo de problema (alta)
- Onde: `apps/api/src/problema.filter.ts:181`, com `packages/contratos/src/problema.ts:23`.
- Cenário: `TIPOS_PROBLEMA` ganhou 'troca-senha-pendente', e `TITULOS: Record<TipoProblema, string>` (comentário: "um tipo
  novo em TIPOS_PROBLEMA sem título não compila") não recebeu a chave.
  - Resultado: o `tsc` da API (tsconfig.login/migrado, que incluem `src/problema.filter.ts`) acusa propriedade faltando.
  - A esteira fica VERMELHA e o build não sai.
  - O arquivo não está no diff.
- Correção: incluir `'troca-senha-pendente': 'Troca de senha pendente'` em `TITULOS`.

## 2. A tela de gestão da identidade se contradiz sobre as contas com senha migrada (média)
- Onde: `apps/api/src/modulos/acesso/identidade/porta-identidade-propria.ts:88` (`SQL_CLASSE_SENHA`), `:96-110`
  (`contaDe`) e `:711` (`contagens`).
- Cenário: conta com credencial `sha1_argon2id` (924 contas depois da etapa).
  - `contaDe` dá `senhaPresente=false`, e `forteEm` fica null porque o algoritmo não é argon2id.
  - Resultado na lista (`servico-identidade.ts:606`, `situacaoCredencial`): a linha aparece como "Sem senha guardada".
  - O filtro "Senha antiga com cifra" ('legado-cifrada') traz essas mesmas contas, porque `SQL_CLASSE_SENHA` põe todo
    algoritmo que não é argon2id em 'legado-cifrada'.
  - O filtro "Sem senha guardada" não as traz.
  - As contagens (`algoritmo <> 'argon2id'` = anterior) somam as 924 em "Senha antiga com cifra".
- Resultado: o gestor vê o contador de "senha antiga" e, no filtro, uma lista onde cada linha diz "Sem senha
  guardada". Pode concluir que a pessoa não tem senha e redefinir sem necessidade, o que perde a entrada com a senha
  antiga.
- Correção: classe própria (por exemplo 'migrada', "Senha do sistema anterior, troca na entrada"), a mesma no SQL, em
  `contaDe`/`situacaoCredencial` e nas contagens, ou pelo menos regras iguais nos três lugares.

## 3. A troca aceita a senha que a pessoa já usava na origem (o histórico migrado fica fora do reuso) (média)
- Onde: `apps/api/src/modulos/acesso/senha/porta-senha.ts:218`.
- Cenário: o reuso só lê o `historico_senha` com `algoritmo = 'argon2id'`.
  - O conector embrulha as 5.105 linhas do histórico migrado em `sha1_argon2id` (`senha_migrada.py:208`), mas nenhum
    caminho as confere.
  - Uma pessoa migrada, com política de reuso de N dias, entra com a senha antiga A.
  - Na tela `/senha` ela escolhe B, a senha que usava na origem no mês passado e que está no histórico migrado dentro
    da janela.
  - Resultado: aceita. Só a senha atual é recusada, por 'igual-atual' e pela regravação.
- Por que importa: a política de reuso fica sem efeito justamente na troca forçada da migração. O embrulho do
  histórico já tem o que falta, que é conferir pela fórmula da origem com o sal de `credencial_usuario.sal_origem`.
  - Atenção: a regravação no 1º login zera `sal_origem`, e aí o sal se perde para esse fim.
- Correção: conferir também o histórico `sha1_argon2id` dentro da janela, pela regra do domínio. Para isso o sal
  precisa ser guardado até a troca, ou o histórico precisa ser conferido antes de zerá-lo.

## 4. O semeador redefine sem trocar a origem: a senha provisória vira "senha do sistema anterior" (baixa)
- Onde: `tools/db/semear-acesso.ts:235-238`.
- Cenário: semeador com `redefinir` sobre um login de teste que já tem credencial embrulhada (conta migrada).
  - O UPDATE grava argon2id com `troca_obrigatoria=TRUE` e zera `regravar_no_login`/`sal_origem`, mas mantém
    `origem='migracao'`.
  - `forteDe` (`porta-identidade-propria.ts:129`) então devolve 'senha-migrada', e o login abre com
    `trocaSenha='senha-migrada'`.
- Resultado:
  - a tela diz "Você entrou com a senha do sistema anterior", sendo que a senha é a provisória do semeador;
  - toda a API fica travada (403 troca-senha-pendente) até a troca, enquanto a provisória só redireciona.
- Correção: `origem = 'sistema'` no UPDATE, como fazem porta-senha, gravarForte e portal.
