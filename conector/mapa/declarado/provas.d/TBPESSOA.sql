SELECT doc, tipo FROM (
  SELECT pf.cpf AS doc, 'F' AS tipo FROM pessoa_fisica pf
   WHERE pf.excluido_em IS NULL AND pf.cpf IS NOT NULL AND (
     EXISTS (SELECT 1 FROM {ctl}.conector_origem co WHERE co.entidade_destino LIKE 'pessoa\_fisica%%'
              AND co.id_destino = pf.id AND co.excluido_em IS NULL)
     OR EXISTS (SELECT 1 FROM paciente pa JOIN {ctl}.conector_origem co ON co.entidade_destino = 'paciente'
                 AND co.id_destino = pa.id AND co.excluido_em IS NULL WHERE pa.pessoa_fisica_id = pf.id AND pa.excluido_em IS NULL)
     OR EXISTS (SELECT 1 FROM profissional p JOIN {ctl}.conector_origem co ON co.entidade_destino = 'profissional'
                 AND co.id_destino = p.id AND co.excluido_em IS NULL WHERE p.pessoa_fisica_id = pf.id AND p.excluido_em IS NULL))
  UNION
  SELECT pj.cnpj AS doc, 'J' AS tipo FROM pessoa_juridica pj
   WHERE pj.excluido_em IS NULL AND pj.cnpj IS NOT NULL
     AND EXISTS (SELECT 1 FROM {ctl}.conector_origem co WHERE co.entidade_destino LIKE 'pessoa\_juridica%%'
                  AND co.id_destino = pj.id AND co.excluido_em IS NULL)
  UNION
  SELECT f.cnpj AS doc, 'J' AS tipo FROM empresa_fornecedora f
    JOIN {ctl}.conector_origem co ON co.entidade_destino = 'empresa_fornecedora' AND co.id_destino = f.id
     AND co.tabela_origem = 'TBFORNEC' AND co.excluido_em IS NULL
   WHERE f.excluido_em IS NULL AND f.cnpj IS NOT NULL
  UNION
  SELECT f.cpf AS doc, 'F' AS tipo FROM empresa_fornecedora f
    JOIN {ctl}.conector_origem co ON co.entidade_destino = 'empresa_fornecedora' AND co.id_destino = f.id
     AND co.tabela_origem = 'TBFORNEC' AND co.excluido_em IS NULL
   WHERE f.excluido_em IS NULL AND f.cpf IS NOT NULL
) identidade
