# Lente integracao-seguranca — acesso-migrado

4 achados: 1 média, 3 baixas. Sem achado de LGPD (saídas só com contagens, regras e chave técnica; senha da conta
temporária nunca impressa; conta removida no `finally`; origem lida em SNAPSHOT READ). Chave da origem conferida:
`ler_origem` usa OCTETS + `chave_txt`, igual a `carga._ciclo` (L3) e a `carga_mapa._chave` (TBGRUUSU).

## 1. Troca de grupo feita pelo cliente no mesmo dia é desfeita no Sincronizar seguinte — média
- `conector/sante_conector/acesso_migrado.py:121` (`meus = [x for x in vig if x[3] == conta]`) e `:143-148`.
- O produto (`apps/api/src/modulos/administracao/operacoes-usuario-propria.ts:196-200`,
  `planoTrocaGrupo` em `packages/dominio-acesso/src/usuario/cadastro-usuario.ts:113`) troca o grupo **no lugar**
  (`UPDATE perfil_acesso_id`) quando a atribuição vigente começou hoje (modo `corrigir`). O `criado_por` continua o
  da conta de migração.
- Cenário: carga no dia D atribui MEDICOS (linha com `criado_por = conta`, início D). No mesmo dia o administrador
  troca para ENFERMAGEM pela tela, e a linha passa a ter `perfil_acesso_id = ENFERMAGEM`, mas o `criado_por` continua
  a conta. No Sincronizar de D+1 com a origem ainda em MEDICOS, `decidir` vê a linha em `meus` com perfil diferente
  do grupo, encerra a atribuição em D e atribui MEDICOS de novo (`perfil_trocado`). A escolha do cliente é revertida,
  contra a regra "a decisão do cliente vence". O critério "linha da etapa" teria de considerar também
  `alterado_por` diferente da conta (ou `versao > 1` alterada por outra conta).

## 2. Falha da leitura de GRUPO some sem pendência; perfis ficam todos sem atribuir — baixa
- `acesso_migrado.py:67-72` (CAST fixo `VARCHAR(31)`/`VARCHAR(50)`, `except Exception` → `None`) e `motor.py:461-463`.
- O `Leitor` dimensiona o CAST pelos bytes do catálogo (`leitor.py:135`). Aqui o tamanho é fixo. Cenário: origem com
  `GRUPO` ou `NOME` maior que o fixo (outra versão do sistema de origem, ou banco UTF8 com acento, que passa de 31
  bytes). O Firebird recusa por truncamento, e `ler_origem` devolve `None` para a tabela inteira. A etapa só vincula
  e devolve `origem_ausente: ["TBUSERS.GRUPO"]`, sem pendência e sem crítica. A carga fica `concluida`, e todos os
  migrados ficam sem perfil. É o mesmo sintoma do achado original, sem alarme no painel. O tipo do erro fica só em
  `ERROS`, uma lista global do módulo que ninguém lê e que cresce no worker de vida longa.

## 3. Falha da etapa na carga conta pendência que não existe na tabela — baixa
- `motor.py:469-474`.
- No `except`, a etapa soma 1 em `total` e cria `por_regra["usuario:acesso_migrado_falhou:alta"]`, mas não grava
  linha em `pendencia`. Cenário: `ContaMigracaoOcupada` (login da conta tomado), ou `IntegrityError` numa inserção.
  O contador do painel mostra uma pendência alta que a conciliação e o relatório, que contam pela tabela, não têm.
  Ela também não é resolvida pela execução seguinte. O padrão é o mesmo de `relatorio_falhou`, mas aqui a falha deixa
  todos os usuários invisíveis e a execução termina `concluida`, sem crítica.

## 4. Reparo `acesso-migrado`: trava só por consulta e nome de conta fixo — baixa
- `cli.py:289-298`.
- (a) A conferência `SELECT COUNT(*) ... cliente_ativo` não segura nada. Uma execução enfileirada logo depois (o
  `_cliente` foi chamado com `travar=False` e a consulta não registra o reparo) pode começar enquanto o reparo grava
  `usuario_estabelecimento`/`usuario_perfil` no mesmo banco. Resultado: chave única duplicada ou contagens
  inconsistentes.
- (b) O nome da conta, `sscon_acm_<ficha da plataforma>`, é o mesmo para qualquer cliente. Dois reparos simultâneos
  (clientes diferentes): o segundo `criar_usuario` faz `DROP USER` e recria a conta com GRANT só no banco dele. O
  `finally` do primeiro a remove enquanto o segundo ainda vai conectar (`banco.conectar` falha). Um sufixo com o
  código do cliente ou um aleatório resolve.
- Observação, não é defeito: para origem de arquivo (imagem), o reparo só vincula. Sai `ok: true` com
  `origem_lida: false`, e o grupo fica para a próxima carga.
