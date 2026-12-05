-- P10 (08-SGO L113, F7): o portal do prestador credenciado.
-- 1) A identidade da conta do portal (criar, alterar, reemitir e ativar o acesso): o resumo do código de ativação de
--    uso único (SHA-256, nunca o código), a validade dele, o resumo da senha (Argon2id, nunca a senha), o segredo do
--    autenticador cifrado com a chave mestra do ambiente (nunca em claro) e o bloqueio temporário pelas tentativas
--    erradas. Segue o modelo da conta do portal do profissional externo (17_INTG/23).
-- 2) As funções liberadas para a conta ficam em conta_portal_prestador_funcao; o catálogo das funções do portal ganha
--    as quatro funções que o portal oferece hoje (o código é o nome da função do contrato).
-- 3) A análise do documento enviado pelo portal (aceito ou rejeitado com o motivo em mensagem_erro): quem e quando.
-- Idempotente e válida em qualquer ordem (ADR 0002): ADD COLUMN/KEY IF NOT EXISTS, DROP CONSTRAINT IF EXISTS antes de
-- recriar, INSERT só do que falta.
ALTER TABLE conta_portal_prestador
  ADD COLUMN IF NOT EXISTS ativacao_resumo CHAR(64) NULL COMMENT 'SHA-256 do código de ativação de uso único; nunca o código',
  ADD COLUMN IF NOT EXISTS ativacao_valida_ate DATETIME(3) NULL COMMENT 'Fim da validade do código de ativação',
  ADD COLUMN IF NOT EXISTS resumo_senha VARCHAR(255) NULL COMMENT 'Resumo da senha com sal; a senha nunca é guardada',
  ADD COLUMN IF NOT EXISTS segredo_segundo_fator_cifrado VARCHAR(255) NULL COMMENT 'Segredo do autenticador cifrado com a chave mestra do ambiente; nunca em claro',
  ADD COLUMN IF NOT EXISTS bloqueada_ate DATETIME(3) NULL COMMENT 'Entrada bloqueada até este instante pelas tentativas erradas',
  ADD COLUMN IF NOT EXISTS nome_responsavel VARCHAR(150) NULL COMMENT 'Nome de quem usa a conta no prestador, informado pelo credenciamento',
  ADD COLUMN IF NOT EXISTS tipo_atendimento_portal SMALLINT UNSIGNED NOT NULL DEFAULT 0 COMMENT 'Tipo de atendimento liberado para o pedido (0 = todos)',
  ADD UNIQUE KEY IF NOT EXISTS uq_conta_portal_prestador_ativacao_resumo (ativacao_resumo),
  DROP CONSTRAINT IF EXISTS ck_conta_portal_prestador_credencial,
  DROP CONSTRAINT IF EXISTS ck_conta_portal_prestador_convite;
ALTER TABLE conta_portal_prestador
  ADD CONSTRAINT ck_conta_portal_prestador_credencial CHECK (
    situacao <> 'ativa' OR origem = 'migracao' OR (resumo_senha IS NOT NULL AND segredo_segundo_fator_cifrado IS NOT NULL)),
  ADD CONSTRAINT ck_conta_portal_prestador_convite CHECK (
    situacao <> 'convidada' OR origem = 'migracao' OR (ativacao_resumo IS NOT NULL AND ativacao_valida_ate IS NOT NULL));

INSERT INTO funcao_portal_prestador (codigo, descricao, ativo, grupo, ordem, exige_certificado_digital, criado_em)
SELECT f.codigo, f.descricao, TRUE, f.grupo, f.ordem, FALSE, NOW(3)
  FROM (SELECT 'solicitar' AS codigo, 'Pedir autorização' AS descricao, 'autorizacao' AS grupo, 1 AS ordem
        UNION ALL SELECT 'cancelar', 'Cancelar pedido de autorização', 'autorizacao', 2
        UNION ALL SELECT 'consultar', 'Consultar autorizações e elegibilidade', 'consulta', 3
        UNION ALL SELECT 'protocolo', 'Abrir e acompanhar protocolo', 'protocolo', 7) f
 WHERE NOT EXISTS (SELECT 1 FROM funcao_portal_prestador x WHERE x.codigo = f.codigo);

ALTER TABLE arquivo_enviado_prestador
  ADD COLUMN IF NOT EXISTS analisado_em DATETIME(3) NULL COMMENT 'Quando a operadora aceitou ou rejeitou o documento',
  ADD COLUMN IF NOT EXISTS analisado_por BIGINT UNSIGNED NULL COMMENT 'Usuário da operadora que analisou o documento',
  DROP CONSTRAINT IF EXISTS ck_arquivo_enviado_prestador_analise;
ALTER TABLE arquivo_enviado_prestador
  ADD CONSTRAINT ck_arquivo_enviado_prestador_analise CHECK (
    tipo_conteudo <> 'documento' OR situacao NOT IN ('aceito','rejeitado') OR origem = 'migracao' OR analisado_em IS NOT NULL);
