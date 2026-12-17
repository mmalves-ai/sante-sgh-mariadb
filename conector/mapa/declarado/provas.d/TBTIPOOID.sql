SELECT e.id, e.id AS codigo, e.rotulo FROM (
SELECT 1 AS id, 'Entidades de Classe' AS rotulo, 'outro' AS dominio
UNION ALL SELECT 2 AS id, 'Conselho' AS rotulo, 'outro' AS dominio
UNION ALL SELECT 3 AS id, 'Número de registro' AS rotulo, 'registro_conselho' AS dominio
UNION ALL SELECT 4 AS id, 'UF de registro' AS rotulo, 'uf_conselho' AS dominio
UNION ALL SELECT 5 AS id, 'Especialidade' AS rotulo, 'especialidade' AS dominio
UNION ALL SELECT 6 AS id, 'Dados do paciente' AS rotulo, 'outro' AS dominio
UNION ALL SELECT 7 AS id, 'CPF do paciente' AS rotulo, 'cpf' AS dominio
UNION ALL SELECT 8 AS id, 'Dados da unidade de saude' AS rotulo, 'outro' AS dominio
UNION ALL SELECT 9 AS id, 'CNES' AS rotulo, 'cnes' AS dominio
UNION ALL SELECT 10 AS id, 'CNPJ da unidade de saúde' AS rotulo, 'cnpj' AS dominio
) e
WHERE EXISTS (SELECT 1 FROM information_schema.CHECK_CONSTRAINTS c
               WHERE c.CONSTRAINT_SCHEMA = DATABASE() AND c.TABLE_NAME = 'oid_icp'
                 AND c.CONSTRAINT_NAME = 'ck_oid_icp_tipo'
                 AND LOCATE(CONCAT('''', e.dominio, ''''), c.CHECK_CLAUSE) > 0)
