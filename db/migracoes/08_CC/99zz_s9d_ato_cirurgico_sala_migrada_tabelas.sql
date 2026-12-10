-- Cauda de recusas (S9-D, decisão N?): ato cirúrgico migrado sem a sala. Na origem da ProntoCardio, 9 dos 4.301 atos
-- têm a sala 0 (SMALLINT: sala não informada; nenhuma sala 0 no cadastro de salas; contagem de 10/12). Dado ausente
-- provado (precedente da decisão 72; o mesmo do agendamento cirúrgico, 08_CC/99zx): sala nula só no registro
-- migrado, com o aviso sala_nao_informada_na_origem do conector; o ato novo continua exigindo a sala. Nada é
-- presumido: o ato e os procedimentos dele entram, e o hospital completa a sala pela correção do ato.
-- Idempotente e válida em qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS.
ALTER TABLE ato_cirurgico
  MODIFY sala_cirurgica_id BIGINT UNSIGNED NULL COMMENT 'Sala do ato; obrigatória, salvo no registro migrado sem a sala na origem',
  DROP CONSTRAINT IF EXISTS ck_ato_cirurgico_sala_informada;
ALTER TABLE ato_cirurgico
  ADD CONSTRAINT ck_ato_cirurgico_sala_informada CHECK (sala_cirurgica_id IS NOT NULL OR origem = 'migracao');
