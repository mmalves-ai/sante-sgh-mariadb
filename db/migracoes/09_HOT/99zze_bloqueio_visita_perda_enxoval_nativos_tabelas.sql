-- Portaria e rouparia (revisão das telas): os motivos do bloqueio de visita e da perda de roupa. Sem eles, o cliente novo não
-- bloqueia visita nem registra a perda.
-- Só para frente e idempotente: o que o hospital já tem fica como está, inclusive inativo.
INSERT IGNORE INTO motivo_bloqueio_visita (codigo, descricao, exige_justificativa, criado_em) VALUES
  ('pedido', 'Pedido do paciente ou da família', TRUE, UTC_TIMESTAMP(3)),
  ('judicial', 'Ordem judicial', TRUE, UTC_TIMESTAMP(3)),
  ('clinico', 'Decisão clínica', TRUE, UTC_TIMESTAMP(3)),
  ('sigilo', 'Sigilo da internação', TRUE, UTC_TIMESTAMP(3));

INSERT IGNORE INTO motivo_baixa_enxoval (codigo, descricao, categoria, criado_em)
  SELECT n.codigo, n.descricao, n.categoria, UTC_TIMESTAMP(3) FROM (
    SELECT 'extravio' AS codigo, 'Extravio (não voltou)' AS descricao, 'extravio' AS categoria
    UNION ALL SELECT 'dano', 'Dano (rasgo, furo)', 'dano'
    UNION ALL SELECT 'mancha', 'Mancha que não sai (condenada)', 'mancha'
    UNION ALL SELECT 'desgaste', 'Fim da vida útil', 'desgaste'
    UNION ALL SELECT 'evasao', 'Levada pelo paciente ou acompanhante', 'evasao'
    UNION ALL SELECT 'outro', 'Outro motivo', 'outro') n
   WHERE NOT EXISTS (SELECT 1 FROM motivo_baixa_enxoval x WHERE x.categoria <=> n.categoria);
