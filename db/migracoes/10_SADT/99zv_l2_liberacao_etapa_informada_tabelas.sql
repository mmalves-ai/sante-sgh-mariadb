-- Recusas da cauda (rodada L', L2, decisão G2): evento de liberação de exame migrado com código de situação sem par
-- provado. Na ProntoCardio são 1.719.526 eventos: 1.642.468 com situação 1 e 77.058 com situação 2, nenhum nulo.
-- O 1 tem prova no PSQL da origem (o gatilho da gravação do resultado insere o evento com situação 1 ao liberar o
-- resultado) e vira liberacao_clinica pelo de-para do conector. O 2 não aparece em nenhum PSQL (é gravado pela
-- aplicação): 76.702 dos 77.058 vêm depois de um 1 do mesmo exame e nenhum foi visualizado no portal, mas o exame
-- continua liberado na origem (12.125 exames com o 2 como último evento, todos com a data de liberação do exame
-- preenchida), então revogação não está provada. A etapa fica nula só no evento migrado, com o código da origem em
-- etapa_informada e o aviso valor_fora_do_dominio do conector; nenhuma etapa presumida (decisão 47). O evento nulo
-- não entra nas etapas vigiadas pela integração (filtro por etapa) até o laboratório classificá-lo.
-- O evento novo continua exigindo a etapa. Idempotente e válida em qualquer ordem (ADR 0002).
ALTER TABLE liberacao_exame
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'sistema, migracao ou integracao',
  ADD COLUMN IF NOT EXISTS etapa_informada VARCHAR(30) NULL COMMENT 'Código da situação na origem sem etapa provada; só no evento migrado',
  MODIFY COLUMN etapa VARCHAR(30) NULL,
  DROP CONSTRAINT IF EXISTS ck_liberacao_exame_origem,
  DROP CONSTRAINT IF EXISTS ck_liberacao_exame_etapa_migrada;
ALTER TABLE liberacao_exame
  ADD CONSTRAINT ck_liberacao_exame_origem CHECK (origem IN ('sistema','migracao','integracao')),
  ADD CONSTRAINT ck_liberacao_exame_etapa_migrada CHECK (
    etapa IS NOT NULL OR (origem = 'migracao' AND etapa_informada IS NOT NULL));
