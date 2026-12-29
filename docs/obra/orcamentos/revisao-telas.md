# Orçamento: revisão geral das telas (pedido do dono, 28/12/2026)

estimativa_M: 30
teto_M: 39

| Papel | Agentes | Custo unitário (M) | Total (M) |
|---|---|---|---|
| Construtor por grupo de módulos (revê, prova gravação e leitura, corrige com teste) | 12 | 1,5 | 18 |
| Revisor adversarial do diff (duas ondas) | 6 | 0,5 | 3 |
| Corretor só dos achados | 5 | 0,8 | 4 |

Soma 25 × 1,2 de margem = 30. Teto = +30%.

- Antes dos agentes, o orquestrador mede tudo por robô (829 telas em memória e as mesmas no banco, três larguras),
  corrige a base comum e gera as fatias por script (`sante-sgh-dados/obra/revisao-telas/fatias.py`).
- Uma volta de correção por onda. Teste pesado sob o lock comum.

## Passagem do teto (28/12, 12h30)

- Gasto 39,8 M contra o teto de 39, com 28 agentes lançados. A trava de quantidade parou novos lançamentos: suprimentos,
  financeiro, prontuário (parte 2) e pessoas ficam sem revisão adversarial nesta onda e entram na próxima.
- Causa: 12 construtores a 2,5 M cada (previsto 1,5). Grupos de ~70 telas eram grandes demais, e a autoconferência esperava
  em fila dupla (a própria e a comum da máquina), com até 5 tentativas de 10 minutos por agente.
- Correção: só a checagem de tipos usa a fila comum, com espera curta; a próxima onda tem orçamento próprio, fatias
  menores e no máximo 4 agentes ao mesmo tempo.
