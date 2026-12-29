-- Prontuário (revisão das telas): as vias de administração que a ficha anestésica oferece e o cadastro de fábrica não
-- trazia. Sem elas, o medicamento dado por via inalatória, peridural, perineural ou tópica não era gravado na ficha.
-- Só para frente e idempotente: o que o hospital já tem com o mesmo código fica como está, inclusive inativo.
INSERT IGNORE INTO via_de_uso (codigo, descricao, parenteral, exige_dispositivo, criado_em) VALUES
  ('inalatoria', 'Inalatória', FALSE, FALSE, UTC_TIMESTAMP(3)),
  ('peridural', 'Peridural', TRUE, TRUE, UTC_TIMESTAMP(3)),
  ('perineural', 'Perineural', TRUE, FALSE, UTC_TIMESTAMP(3)),
  ('topica', 'Tópica', FALSE, FALSE, UTC_TIMESTAMP(3));
