# Orçamento: e2e-estavel (28/11 04h15)

A importação completa do dono está parada porque a esteira cai, de forma intermitente, no pacote @jornada: em 2 de 4
rodadas com taskset 0-3 (4 CPUs, como o runner do GitHub), uma tela não apareceu depois de page.goto no servidor de
desenvolvimento do Vite: 'campo-login' no m31.spec.ts:15 e 'dia-data' no agenda.spec.ts:155. A API estava no ar (o
ECONNREFUSED do log é só da subida). Tirar o pacote da esteira foi negado (supervisão): a saída é a causa real.
Um agente, com rodadas repetidas do pacote, acha a causa e a corrige sem afrouxar teste nem tempo-limite.

estimativa_M: 2
teto_M: 2.6
