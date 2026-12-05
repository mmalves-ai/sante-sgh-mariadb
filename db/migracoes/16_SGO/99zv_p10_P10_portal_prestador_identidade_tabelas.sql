-- P10 (08-SGO L113, F7): o portal do prestador credenciado.
-- 1) A identidade da conta do portal (criar, alterar, reemitir e ativar o acesso): o resumo do código de ativação de
--    uso único (SHA-256, nunca o código), a validade dele, o resumo da senha (Argon2id, nunca a senha), o segredo do
--    autenticador cifrado com a chave mestra do ambiente (nunca em claro) e o bloqueio temporário pelas tentativas
--    erradas. Segue o modelo da conta do portal do profissional externo (17_INTG/23).
-- 2) As funções liberadas para a conta ficam em conta_portal_prestador_funcao; o catálogo das funções do portal ganha
--    as quatro funções que o portal oferece hoje (o código é o nome da função do contrato).
-- 3) A análise do documento enviado pelo portal (aceito ou rejeitado com o motivo em mensagem_erro): quem e quando.
-- 4) O tipo de atendimento liberado para a conta: NULL = todos os tipos (sem sentinela 0); um tipo escolhido é > 0.
-- Linhas que já existiam (saneamento explícito, sem dado presumido): uma conta ativa sem senha/autenticador gravados ou
-- convidada sem código de ativação, e um documento aceito/rejeitado sem o instante da análise, foram gravados antes destas
-- colunas existirem; o instante e a credencial não foram registrados e não se inventam. Elas ficam marcadas
-- (credencial_pendente; analise_sem_registro), as CHECKs valem para todo o resto, e a conta marcada só entra depois de
-- reemitir o acesso (a reemissão grava o convite e desmarca). A marcação só pega linha que violaria a CHECK, que não
-- existe mais depois da primeira execução: o arquivo roda de novo sem efeito.
-- Idempotente e válida em qualquer ordem (ADR 0002): ADD COLUMN/KEY IF NOT EXISTS, DROP CONSTRAINT IF EXISTS antes de
-- recriar, MODIFY para o tipo final, UPDATE só do que falta, INSERT só do que falta.
ALTER TABLE conta_portal_prestador
  ADD COLUMN IF NOT EXISTS ativacao_resumo CHAR(64) NULL COMMENT 'SHA-256 do código de ativação de uso único; nunca o código',
  ADD COLUMN IF NOT EXISTS ativacao_valida_ate DATETIME(3) NULL COMMENT 'Fim da validade do código de ativação',
  ADD COLUMN IF NOT EXISTS resumo_senha VARCHAR(255) NULL COMMENT 'Resumo da senha com sal; a senha nunca é guardada',
  ADD COLUMN IF NOT EXISTS segredo_segundo_fator_cifrado VARCHAR(255) NULL COMMENT 'Segredo do autenticador cifrado com a chave mestra do ambiente; nunca em claro',
  ADD COLUMN IF NOT EXISTS bloqueada_ate DATETIME(3) NULL COMMENT 'Entrada bloqueada até este instante pelas tentativas erradas',
  ADD COLUMN IF NOT EXISTS nome_responsavel VARCHAR(150) NULL COMMENT 'Nome de quem usa a conta no prestador, informado pelo credenciamento',
  ADD COLUMN IF NOT EXISTS tipo_atendimento_portal SMALLINT UNSIGNED NULL COMMENT 'Tipo de atendimento liberado para o pedido; NULL = todos os tipos',
  ADD COLUMN IF NOT EXISTS credencial_pendente BOOLEAN NOT NULL DEFAULT FALSE COMMENT 'Conta gravada antes da identidade do portal, sem senha ou convite registrados; entra só depois de reemitir o acesso',
  ADD UNIQUE KEY IF NOT EXISTS uq_conta_portal_prestador_ativacao_resumo (ativacao_resumo),
  DROP CONSTRAINT IF EXISTS ck_conta_portal_prestador_credencial,
  DROP CONSTRAINT IF EXISTS ck_conta_portal_prestador_convite,
  DROP CONSTRAINT IF EXISTS ck_conta_portal_prestador_tipo_atendimento;
-- Banco em que a versão anterior deste arquivo já rodou: a coluna saiu NOT NULL DEFAULT 0 ('0 = todos').
ALTER TABLE conta_portal_prestador
  MODIFY COLUMN tipo_atendimento_portal SMALLINT UNSIGNED NULL COMMENT 'Tipo de atendimento liberado para o pedido; NULL = todos os tipos';
UPDATE conta_portal_prestador SET tipo_atendimento_portal = NULL WHERE tipo_atendimento_portal = 0;
UPDATE conta_portal_prestador SET credencial_pendente = TRUE
 WHERE credencial_pendente = FALSE AND origem <> 'migracao'
   AND ((situacao = 'ativa' AND (resumo_senha IS NULL OR segredo_segundo_fator_cifrado IS NULL))
     OR (situacao = 'convidada' AND (ativacao_resumo IS NULL OR ativacao_valida_ate IS NULL)));
ALTER TABLE conta_portal_prestador
  ADD CONSTRAINT ck_conta_portal_prestador_credencial CHECK (
    situacao <> 'ativa' OR origem = 'migracao' OR credencial_pendente
    OR (resumo_senha IS NOT NULL AND segredo_segundo_fator_cifrado IS NOT NULL)),
  ADD CONSTRAINT ck_conta_portal_prestador_convite CHECK (
    situacao <> 'convidada' OR origem = 'migracao' OR credencial_pendente
    OR (ativacao_resumo IS NOT NULL AND ativacao_valida_ate IS NOT NULL)),
  ADD CONSTRAINT ck_conta_portal_prestador_tipo_atendimento CHECK (
    tipo_atendimento_portal IS NULL OR tipo_atendimento_portal > 0);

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
  ADD COLUMN IF NOT EXISTS analise_sem_registro BOOLEAN NOT NULL DEFAULT FALSE COMMENT 'Documento analisado antes do registro de quem e quando; o instante não foi gravado e não se presume',
  DROP CONSTRAINT IF EXISTS ck_arquivo_enviado_prestador_analise;
UPDATE arquivo_enviado_prestador SET analise_sem_registro = TRUE
 WHERE analise_sem_registro = FALSE AND tipo_conteudo = 'documento' AND situacao IN ('aceito','rejeitado')
   AND origem <> 'migracao' AND analisado_em IS NULL;
ALTER TABLE arquivo_enviado_prestador
  ADD CONSTRAINT ck_arquivo_enviado_prestador_analise CHECK (
    tipo_conteudo <> 'documento' OR situacao NOT IN ('aceito','rejeitado') OR origem = 'migracao'
    OR analise_sem_registro OR analisado_em IS NOT NULL);
