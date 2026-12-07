# login-api: o login na API com a senha migrada

Raiz: `sante-sgh-wt/senha-migrada`. Linhas conferidas no worktree em 07/12/2026.

## Fluxo atual (o que já existe)
- `apps/api/src/sessao/servico-sessao.ts:798 entrar` faz, em ordem:
  1. `contarTentativa` (:808/:726): INCR por rede+login ANTES de conferir a senha.
  2. `autenticarComOrigem` (:742) chama a identidade antes (`GanchoIdentidade.autenticar`).
     - `forte-invalida`: recusa.
     - `forte-ok`: conta com `trocaObrigatoria:false` e `provisoria`.
     - `legado`: cai em `fonte.autenticar`.
  3. `trocaSenha` (:838) = `conta.trocaObrigatoria || provisoria ? 'senha-provisoria' : expirada ? 'senha-expirada' : null`.
  4. `abrirSessao` (:874/:1055) confere o segundo fator, depois apaga a tentativa (:887).
  5. Por último (:889), `identidade.regravar(..., senha)` roda só quando `!pelaForte`, com a origem padrão `primeiro-login`.
- `apps/api/src/modulos/acesso/identidade/servico-identidade.ts:265 autenticar`:
  - `conta.redefinicaoObrigatoria` vale para QUALQUER algoritmo diferente de argon2id. Nesse caso confere com `conferirSenha(senha,null)` e devolve `forte-invalida` (:270-274). É ESTA trava que recusa a senha migrada hoje.
  - Depois vêm `caminhoDoLogin`, a conta ativa ou bloqueada (:277) e `autenticarForte`.
- `porta-identidade-propria.ts:91 contaDe`: `anterior` = há credencial e o algoritmo não é FORTE. Daí saem `redefinicaoObrigatoria`, `senhaPresente`, `criptografada` e `comSalt`.
  - `:118 forteDe` só aceita argon2id. `origem` = `senha-provisoria` se `troca_obrigatoria`.
  - `:268 gravarForte` sai sem nada se já for FORTE. Em transação: `consultarParaAtualizar` (FOR UPDATE) e `tx.alterar(id, versao, …)`.
  - Com `origem='primeiro-login'`, NÃO mexe em `troca_obrigatoria` nem em `senha_alterada_em`. Zera `tentativas_invalidas`.
- `apps/api/src/sessao/fonte-propria.ts:160 autenticar`: lê `credencial_usuario` sem filtrar o algoritmo e chama `conferirSenha(senha, resumo_senha)`, que só aceita o PHC argon2id (`cifra-plataforma.ts:54`; fora do formato dá false).
  - `contaDe` (:200): `trocaObrigatoria` = `troca_obrigatoria || usuario.exige_troca_senha || credencial vencida`.
- Domínio: `packages/dominio-acesso/src/identidade/credencial-forte.ts`.
  - `ALGORITMOS_FORTES=['argon2id']` (:29), `caminhoDoLogin` (:50) e `situacaoCredencial` (:59) tratam o algoritmo não forte como "legado".
  - O comentário do arquivo ainda fala da coexistência com o legado (ADR 0003 removeu): não reaproveitar.

## Onde conferir a credencial legada (proposta)
1. Domínio (regra pura, com teste), num arquivo novo `packages/dominio-acesso/src/identidade/senha-migrada.ts`:
   - `ALGORITMO_MIGRADO = 'sha1-argon2id'`. Cabe em `algoritmo VARCHAR(20)`.
   - `resumoDaOrigem(senha, sal, formula)` devolve o hex do SHA-1.
   - `conferirSenhaMigrada(senha, sal, phcEmbrulhado, formulas)` aplica `conferirSenha(resumoDaOrigem(...), phc)` para cada fórmula e devolve o NOME da que casou, ou null.
   - O nome do sistema de origem não entra no código.
   - Recomendo UMA fórmula fixada num parâmetro do cliente depois do teste com uma conta de senha conhecida. Cada candidata custa um argon2id inteiro, cerca de 7 vezes o custo por tentativa: abre caminho para negação de serviço e muda o tempo da resposta.
