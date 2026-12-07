# Consumidores de credencial_usuario e historico_senha (fora do login): mapa para a senha migrada

Raiz: worktree senha-migrada. Leitura só; nada medido em banco (só código e DDL).

## 1. DDL (restrições que valem hoje)

| Ponto | Restrição | Efeito na credencial legada |
|---|---|---|
| db/migracoes/02_ADM/01_tabelas.sql:750-773 | `algoritmo VARCHAR(20)`, `resumo_senha VARCHAR(255) NOT NULL`, `origem IN ('sistema','migracao','integracao')`, `UNIQUE uq_credencial_usuario_usuario (usuario_id)` | uma credencial por usuário: a legada OCUPA a vaga (troca e redefinição fazem `alterar`, não `incluir`, ok). Não há coluna de sal. |
| db/migracoes/02_ADM/40_tabelas.sql:5-9 | `ck_credencial_usuario_algoritmo IN ('argon2id','bcrypt','scrypt','md5','sha1','sha256','sha512')`; coluna `regravar_no_login BOOLEAN DEFAULT FALSE`; `ck_credencial_usuario_regravar: algoritmo='argon2id' OR regravar_no_login OR algoritmo IN ('bcrypt','scrypt')` | valor novo de algoritmo (ex.: `argon2id_sha1_sal`, 16 car.) exige nova migração que recrie o CHECK (padrão `DROP CONSTRAINT IF EXISTS` + ADD, idempotente). Com regravar_no_login=1 o CHECK de regravar passa. Sal da origem: falta coluna (ex.: `sal_origem VARCHAR(40) NULL`) ou guardar no PHC; o sal não é segredo, mas não vai a log/trilha. |
| db/migracoes/02_ADM/02_tabelas.sql:207-226 | `historico_senha.algoritmo VARCHAR(30)` SEM CHECK; `forma_troca IN (...,'migracao')`; `ix_historico_senha_usuario (usuario_id, ocorrido_em)` | o histórico migrado já entra com algoritmo livre. |
| db/migracoes/02_ADM/99zw_historico_senha_migrado_tabelas.sql:5-9 | `hash_senha NULL` só com `forma_troca='migracao'` | nulos do histórico migrado são ignorados pelo reuso (bom). |
| conector/mapa/declarado/colunas.d/L5-03.tsv:97-104 | TBHISTSENHA → `historico_senha`: `hash_senha` = SHA-1 40 hex COMO ESTÁ; `algoritmo='sha1_sal_externo'` (com SALT) ou `'sha1'`; sal em `dados` (#retrato:SALT); `forma_troca='migracao'`, `operacao='alteracao'` | RISCO: o histórico já guarda o SHA-1 SOLTO (5.105 linhas), o que contradiz o "nunca o SHA-1 solto" do desenho da credencial. Decidir: embrulhar também aqui (argon2id(sha1hex), algoritmo `argon2id_sha1_sal`) ou aceitar. Hoje nenhuma conta de credencial vem de TBUSERS (sem linha credencial_usuario em colunas.d para TBUSERS; só PSBENEFI/PSBENCPL, já argon2id). |

## 2. O que quebra ou mostra errado com credencial de algoritmo novo e regravar_no_login=1

Premissa: credencial legada com `algoritmo <> 'argon2id'` (valor novo). Se em vez disso gravarem `algoritmo='argon2id'` com o PHC do sha1 embrulhado, TODOS os consumidores abaixo a tratam como forte e o login falha calado (conferirSenha(senha_em_claro, argon2(sha1hex)) = falso): NÃO usar 'argon2id' no algoritmo da legada.

| arquivo:linha | Hoje | Com a legada | Mudança |
|---|---|---|---|
| apps/api/src/modulos/acesso/identidade/porta-identidade-propria.ts:12-13,92-109 (`contaDe`) | todo `algoritmo <> FORTE` vira `redefinicaoObrigatoria=true` | o login recusa SEM conferir (servico-identidade.ts:270-274 → 'forte-invalida'): ninguém migrado entra | `redefinicaoObrigatoria` só para não-argon2id SEM regravar_no_login (ou fora da lista do algoritmo legado); SQL_CONTA (:82-86) passa a ler `c.regravar_no_login`; expor `legadaMigrada` na ContaIdentidade (tipos-identidade.ts:18-33). |
| porta-identidade-propria.ts:88-89 `SQL_CLASSE_SENHA` e :677-678 `contagens` | não-forte = 'legado-cifrada' / `anterior` | a lista da vista "identidade" e as contagens mostram "Senha antiga com cifra" (i18n-identidade.ts:16) — aceitável, mas o filtro `f.senha` (:645-647) e o resumo misturam legada migrada com bcrypt/scrypt "a redefinir" | classe nova `legado-migrada` ("Senha do sistema anterior: troca na entrada") no SQL, em `situacaoCredencial` (packages/dominio-acesso/src/identidade/credencial-forte.ts:59-67, tipo SituacaoCredencial) e no i18n web (apps/web/src/modulos/acesso/i18n-identidade.ts:14-20). |
| porta-identidade-propria.ts:118-127 `forteDe` / :251-261 `autenticarForte` | só argon2id | legada → null → `caminhoDoLogin` (credencial-forte.ts:50-56) dá 'legado-e-regravar' e servico-identidade.ts:276 devolve {tipo:'legado'}, caindo em sessao/fonte-propria.ts:194 que faz conferirSenha(senha, resumo) → falso | caminho novo no servico-identidade.autenticar: conta.legadaMigrada → ler resumo+sal+fórmula, conferir pela regra de domínio (nova função em packages/dominio-acesso, nunca na porta), devolver 'legado-ok' com o NOME da candidata. |
| porta-identidade-propria.ts:268-317 `gravarForte` | converte não-argon2id; com origem 'primeiro-login' NÃO mexe em senha_alterada_em nem troca_obrigatoria | regravar no login com origem 'primeiro-login' deixa troca_obrigatoria do conector e a data antiga; e NÃO zera `regravar_no_login` | regravar a legada com origem `'senha-provisoria'` (troca_obrigatoria=1, forteDe → origem 'senha-provisoria' → servico-sessao.ts:838-839 'senha-provisoria'), e acrescentar `regravar_no_login: false` (e sal_origem: null) no `tx.alterar` (:303-310). Trilha (:314) leva só origem/algoritmo/conta; NOME da candidata pode ir (não é segredo), nunca resumo/sal. |
| apps/api/src/sessao/servico-sessao.ts:747-772 `autenticarComOrigem` | 'forte-ok' monta conta com `trocaObrigatoria:false` e usa só `provisoria` | `usuario.exige_troca_senha` (lido só em sessao/fonte-propria.ts:171,213-216) é IGNORADO no caminho forte: se o conector marcar a troca só em `usuario.exige_troca_senha`, ela se perde após a regravação | marcar a troca na credencial (troca_obrigatoria=1) e passar `provisoria:true` no desfecho do login legado; não depender de exige_troca_senha. |
| apps/api/src/modulos/acesso/senha/porta-senha.ts:155-168 (gravar troca/redefinição) e apps/api/src/modulos/portal-medico/porta-propria.ts:365-377 | `valores` não toca `regravar_no_login` | troca, redefinição pelo gestor, recuperação por e-mail e portal gravam algoritmo='argon2id' mas deixam `regravar_no_login=1` (o CHECK passa); qualquer leitor futuro da coluna erra; o Sincronizar acharia "ainda legada" e SOBRESCREVERIA a senha escolhida no produto | incluir `regravar_no_login: false` (e `sal_origem: null`) nos dois `valores`. O conector deve decidir "ainda legada" por `algoritmo = <legado> AND regravar_no_login=1`, nunca só pela flag. |
| packages/dominio-acesso/src/usuario/credencial-inicial.ts:17-47 e apps/api/src/modulos/administracao/operacoes-usuario-propria.ts:91,123-129 | criação com senha inicial: `incluir` | usuário migrado já tem a legada: UNIQUE(usuario_id) recusa se alguém tentar a "criação com senha" sobre ele | conferir que a criação só roda para conta nova (hoje é o caso); sem mudança se mantido. |
| apps/api/src/modulos/administracao/fonte-propria.ts:861,954 (`senhaDefinida = COUNT(credencial)>0`) e :934-936 (trocas/última do histórico) | conta credencial de qualquer algoritmo | ficha mostra "Senha: sim" para a legada (correto: entra com a antiga); `trocas` passa a incluir as 5.105 linhas migradas e `ultima` é a data da origem (aceitável, é histórico real) | opcional: ficha com situação `legada-migrada` (campo novo em tipos.ts:111/310 e usuarios.controller.ts:262) para o gestor saber que a pessoa ainda não trocou. |
| apps/web/src/modulos/administracao/telas/FichaUsuarioTela.vue:505-506 (`semSenhaPilula` "Sem senha: ainda não entra"), :619-635 | depende de `senhaDefinida` | com a legada, a pílula SOME para os 924 (correto). Os 163 sem senha na origem (53 'T' vazia + 110 'F') seguem com a pílula e precisam de convite/provisória | pílula nova opcional "Senha do sistema anterior: troca na entrada" (i18n.ts:369 vizinho). |
| apps/api/src/modulos/administracao/fonte-memoria.ts:52,165,340,653,1085 e porta-identidade-memoria.ts:74,192 | dublês | testes da memória não conhecem a legada | estender os dublês com uma conta legada. |
| apps/api/src/sessao/recuperacao-plataforma.ts:223-254, fonte-plataforma.ts:60-165, suporte/porta-propria-plataforma.ts | conta da PLATAFORMA (outra tabela) | não afetado | nada. |
| apps/api/src/sessao/dispositivo-segundo-fator.ts:175, porta-pin-propria.ts:212, sadt/porta-propria.ts, integracao/porta-propria.ts:1256 | `algoritmo` de outras tabelas (dispositivo, PIN, portal SADT, assinatura) | não afetado | nada. |

## 3. Reuso de senha com o histórico migrado (sha1 com sal da origem)

- Hoje: apps/api/src/modulos/acesso/senha/porta-senha.ts:199-218 `reusoNoBanco` filtra `algoritmo='argon2id'` na credencial (:207-211) e no histórico (:213-217). Chamadores: servico-sessao.ts:1551 (troca) e :1851 (redefinição pelo gestor/recuperação, candidata aleatória).
- FALHA CONCRETA sem mudança: na troca obrigatória logo após o login legado, se a regravação (gravarForte) falhar (ela engole erro, servico-identidade.ts ~320 "não impede o login"), a credencial segue legada e o reuso NÃO confere a atual → a pessoa pode "trocar" para a MESMA senha antiga. A troca de servico-sessao.ts:1533 só barra `senhaNova === senhaAtual` textual (cobre o caso direto, não a variação de caixa se a fórmula for sha1(UPPER)).
- Regra proposta:
  1. `igual-atual`: se a credencial é legada, conferir a senha nova pela fórmula fixada (domínio) contra resumo+sal; se já regravada, o argon2id atual cobre.
  2. `repetida`: incluir no SELECT do histórico `algoritmo IN ('sha1','sha1_sal_externo')` (e o embrulhado, se adotado), ler `dados`->sal e conferir pela MESMA função de domínio, dentro da janela `ocorrido_em >= desde` e do teto HISTORICO_REUSO_MAXIMO=24. Custo: SHA-1 é barato (sem argon2 por linha), salvo se embrulhado.
  3. Fórmula: só a FIXADA (parâmetro do cliente gravado após a prova com conta de teste); no reuso nunca testar as 7 candidatas (falso positivo: sha1(UPPER) recusaria variação só de caixa — aceitável, mas tem de ser a fórmula real).
  4. Linhas com `hash_senha NULL` (formato não reconhecido) seguem ignoradas.
  5. Janela: o histórico migrado tem `ocorrido_em` da origem; a última linha = senha atual (919/919), então mesmo fora da janela a regra 1 cobre a atual.
- Domínio: a conferência sha1-com-sal vai a packages/dominio-acesso (nova, junto de cifra-plataforma.ts), sem log de resumo/sal; a porta só lê.

## 4. Testes existentes a estender

- apps/api/src/modulos/acesso/identidade/servico-identidade.spec.ts e porta-identidade-propria.int.spec.ts (redefinicaoObrigatoria, gravarForte, contagens, lista por classe).
- apps/api/src/modulos/acesso/senha/porta-senha.spec.ts e porta-senha-redefinicao.spec.ts (regravar_no_login zerado; reuso contra legado e histórico sha1_sal_externo).
- apps/api/src/sessao/troca-senha.spec.ts, fonte-propria.int.spec.ts, recusa-senha.int.spec.ts (troca obrigatória após login legado; não aceita a antiga).
- apps/api/src/modulos/acesso/aplicacao/entrar.spec.ts (desfecho legado-ok → trocaSenha 'senha-provisoria').
- apps/api/src/modulos/administracao/usuarios-redefinir-senha.spec.ts e operacoes-usuario-propria.int.spec.ts (redefinição pelo gestor sobre legada zera a flag).
- apps/api/src/modulos/portal-medico/porta-propria.int.spec.ts (troca do portal zera a flag).
- packages/dominio-acesso: spec de credencial-forte (situacaoCredencial/caminhoDoLogin com a classe nova).
- Web: spec de FichaUsuarioTela/UsuariosTela e i18n-identidade (classe nova).

## 5. Riscos

1. Algoritmo da legada = 'argon2id' → login falha calado e todos a tratam como forte. Usar valor próprio + CHECK novo.
2. Flag `regravar_no_login` não zerada por porta-senha/portal/gravarForte → Sincronizar sobrescreve senha escolhida no produto (viola "decisão do cliente vence a origem").
3. `redefinicaoObrigatoria` atual bloqueia os 924 se a classe não for separada.
4. Troca obrigatória perdida se marcada só em usuario.exige_troca_senha (caminho forte ignora).
5. Histórico migrado já guarda SHA-1 solto (5.105 linhas): decidir embrulhar ou registrar a exceção.
6. 163 sem senha na origem continuam dependendo de convite/provisória (sem e-mail → provisória pelo gestor).
