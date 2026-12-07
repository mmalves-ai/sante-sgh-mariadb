# Lente regra-sincronizar: decidir() e gravações de executar() (acesso_migrado.py)

Demonstrado chamando `decidir()` puro (imports de banco substituídos), sem dado real.

## 1. Grupo que reaparece na origem nunca é reatribuído (alta)
- `conector/sante_conector/acesso_migrado.py:120-129`
- Cenário: dia 1 a etapa atribui o perfil P (criado_por = conta de migração). Dia 2 o GRUPO fica vazio na origem:
  a etapa encerra a atribuição (vigencia_fim = dia 1) ou a exclui logicamente (se começou no mesmo dia). Dia 3 o
  GRUPO volta a P (ou passa a outro grupo carregado). Em `decidir`, `atuais` = [linha encerrada], `vig` = [],
  `meus` = [] (meus só olha vigentes), `not atuais` é falso → cai em `perfil_do_cliente_mantido`.
- Prova: `decidir({'k':1},{'k':'G'},{'G':10},{1:[(True,True)]},{1:[(5,10,False,C)]},C)` → `atribuir=[]`,
  `perfil_do_cliente_mantido=1`.
- Efeito: o usuário fica sem perfil para sempre (sem permissão), contado como "decisão do cliente", sem pendência.
  Não converge no Sincronizar. A distinção entre "encerrada pela etapa" e "encerrada pelo cliente" precisa olhar
  alterado_por/excluido_por (= conta) e não só criado_por; uma linha encerrada/excluída pela própria etapa não deve
  contar como decisão do cliente.

## 2. Grupo trocado para um grupo não carregado deixa o perfil antigo da etapa vigente (média)
- `conector/sante_conector/acesso_migrado.py:109-113`
- Cenário: a etapa atribuiu P1 (vigente, criado_por = conta). No Sincronizar o GRUPO passa a X, recusado ou ausente
  (sem perfil_acesso). O ramo `grupo_nao_carregado` só registra a pendência e não encerra `meus`.
- Prova: `decidir(..., {'k':'X'}, {'G':10}, ..., {1:[(5,10,True,C)]}, C)` → `encerrar=[]`, pendência
  `grupo_nao_carregado`.
- Efeito: o usuário mantém as permissões de um grupo que a origem já tirou dele. Incoerente com o ramo GRUPO vazio
  (linhas 102-108), que encerra a atribuição da etapa. O mesmo vale quando o grupo some da origem (perfil_acesso
  excluído/conector_origem excluído).

## 3. Pendência `usuario_sem_grupo` repetida mesmo com perfil atribuído pelo cliente (baixa)
- `conector/sante_conector/acesso_migrado.py:102-104`
- Cenário: GRUPO vazio na origem; o cliente atribui o perfil na tela (como a própria pendência pede). Em todo
  Sincronizar a pendência média `usuario_sem_grupo` volta, porque o ramo não olha se há perfil vigente do cliente.
- Prova: `decidir(..., {'k':''}, ..., {1:[(5,10,True,7)]}, C)` → pendência `usuario_sem_grupo`.
- Efeito: pendência que nunca fecha depois de resolvida; ruído no painel de recusas/pendências.

## Conferido sem achado
- Chaves únicas: vínculo só é inserido quando não há nenhuma linha no estabelecimento principal (sem colisão em
  uq_usuario_estabelecimento_par); a troca e volta no mesmo dia reativa a linha de hoje antes de inserir (sem
  colisão em uq_usuario_perfil_par).
- CHECK de vigência: encerrar grava ontem só se o início é anterior a hoje; começou hoje vira exclusão lógica.
- Padrão de entrada: só marcado quando não há padrão vigente em outro estabelecimento.
- Vínculo encerrado/excluído pelo cliente não é recriado e a conferência só o conta.