2. Porta, `porta-identidade-propria.ts`:
   - `contaDe` (:91-108): `anterior` passa a excluir `ALGORITMO_MIGRADO`. Senão `redefinicaoObrigatoria` continua true.
   - Campo novo `senhaMigrada: boolean` em `ContaIdentidade` (`tipos-identidade.ts:10-28`).
   - `SQL_CONTA` (:81) passa a ler `c.algoritmo`, que já lê.
   - Método novo `autenticarMigrada(h, login, id, senha, conferir)` no molde de `autenticarForte` (:254). Lê `resumo_senha` e o sal à parte dentro da chamada; nenhum dos dois sai da porta.
   - Interface em `servico-identidade.ts:73` (`PortaIdentidade`) e na porta de memória do dev/ci.
3. Serviço, `servico-identidade.ts:265 autenticar`: ramo novo DEPOIS da checagem de ativo e bloqueado (:277). Hoje essa checagem vem depois de `caminhoDoLogin`; mova-a para antes do ramo, para que a conta bloqueada nunca confira a senha migrada.
   - Novo desfecho `{tipo:'migrada-ok', conta, formula}` em `DesfechoForte` (:153) e em `DesfechoIdentidade` (`servico-sessao.ts:91`).
   - Falha devolve `forte-invalida`, a mesma resposta e o mesmo custo.
   - Trilha `acesso.credencial.migrada-conferida` com só o nome da fórmula. Aviso sem dado pessoal.
4. Sessão, `servico-sessao.ts:742 autenticarComOrigem`: `migrada-ok` vira `auth ok` com `trocaObrigatoria:true`, `pelaForte:false` e `provisoria:true`. Assim `trocaSenha='senha-provisoria'` (:838) e o `regravar` de :889 roda.
   - A `fonte.autenticar` não é tocada. Com o PHC embrulhado ela daria só credencial inválida, mas a identidade decide antes.

## Forçar a troca na entrada (a web já tem)
- Resposta: o campo `trocaSenha` da `Sessao` (`packages/contratos/src/sessao.ts:116`, valores `MOTIVOS_TROCA_SENHA` :62: `senha-sem-cifra|senha-expirada|senha-provisoria`), montado em `servico-sessao.ts:2281`. Junto vai `trocaSenhaPeloNovo`.
  - Opcional: um motivo novo `senha-migrada`, para um texto próprio na tela ("escolha uma senha nova para este sistema"). Mexe no contrato, no i18n e em `SenhaTela.vue:26`. Sem isso, `senha-provisoria` já funciona.
- Web: `apps/web/src/modulos/acesso/identidade-tela.ts:9 destinoDepoisDoLogin` manda `trocaSenha` para `/senha` (`modulos/acesso/rotas.ts:34`, `SenhaTela.vue`, permissão `PERMISSOES_ACESSO.senhaTrocar`). Texto em `i18n/pt-BR.ts:238`.
- A troca: `servico-sessao.ts:1501 trocarSenha` reconfere `senhaAtual` por `this.autenticar` (:1524). Depois do `regravar` do login a credencial já é argon2id da mesma senha, e a conferência passa pela forte.
  - Se o regravar falhou (só aviso), a credencial segue migrada e `migrada-ok` também precisa servir aqui. Coberto pelo item 4, porque `autenticar` usa `autenticarComOrigem`.
  - Grava pela `portaSenha` e chama `identidade.regravar(...,'troca-senha')` (:1576). Zera `atual.trocaSenha` (:1592).
- **Risco 1 (trava só no cliente):** o servidor não restringe a sessão com `trocaSenha` setado. Nenhum guard nem `autorizacaoDe` olha esse campo (grep: o campo só aparece em `servico-sessao.ts`, `identidade-tela.ts` e `SenhaTela.vue`). O `beforeEach` do roteador web (`roteador.ts:259`) também não o olha: só o redirecionamento depois do login empurra para `/senha`.
  - Para "exigir" de fato: com `trocaSenha` não nulo, a autorização da sessão fica só com `senhaTrocar`, a leitura da sessão e a saída, no servidor.
  - No `beforeEach`, se `sessao.trocaSenha`, qualquer rota vai para `/senha`.
  - Vale também para a senha provisória e a expirada já existentes.

