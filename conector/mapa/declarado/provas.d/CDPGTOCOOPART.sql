SELECT d.item, d.item, d.rotulo FROM (
  SELECT 1 AS item, 'pagamento' AS valor_produto, 'Pagamentos' AS rotulo
  UNION ALL SELECT 2 AS item, 'coparticipacao' AS valor_produto, 'Cooparticipação e franquias' AS rotulo
) d
-- prova de não copiar (ADR 0006, 1) de CDPGTOCOOPART: cada item da lista fixa da origem, por código E rótulo (NOME), tem o valor
-- equivalente no domínio do produto (conjunto_criterio_aplicacao.finalidade, finalidade do valor do ato do credenciado; consumidora CDCREPAGCOOPA). Lista real conferida na imagem de referência (X-provas, 17/12): 1 Pagamentos = pagamento, 2 Cooparticipação e franquias = coparticipacao (equivalência parcial: o domínio tem franquia à parte; ADR 0007, 18).
-- A conferência do domínio contra o CHECK do modelo está em conector/testes/test_l8_13.py. Item novo ou removido, ou rótulo
-- trocado no mesmo código: prova_nao_conferida (alta), visível.
