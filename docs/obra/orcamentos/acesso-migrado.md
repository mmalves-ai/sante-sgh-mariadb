# Orçamento: acesso-migrado

estimativa_M: 3
teto_M: 4

- **Achado (dono, 07/12/2026):** a tela Usuários vazia no ensaio_pc14 e na prontocardio. Os 1.087 usuários migrados
  estão sem vínculo com o estabelecimento (`usuario_estabelecimento` = 0) e sem perfil (`usuario_perfil` = 0): a carga
  do L3 não gravava nenhum dos dois, e a coluna GRUPO da origem não tinha destino.
- **Correção (orquestrador, sem agente):** etapa `conector/sante_conector/acesso_migrado.py`, depois da carga do mapa,
  ligada no motor; comando de reparo `conector.sh acesso-migrado <cliente> [--executar]`; teste sintético com banco.
- **Revisão adversarial:** 3 revisores com lentes distintas (regra e Sincronizar; integração com motor, CLI, segurança
  e LGPD; uso no produto pela API e pela tela), lendo só o diff. Cerca de 0,8 M cada: 2,4 M × 1,2 = **3 M**; teto 30%
  acima = **4 M**.
- **Prova:** teste novo verde; testes do motor verdes; ci-sim VERDE; reparo nos dois bancos com a tela relida pelo
  mesmo filtro da API.