## A troca obrigatória precisa persistir
- `gravarForte` com `primeiro-login` não muda `troca_obrigatoria` (:302-308). Se o conector gravar `troca_obrigatoria=1`, depois do regravar `forteDe` devolve `senha-provisoria`, e cada nova entrada exige a troca até ela acontecer. É o comportamento desejado.
- Alternativa explícita: no regravar depois de `migrada-ok`, passar `origem='senha-provisoria'`. Isso grava `troca_obrigatoria=1` e `senha_alterada_em=agora`. Fica independente do conector e é o recomendado.
- Na conversão, `gravarForte` também deve:
  - zerar `regravar_no_login`;
  - pôr NULL no sal da origem;
  - manter `origem='migracao'` (o CHECK aceita).

## Regravar sem conflito de versão
- O `gravarForte` já é seguro contra si mesmo: lê `versao` com `consultarParaAtualizar` (FOR UPDATE) na mesma transação e altera por id+versão. Corrida com a porta da senha: se já for FORTE, sai sem gravar (:274 e :301).
- O conflito real é com o Sincronizar do conector:
  - O conector só pode atualizar `WHERE usuario_id=? AND algoritmo='sha1-argon2id' AND versao=?`, com `versao=versao+1`.
  - Se o login converteu primeiro, o conector não acha a linha e não mexe: a decisão do produto vence.
  - Se o conector atualizou primeiro, o FOR UPDATE do login espera e lê a versão nova; a senha digitada já não casa com a nova, e o login cai antes, em `forte-invalida`.
  - Não usar `ON DUPLICATE KEY UPDATE` cego no conector, por causa de `uq_credencial_usuario_usuario`.
- Ordem no login: o regravar roda DEPOIS do segundo fator e de `apagar(chaveTent)` (:887-889). Se o segundo fator recusar, nada é regravado e a próxima entrada confere a migrada de novo. Correto.

## DDL (`db/migracoes/02_ADM/01_tabelas.sql:750` e `40_tabelas.sql:5-9`)
- `ck_credencial_usuario_algoritmo IN ('argon2id','bcrypt','scrypt','md5','sha1','sha256','sha512')`: falta incluir `'sha1-argon2id'`. Use migração nova, sem editar a 40.
- `ck_credencial_usuario_regravar`: `algoritmo='argon2id' OR regravar_no_login OR bcrypt/scrypt`. A migrada precisa de `regravar_no_login=1`.
- `algoritmo VARCHAR(20)`, `resumo_senha VARCHAR(255) NOT NULL` (o PHC tem cerca de 100 caracteres), `senha_alterada_em NOT NULL`, `origem IN ('sistema','migracao','integracao')` e `UNIQUE(usuario_id)`.
- NÃO existe coluna para o sal da origem. É preciso uma nova, por exemplo `sal_migrado VARCHAR(40) NULL`, com `CHECK (sal_migrado IS NULL OR algoritmo='sha1-argon2id')`.
  - A alternativa de concatenar no `resumo_senha` quebra a regex PHC do `conferirSenha`.
- `regravar_no_login` só aparece no conector sintético (`sintetica_d/exemplo_r5.py`, `test_carga_mapa_r5.py`). A API não a lê.

## Segundo fator e bloqueio com a credencial migrada
- Segundo fator: igual ao da senha comum. `abrirSessao` (:1102-1113) chama `conferirSegundoFator` ou `previaSegundoFator` (:1152/:1182, `GanchoIdentidade.segundoFatorNoLogin`). O e-mail vai por `conferirSegundoFatorEmail` (:446).
  - O migrado normalmente não tem segundo fator cadastrado. Com exigência `adesao`, entra e, depois da troca, `destinoDepoisDoLogin` o leva a `/preferencias/seguranca?adesao=1`. Com a exigência vencida, recebe `cadastro-obrigatorio`.
  - Nada muda, desde que `migrada-ok` traga a mesma `conta` (id e login).
