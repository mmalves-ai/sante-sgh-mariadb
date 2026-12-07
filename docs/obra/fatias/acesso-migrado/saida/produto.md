# Lente produto: o que a API e a tela fazem com o vínculo e o perfil gravados pela etapa acesso-migrado

3 achados: 1 alta, 1 média, 1 baixa.

## 1. Troca de grupo feita pelo cliente no dia da carga é desfeita no próximo Sincronizar (alta)

- `conector/sante_conector/acesso_migrado.py:101` (`meus = [x for x in vig if x[3] == conta]`) e `:123` (`if meus:` → encerra e atribui o grupo da origem).
- Produto: `apps/api/src/modulos/administracao/operacoes-usuario-propria.ts:196` (`acesso.trocar_grupo_usuario`, modo `corrigir` de `planoTrocaGrupo` quando a atribuição vigente começou hoje) faz `tx.alterar('usuario_perfil', …, { perfil_acesso_id })` **na mesma linha**: `criado_por` continua a conta de migração; só `alterado_por` vira o operador.
- Cenário: carga no dia D grava a atribuição do grupo A (início D, criado_por = conta de migração). No mesmo dia D o administrador troca o grupo do usuário para B na tela (modo corrigir: a linha passa a B, criado_por inalterado). No Sincronizar de D+1 (ou no reparo `acesso-migrado --executar`), a origem ainda diz A: a linha vigente B tem criado_por = conta → entra em `meus` → é encerrada (vigência ontem) e A é atribuído de novo. Resultado: a decisão do cliente é revertida sem aviso (contada como `perfil_trocado`), contra a regra "a decisão do cliente no produto vence a origem"; se B era um grupo mais restrito, o usuário recupera as permissões de A.
- Mesmo efeito com `acesso.perfil.alterar` (`apps/api/src/modulos/acesso/gestao-fonte-propria.ts:880`, cliente muda vigência/motivo da linha migrada): a linha segue com criado_por = conta e a etapa a trata como sua.
- Correção sugerida: "da etapa" = criado_por = conta **e** (alterado_por IS NULL ou alterado_por = conta); linha alterada por outro usuário é do cliente (`perfil_do_cliente_mantido`). Teste: linha da conta com alterado_por de operador e perfil diferente do grupo → nada encerrado.

## 2. Grupo inativo é atribuído e contado como sucesso, mas não dá permissão no login (média)

- `conector/sante_conector/acesso_migrado.py:184`: o mapa de grupos junta `perfil_acesso` só com `p.excluido_em IS NULL`, sem `p.ativo`.
- Mapa: `TBGRUUSU.ATIVO → perfil_acesso.ativo` (`conector/mapa/declarado/colunas.d/L5-01.tsv:4`).
- Produto: o login (`apps/api/src/sessao/fonte-propria.ts:247` e `:309`) só lê perfis com `p.ativo`; vincular e trocar grupo recusam grupo inativo (`grupo-inativo`, `conferirVinculoEstabelecimento` e `operacoes-usuario-propria.ts:184`). A coluna Grupo da tela Usuários (`SQL_GRUPO`, `administracao/fonte-propria.ts:114`) não filtra `p.ativo`.
- Cenário: usuário com GRUPO apontando para um grupo com ATIVO = 'N' na origem → a etapa grava `usuario_perfil` desse perfil e não registra pendência; a tela mostra o grupo ao lado do usuário, mas o login cai em `semAutorizacao()` (sem permissão nenhuma). O buraco "usuário sem permissão sem alarme" que a etapa veio fechar reaparece para esses usuários, e a conferência não o conta.
- Correção sugerida: grupo inativo → pendência própria (ex.: `grupo_inativo`, média) e nenhuma atribuição, como o produto faz; ou ao menos contagem no relatório.

## 3. Origem com mais de um estabelecimento: usuários só aparecem no de menor chave (baixa)

- `conector/sante_conector/acesso_migrado.py:58` (`estab_principal`) e o vínculo/perfil sempre nesse único estabelecimento.
- Produto: a tela Usuários (`SQL_VINCULO`) e o login (`sessao/fonte-propria.ts:173`) exigem vínculo vigente com o estabelecimento em que se entrou.
- Cenário: cliente cuja origem carrega 2 estabelecimentos (TBHOSPIT com 2 linhas) → todos os usuários ganham vínculo e perfil só no de menor chave; no segundo, a tela Usuários lista 0 e nenhum migrado consegue entrar, e a conferência não acusa (ela olha só o principal). Hoje a origem da Rede Santé tem 1 hospital, por isso baixa; o produto não pode ficar engessado nisso (ADR 0002). Correção mínima: com mais de um estabelecimento carregado, pendência/contagem explícita ("vínculo só no principal; demais a cargo do cliente").

## Conferido sem achado

- Vínculo gravado satisfaz `SQL_VINCULO` e o JOIN do login (excluido_em NULL, início = data do banco, fim NULL); o banco roda em UTC (`--default-time-zone=+00:00`), então `CURRENT_DATE` da etapa = `UTC_DATE()` do login.
- `perfil_acesso` migrado tem `estabelecimento_id` NULL: passa no filtro `(p.estabelecimento_id IS NULL OR = est)` do login.
- Encerramento do vínculo pelo cliente (`acesso.encerrar_vinculo_usuario`) fecha/anula vínculo e perfis; a etapa lê também as linhas encerradas/excluídas e não recria nem reatribui (conta `vinculo_encerrado_pelo_cliente` / `perfil_do_cliente_mantido`). Revogação (`acesso.perfil.revogar`) idem.
- `padrao`: o login não lê `usuario_estabelecimento.padrao`; a divergência com o produto (que marca padrão só sem outro vínculo vigente) não muda acesso.
- `criado_por` = conta de migração (usuário real, tipo `servico`, situação `inativo`): as telas de auditoria fazem `LEFT JOIN usuario` e mostram o login da conta; a segregação "ninguém altera o próprio perfil" compara com o login do alvo, não com criado_por.
- Usuário migrado inativo/bloqueado recebe vínculo e perfil (o produto recusaria vincular conta inativa), mas o login barra (`conta-impedida`) e o vínculo é o que permite ao cliente vê-lo e reativá-lo na tela: coerente, sem achado.
