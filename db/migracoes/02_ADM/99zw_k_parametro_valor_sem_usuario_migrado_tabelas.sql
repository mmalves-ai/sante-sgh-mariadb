-- Recusas residuais (ensaio 8, rodada K, decisão do orquestrador, precedente das decisões 72 e 17_INTG/99zw): a
-- preferência por usuário dos setores (SIPAR*: endoscopia, outros, hemoterapia, laboratório, terapia, ultrassom, raio-x)
-- com o login em branco na origem (1 por tabela; 80 ou mais colunas preenchidas; nenhum valor de rede na origem) não
-- é lixo e não tem escopo provado: entra no nível usuário SEM usuário, só no registro migrado, com o aviso
-- preferencia_sem_usuario_na_origem do conector. Não vale para ninguém até o hospital atribuí-la (nada de escopo de
-- rede presumido). O registro novo continua exigindo o usuário. Idempotente.
ALTER TABLE parametro_valor
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'sistema, migracao ou integracao',
  DROP CONSTRAINT IF EXISTS ck_parametro_valor_origem,
  DROP CONSTRAINT IF EXISTS ck_parametro_valor_escopo;
ALTER TABLE parametro_valor
  ADD CONSTRAINT ck_parametro_valor_origem CHECK (origem IN ('sistema','migracao','integracao')),
  ADD CONSTRAINT ck_parametro_valor_escopo CHECK (
    (nivel = 'rede' AND estabelecimento_id IS NULL AND unidade_assistencial_id IS NULL AND perfil_acesso_id IS NULL AND usuario_id IS NULL)
    OR (nivel = 'estabelecimento' AND estabelecimento_id IS NOT NULL AND unidade_assistencial_id IS NULL AND perfil_acesso_id IS NULL AND usuario_id IS NULL)
    OR (nivel = 'unidade' AND unidade_assistencial_id IS NOT NULL AND perfil_acesso_id IS NULL AND usuario_id IS NULL)
    OR (nivel = 'perfil' AND perfil_acesso_id IS NOT NULL AND usuario_id IS NULL)
    OR (nivel = 'usuario' AND usuario_id IS NOT NULL)
    OR (nivel = 'usuario' AND usuario_id IS NULL AND origem = 'migracao'));