- Bloqueio por tentativas: `contarTentativa` (:726, chave `login-tentativas`, prazo `bloqueioPortaSegundos`) roda antes de conferir, então vale para a migrada sem mudança. Teste: `forca-bruta.spec.ts`.
  - `credencial_usuario.tentativas_invalidas` não é incrementado no login (só zerado no `gravarForte`).
  - Conta bloqueada ou inativa: no serviço da identidade, a checagem de :277 tem de vir ANTES do ramo migrado (ver o item 3).

## Specs a estender (nomes)
- `packages/dominio-acesso/src/identidade/credencial-forte.spec.ts` e um `senha-migrada.spec.ts` novo:
  - fórmula casa e não casa;
  - CP1252;
  - caixa do hex;
  - só o nome da fórmula volta.
- `packages/dominio-acesso/src/cifra-plataforma.spec.ts`: o embrulho é um PHC válido.
- `apps/api/src/modulos/acesso/identidade/servico-identidade.spec.ts`:
  - :42 'sem forte segue pelo legado; regravada, só a forte confere';
  - :58 'W1-01: … senha-provisoria volta marcada…';
  - :72 '… conta impedida: inválida';
  - :91 'falha na regravação só avisa…'.
- `apps/api/src/modulos/acesso/identidade/porta-identidade-propria.int.spec.ts`:
  - :196 'conta: … senha anterior visível sem valor…';
  - :229 'redefinição pelo gestor: mesma linha, versão +1…';
  - :252 'troca já gravada pela porta da senha (Argon2id): regravar não toca a linha';
  - novo: conversão da migrada zera o sal e `regravar_no_login`, versão +1;
  - novo: corrida com o update condicional do conector.
- `apps/api/src/sessao/sessao-identidade.spec.ts`:
  - :31 'a senha do legado conferiu: entra e regrava';
  - :45 'a forte decide…';
  - :72 'a reautenticação também passa pela forte';
  - :87 e :103: segundo fator na entrada.
- `apps/api/src/sessao/troca-senha.spec.ts`:
  - :160 'senha atual errada…';
  - :187 'reuso…';
  - novo: a troca com a senhaAtual migrada.
- `apps/api/src/sessao/forca-bruta.spec.ts`:
  - :28 'a porta reabre depois do prazo';
  - :50 'a reautenticação usa o mesmo contador'.
- `apps/api/src/sessao/fonte-propria.spec.ts` e `fonte-propria.int.spec.ts`: a credencial migrada nunca confere pela fonte.
- `apps/web/src/modulos/acesso/identidade.spec.ts`: `destinoDepoisDoLogin` (e um motivo novo, se criado).
- `apps/api/src/modulos/acesso/aplicacao/entrar.spec.ts`.

## Riscos concretos
1. Troca exigida só no cliente (veja acima): quem chama a API direto, ou navega por URL, usa o sistema com a senha antiga.
2. Várias fórmulas por tentativa multiplicam o custo do argon2id e mudam o tempo da resposta, que vira sinal de enumeração. Fixar uma fórmula, e a conta inexistente gastar o mesmo custo (hoje `conferirSenha(senha,null)` gasta 1 argon2id).
3. Reuso na troca: `porta.reuso` (`servico-sessao.ts:1551`) compara com o `historico_senha`. As linhas que vieram da origem em SHA-1 não conferem por argon2id, então a senha antiga pode ser reescolhida.
   - Mínimo: recusar a nova igual à atual. A atual já está regravada em argon2id antes da troca, então `igual-atual` pega.
   - Para o histórico migrado, a porta da senha precisaria do conferidor migrado com o sal de cada linha.
4. Sem a migração do CHECK, o INSERT do conector falha. Sem `contaDe` excluir o algoritmo novo, a API continua recusando (`redefinicaoObrigatoria`).
5. Gestão e contagens: `SQL_CLASSE_SENHA` (:88) e o resumo (:677) classificam a migrada como `legado-cifrada` ou `anterior`. Isso é aceitável, mas a ficha não pode mostrá-la como "a redefinir".
6. Os 53 com 'T' e SENHA vazia e os 110 com 'F' não ganham credencial. Continuam `credencial-invalida` (indistinguível) e só entram pelo convite ou pela senha provisória do gestor.
