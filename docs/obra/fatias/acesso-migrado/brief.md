# Brief: revisão adversarial da etapa acesso-migrado

Contexto: no banco do cliente, os usuários migrados do sistema de origem não tinham vínculo com o estabelecimento
(`usuario_estabelecimento`) nem perfil de acesso (`usuario_perfil`). A tela Usuários (API
`apps/api/src/modulos/administracao/fonte-propria.ts`, `listarUsuarios`, filtro `SQL_VINCULO`) listava zero. A
correção é a etapa nova `conector/sante_conector/acesso_migrado.py`, ligada em `conector/sante_conector/motor.py`
(depois da carga do mapa), mais o comando de reparo `acesso-migrado` em `conector/sante_conector/cli.py` e
`conector/conector.sh`, com teste em `conector/testes/test_acesso_migrado.py`.

O diff completo está em `docs/obra/fatias/acesso-migrado/diff.patch`. Leia só ele num comando e abra outro arquivo
só se a sua lente exigir. Raiz: `/home/mmalves/workspace/redesante/sante-sgh-wt/usuario-vinculo`. Não edite nada
fora da sua saída.

Saída: grave os achados em `docs/obra/fatias/acesso-migrado/saida/<lente>.md`, um por item, com arquivo:linha,
cenário concreto de falha (entrada -> resultado errado) e gravidade (alta, média ou baixa). Só achado real e
demonstrável; o que você não conseguir demonstrar, não entra. Devolva até 6 linhas: quantos achados, por gravidade,
e o título de cada um.

Regras do projeto que valem aqui: nada de dado real de pessoa em saída (só contagens); regra de negócio no domínio
(o conector grava, não há gatilho); a decisão do cliente no produto vence a origem no Sincronizar; recusas e
pendências registram tabela, chave e regra, nunca valores.

ECONOMIA (regras): leitura em um comando, saída em arquivo, devolução curta, no máximo 40 ferramentas.
