# Orçamento: revisão geral das telas, terceira onda (28/12/2026)

estimativa_M: 37
teto_M: 48

Refeito às 19h20 de 28/12, antes do lançamento (era 21,5 e 28). A segunda onda chegou ao teto de 62 M.

**Causa do consumo na segunda onda:** a construção levou 74% do gasto. Os agentes de testes de navegação custaram de
4,1 a 5,5 M cada, contra cerca de 2,5 M dos demais, porque um só agente rodava, investigava e corrigia dezenas de
testes. As provas de gravação pararam no teto de ferramentas e deixaram partes por provar.

**O que muda:** no máximo 12 defeitos por agente; testes em lote, com leitura só das falhas; a fatia traz o que já foi
provado, para não repetir; compilação e tipos ficam com o orquestrador, antes do lançamento.

**Por que cresceu:** entraram quatro papéis com o que a segunda onda deixou por provar ou corrigir.

| Papel | Agentes | Custo unitário (M) | Total (M) |
|---|---|---|---|
| Acesso de emergência, cadastros nativos, clínico 2, pendências, visuais | 5 | 2,4 | 12 |
| Conta e financeiro 2, exames e cirurgia 2, gestão e administração 2, sobras dos testes | 4 | 2,6 | 10,4 |
| Vermelhos finais do E2E | 1 | 3 | 3 |
| Revisão de cada um | 10 | 0,37 | 3,7 |
| Correção dos achados | 9 | 0,85 | 7,7 |

Soma cerca de 37. No máximo 4 agentes ao mesmo tempo, contando os da segunda onda.
