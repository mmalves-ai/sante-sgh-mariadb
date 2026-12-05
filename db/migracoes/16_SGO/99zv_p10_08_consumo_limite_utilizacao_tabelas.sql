-- SGO, lote 99zv (P10-08, 08-SGO L98, C2-116): o registro de cada consumo do limite de utilização por período. O saldo
-- mensal (saldo_utilizacao_beneficiario) soma por competência e não responde à janela corrida (N dias ou N meses que
-- terminam no atendimento) nem à janela pelo aniversário do contrato; o consumo da janela é a soma destes registros
-- entre o início e o fim dela, sem presumir nada. Um registro por limite alcançado e por evento que seguiu (dentro do
-- limite, ou excedido com alerta ou auditoria); o pedido bloqueado não grava. Nada se apaga. Só para frente; idempotente.
-- O consumo é idempotente por evento: a mesma conta médica ou a mesma autorização consome cada limite uma vez só
-- (UNIQUE por limite e guia, e por limite e pedido; nulos não colidem). A porta devolve o registrado, sem somar.
CREATE TABLE IF NOT EXISTS consumo_limite_utilizacao (
  id                            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  beneficiario_plano_id         BIGINT UNSIGNED NOT NULL,
  limite_utilizacao_periodo_id  BIGINT UNSIGNED NOT NULL,
  data_evento                   DATE NOT NULL COMMENT 'Data do atendimento que consumiu o limite',
  prestador_rede_id             BIGINT UNSIGNED NULL COMMENT 'Prestador do atendimento (limite contado por prestador)',
  quantidade                    DECIMAL(15,4) NOT NULL DEFAULT 0,
  valor                         DECIMAL(15,2) NOT NULL DEFAULT 0,
  situacao                      VARCHAR(20) NOT NULL COMMENT 'dentro: coube no saldo; excedido: passou e seguiu; nao_apurado: consumo da janela não apurável (nível de acúmulo acima do beneficiário ou contagem por prestador sem prestador)',
  acao_excedente                VARCHAR(20) NULL COMMENT 'alertar ou auditar quando excedido',
  guia_conta_recebida_id        BIGINT UNSIGNED NULL COMMENT 'Conta médica que trouxe o evento',
  pedido_autorizacao_plano_id   BIGINT UNSIGNED NULL COMMENT 'Autorização que trouxe o evento',
  descricao                     VARCHAR(150) NOT NULL,
  criado_em                     DATETIME(3) NOT NULL,
  criado_por                    BIGINT UNSIGNED NULL,
  CONSTRAINT ck_consumo_limite_utilizacao_valores CHECK (quantidade >= 0 AND valor >= 0 AND (quantidade > 0 OR valor > 0)),
  CONSTRAINT ck_consumo_limite_utilizacao_situacao CHECK (situacao IN ('dentro','excedido','nao_apurado')),
  CONSTRAINT ck_consumo_limite_utilizacao_acao CHECK ((situacao IN ('dentro','nao_apurado') AND acao_excedente IS NULL) OR (situacao = 'excedido' AND acao_excedente IN ('alertar','auditar'))),
  KEY ix_consumo_limite_utilizacao_janela (beneficiario_plano_id, limite_utilizacao_periodo_id, data_evento),
  KEY ix_consumo_limite_utilizacao_limite (limite_utilizacao_periodo_id),
  KEY ix_consumo_limite_utilizacao_prestador (prestador_rede_id),
  KEY ix_consumo_limite_utilizacao_guia (guia_conta_recebida_id),
  KEY ix_consumo_limite_utilizacao_pedido (pedido_autorizacao_plano_id),
  CONSTRAINT fk_consumo_limite_utilizacao_beneficiario FOREIGN KEY (beneficiario_plano_id) REFERENCES beneficiario_plano (id) ON DELETE RESTRICT,
  CONSTRAINT fk_consumo_limite_utilizacao_limite FOREIGN KEY (limite_utilizacao_periodo_id) REFERENCES limite_utilizacao_periodo (id) ON DELETE RESTRICT,
  CONSTRAINT fk_consumo_limite_utilizacao_prestador FOREIGN KEY (prestador_rede_id) REFERENCES prestador_rede (id) ON DELETE RESTRICT,
  CONSTRAINT fk_consumo_limite_utilizacao_guia FOREIGN KEY (guia_conta_recebida_id) REFERENCES guia_conta_recebida (id) ON DELETE RESTRICT,
  CONSTRAINT fk_consumo_limite_utilizacao_pedido FOREIGN KEY (pedido_autorizacao_plano_id) REFERENCES pedido_autorizacao_plano (id) ON DELETE RESTRICT
) COMMENT='Cada consumo do limite de utilização por período, para a soma exata da janela';

ALTER TABLE consumo_limite_utilizacao
  ADD UNIQUE KEY IF NOT EXISTS uq_consumo_limite_utilizacao_limite_guia (limite_utilizacao_periodo_id, guia_conta_recebida_id),
  ADD UNIQUE KEY IF NOT EXISTS uq_consumo_limite_utilizacao_limite_pedido (limite_utilizacao_periodo_id, pedido_autorizacao_plano_id);
