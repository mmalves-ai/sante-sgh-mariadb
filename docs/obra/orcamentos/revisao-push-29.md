# Orçamento: revisao-push-29 (29/11 13h40)

Revisão adversarial do que vai no próximo push (origin f8e28fd6 → main 37a32272): pendências de cadastro da migração
(decisão 77) e a ação "Informar o caráter do atendimento" na conta (decisão 72), mais o LEFT JOIN do caráter na guia TISS.
Só leitura: os revisores leem o diff e os arquivos tocados; nenhum edita, nenhum roda E2E nem carga. As correções ficam
com o orquestrador, na consolidação.

estimativa_M: 5.5
teto_M: 7.2

Agentes: 3 revisores (domínio+persistência+SQL; API+permissões+segurança; web+E2E) e até 6 verificadores adversariais,
um por achado. LIMITE_AGENTES 10.

## BRIEF
- Diff: `git diff f8e28fd60..37a322721 -- <arquivos>`; lista em scratchpad/push-arquivos.txt.
- Procurar defeito real (correção, segurança, permissão, SQL, concorrência, contrato de efeito), não estilo.
- Regras do AGENTS.md que importam: nenhum nome SPDATA/MV no código; regra no domínio, nunca gatilho; só o
  @sgh/persistencia fala com o MariaDB; trilha e logs sem dado de pessoa; o caráter só preenche o NULL (decisão 72);
  pendência lida só da tabela própria do banco do cliente (decisão 77).
- Cada achado: arquivo, linha, o defeito, cenário concreto que falha. Sem achado, lista vazia.
