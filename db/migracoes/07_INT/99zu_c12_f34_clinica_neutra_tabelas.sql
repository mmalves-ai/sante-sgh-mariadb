-- C12 F3.4 (achado alto da revisão): a clínica da internação sai da letra de um caractere para o vocabulário neutro,
-- a classificação da modalidade de internação ('clinica', 'cirurgica', 'pediatrica'...). Os limites de permanência
-- gravados por clínica (escopo 'clinica') passam a usar a mesma chave. Idempotente: só toca a chave ainda com letra,
-- e não sobrescreve um limite que já exista com a chave nova.
UPDATE limite_permanencia lp
   SET lp.chave = CASE lp.chave WHEN 'M' THEN 'clinica' WHEN 'C' THEN 'cirurgica' WHEN 'N' THEN 'pediatrica' END
 WHERE lp.escopo = 'clinica'
   AND lp.chave IN ('M', 'C', 'N')
   AND NOT EXISTS (
     SELECT 1 FROM (SELECT estabelecimento_id, escopo, chave FROM limite_permanencia) nova
      WHERE nova.estabelecimento_id = lp.estabelecimento_id
        AND nova.escopo = 'clinica'
        AND nova.chave = CASE lp.chave WHEN 'M' THEN 'clinica' WHEN 'C' THEN 'cirurgica' WHEN 'N' THEN 'pediatrica' END
   );
