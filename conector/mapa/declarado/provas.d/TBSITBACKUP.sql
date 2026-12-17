SELECT e.id, e.id AS codigo, e.rotulo FROM (
SELECT 0 AS id, 'Não Reportado' AS rotulo, NULL AS dominio
UNION ALL SELECT 1 AS id, 'Em Andamento' AS rotulo, 'em_andamento' AS dominio
UNION ALL SELECT 2 AS id, 'Concluido' AS rotulo, 'concluido' AS dominio
UNION ALL SELECT 3 AS id, 'Falha' AS rotulo, 'falhou' AS dominio
) e
WHERE e.dominio IS NULL OR EXISTS (SELECT 1 FROM information_schema.CHECK_CONSTRAINTS c
               WHERE c.CONSTRAINT_SCHEMA = DATABASE() AND c.TABLE_NAME = 'verificacao_backup'
                 AND c.CONSTRAINT_NAME = 'ck_verificacao_backup_situacao'
                 AND LOCATE(CONCAT('''', e.dominio, ''''), c.CHECK_CLAUSE) > 0)
-- 0 'Não Reportado' sem valor no produto: é estado do registro de cópias do sistema antigo (consumidora TBLANBACKUP, 0 linhas)
-- X-provas (17/12): códigos e rótulos reais 0 a 3 (antes presumidos 1 a 4); 1 a 3 só contam com o valor no CHECK vivo.
