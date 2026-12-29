-- Integração (revisão das telas): um padrão de troca por família. Sem eles, a primeira mensagem do parceiro é recusada.
-- Só para frente e idempotente: o que o hospital já tem fica como está, inclusive inativo.
INSERT IGNORE INTO padrao_troca (codigo, descricao, familia, criado_em)
  SELECT n.codigo, n.descricao, n.familia, UTC_TIMESTAMP(3) FROM (
    SELECT 'hl7v2' AS codigo, 'HL7 versão 2' AS descricao, 'hl7v2' AS familia
    UNION ALL SELECT 'fhir', 'HL7 FHIR', 'fhir'
    UNION ALL SELECT 'dicom', 'DICOM', 'dicom'
    UNION ALL SELECT 'tiss', 'TISS', 'tiss'
    UNION ALL SELECT 'api', 'API do parceiro', 'api'
    UNION ALL SELECT 'arquivo', 'Troca de arquivo', 'arquivo'
    UNION ALL SELECT 'proprio', 'Formato próprio', 'proprio') n
   WHERE NOT EXISTS (SELECT 1 FROM padrao_troca x WHERE x.familia <=> n.familia);
