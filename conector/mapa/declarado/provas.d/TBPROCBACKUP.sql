SELECT e.id, e.id AS codigo, e.rotulo FROM (
SELECT 1 AS id, 'Backup' AS rotulo, 'copia' AS processo
UNION ALL SELECT 2 AS id, 'Restore' AS rotulo, 'restauracao' AS processo
) e
WHERE EXISTS (SELECT 1 FROM information_schema.CHECK_CONSTRAINTS c
               WHERE c.CONSTRAINT_SCHEMA = DATABASE() AND c.TABLE_NAME = 'verificacao_backup'
                 AND c.CONSTRAINT_NAME = 'ck_verificacao_backup_processo'
                 AND LOCATE(CONCAT('''', e.processo, ''''), c.CHECK_CLAUSE) > 0)
-- X-provas (17/12): rótulos reais 1 Backup = copia, 2 Restore = restauracao (verificacao_backup.processo, CHECK vivo).
