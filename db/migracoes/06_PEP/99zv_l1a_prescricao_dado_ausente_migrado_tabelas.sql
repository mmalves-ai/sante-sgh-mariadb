-- Recusas da cauda (rodada L, L'1a): componentes da prescrição migrados sem o dado na origem (decisão 72).
-- Contagens na origem da ProntoCardio: dose 0 ou vazia em 2.525 de 166.974 componentes da solução (nenhuma negativa);
-- quantidade 0 ou vazia em 302 de 1.240.202 materiais (nenhuma negativa); velocidade e unidade vazias nas mesmas
-- 14.205 de 107.502 mudanças de velocidade, e início sentinela (< 1901) em 6.122 delas; indicação clínica vazia em 774
-- de 910 hemocomponentes. Entram nulos, com aviso (dose_nao_informada_na_origem, quantidade_nao_informada_na_origem,
-- velocidade_nao_informada_na_origem, data_sentinela, indicacao_clinica_nao_informada_na_origem). Nenhuma dose, data ou
-- indicação presumida (decisão 47). O registro novo continua exigindo tudo; a requisição transfusional exige a própria
-- indicação.
-- Só relaxa no registro migrado (origem = 'migracao'). Idempotente e válida em qualquer ordem (ADR 0002): MODIFY
-- repetível, ADD COLUMN IF NOT EXISTS, DROP CONSTRAINT IF EXISTS antes de recriar.
ALTER TABLE prescricao_item_solucao_etapa
  MODIFY COLUMN dose DECIMAL(15,4) NULL COMMENT 'Dose do componente na etapa; nula só no componente migrado sem dose na origem',
  DROP CONSTRAINT IF EXISTS ck_prescricao_item_solucao_etapa_dose;
ALTER TABLE prescricao_item_solucao_etapa
  ADD CONSTRAINT ck_prescricao_item_solucao_etapa_dose CHECK ((dose IS NOT NULL OR origem = 'migracao') AND (dose IS NULL OR dose > 0) AND (quantidade IS NULL OR quantidade > 0) AND (volume_ml IS NULL OR volume_ml > 0));

ALTER TABLE prescricao_item_material
  MODIFY COLUMN quantidade DECIMAL(15,4) NULL COMMENT 'Quantidade por dose; nula só no material migrado sem quantidade na origem',
  DROP CONSTRAINT IF EXISTS ck_prescricao_item_material_02;
ALTER TABLE prescricao_item_material
  ADD CONSTRAINT ck_prescricao_item_material_02 CHECK ((quantidade IS NOT NULL OR origem = 'migracao') AND (quantidade IS NULL OR quantidade > 0));

ALTER TABLE prescricao_item_velocidade
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'Como o registro entrou: sistema, migracao ou integracao',
  MODIFY COLUMN velocidade DECIMAL(15,4) NULL COMMENT 'Nova velocidade de infusão; nula só na mudança migrada sem velocidade na origem',
  MODIFY COLUMN unidade_infusao_id BIGINT UNSIGNED NULL COMMENT 'Unidade da velocidade; nula só na mudança migrada sem velocidade na origem',
  MODIFY COLUMN inicio_em DATETIME(3) NULL COMMENT 'Início da vigência da nova velocidade; nulo só na mudança migrada com data sentinela na origem',
  MODIFY COLUMN ocorrido_em DATETIME(3) NULL COMMENT 'Momento do registro; nulo só na mudança migrada com data sentinela na origem',
  DROP CONSTRAINT IF EXISTS ck_prescricao_item_velocidade_origem,
  DROP CONSTRAINT IF EXISTS ck_prescricao_item_velocidade_dado_migrado;
ALTER TABLE prescricao_item_velocidade
  ADD CONSTRAINT ck_prescricao_item_velocidade_origem CHECK (origem IN ('sistema','migracao','integracao')),
  ADD CONSTRAINT ck_prescricao_item_velocidade_dado_migrado CHECK ((velocidade IS NOT NULL AND unidade_infusao_id IS NOT NULL AND inicio_em IS NOT NULL AND ocorrido_em IS NOT NULL) OR origem = 'migracao');

ALTER TABLE prescricao_item_hemocomponente
  MODIFY COLUMN indicacao_clinica TEXT NULL COMMENT 'Indicação clínica; nula só no hemocomponente migrado sem indicação na origem',
  DROP CONSTRAINT IF EXISTS ck_prescricao_item_hemocomponente_indicacao_migrada;
ALTER TABLE prescricao_item_hemocomponente
  ADD CONSTRAINT ck_prescricao_item_hemocomponente_indicacao_migrada CHECK (indicacao_clinica IS NOT NULL OR origem = 'migracao');
