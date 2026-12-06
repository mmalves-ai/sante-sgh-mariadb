-- C1-099 (decisão 113, 05/12): códigos do LEDI e-SUS APS 8.7.5 nos vocabulários do cadastro.
-- 1. orientacao_sexual_declarada e identidade_de_genero ganham codigo_esus (anulável: 'nao_declarado' e
--    'nao_informada' não têm código no e-SUS APS; a exportação omite o campo quando nulo).
-- 2. situacao_convivio_familiar: os códigos 1 a 6 e 9 não existem no LEDI. A tabela passa a ter o código próprio
--    (vocabulário neutro, chave natural como nas outras listas) e codigo_esus fica anulável. Nada é apagado: o valor
--    antigo de codigo_esus fica na linha; o código próprio é preenchido só pela descrição da semente (mapa explícito,
--    sem presumir); linha que o cliente criou ou renomeou fica sem código próprio até ser revista.
-- Idempotente e válida em qualquer ordem (ADR 0002): ADD COLUMN IF NOT EXISTS, MODIFY repetível, DROP INDEX IF EXISTS
-- antes de recriar, UPDATE só onde o código ainda é nulo.

ALTER TABLE orientacao_sexual_declarada
  ADD COLUMN IF NOT EXISTS codigo_esus VARCHAR(10) NULL COMMENT 'Código da orientação sexual no LEDI do e-SUS APS; nulo quando não há código de envio' AFTER descricao;

UPDATE orientacao_sexual_declarada
   SET codigo_esus = CASE codigo
         WHEN 'heterossexual' THEN '148'
         WHEN 'bissexual' THEN '154'
         WHEN 'gay' THEN '196'
         WHEN 'lesbica' THEN '197'
         WHEN 'assexual' THEN '198'
         WHEN 'pansexual' THEN '199'
         WHEN 'outra' THEN '155'
       END
 WHERE codigo_esus IS NULL
   AND codigo IN ('heterossexual','bissexual','gay','lesbica','assexual','pansexual','outra');

ALTER TABLE identidade_de_genero
  ADD COLUMN IF NOT EXISTS codigo_esus VARCHAR(10) NULL COMMENT 'Código da identidade de gênero no LEDI do e-SUS APS; nulo quando não há código de envio' AFTER descricao;

UPDATE identidade_de_genero
   SET codigo_esus = CASE codigo
         WHEN 'homem_transgenero' THEN '149'
         WHEN 'mulher_transgenero' THEN '150'
         WHEN 'travesti' THEN '156'
         WHEN 'homem_cisgenero' THEN '200'
         WHEN 'mulher_cisgenero' THEN '201'
         WHEN 'nao_binario' THEN '203'
         WHEN 'outra' THEN '151'
       END
 WHERE codigo_esus IS NULL
   AND codigo IN ('homem_transgenero','mulher_transgenero','travesti','homem_cisgenero','mulher_cisgenero','nao_binario','outra');

ALTER TABLE situacao_convivio_familiar
  ADD COLUMN IF NOT EXISTS codigo VARCHAR(40) NULL COMMENT 'Código próprio da situação de convívio (chave natural)' AFTER id,
  MODIFY COLUMN codigo_esus VARCHAR(10) NULL COMMENT 'Código antigo da situação de convívio; não existe no LEDI do e-SUS APS e não é enviado';
ALTER TABLE situacao_convivio_familiar DROP INDEX IF EXISTS uq_situacao_convivio_familiar_codigo;
ALTER TABLE situacao_convivio_familiar ADD UNIQUE KEY uq_situacao_convivio_familiar_codigo (codigo);

UPDATE situacao_convivio_familiar
   SET codigo = CASE descricao
         WHEN 'Convive com companheiro(a) e filho(s)' THEN 'convive_companheiro_e_filhos'
         WHEN 'Convive com companheiro(a), com laços conjugais e sem filhos' THEN 'convive_companheiro_sem_filhos'
         WHEN 'Convive com companheiro(a), com filho(s) e/ou outro(s) familiar(es)' THEN 'convive_companheiro_filhos_e_familiares'
         WHEN 'Convive com familiar(es), sem companheiro(a)' THEN 'convive_familiares_sem_companheiro'
         WHEN 'Convive com outra(s) pessoa(s), sem laços consanguíneos e/ou conjugais' THEN 'convive_outras_pessoas'
         WHEN 'Vive só' THEN 'vive_so'
         WHEN 'Não quis declarar' THEN 'nao_declarado'
       END
 WHERE codigo IS NULL
   AND descricao IN ('Convive com companheiro(a) e filho(s)',
                     'Convive com companheiro(a), com laços conjugais e sem filhos',
                     'Convive com companheiro(a), com filho(s) e/ou outro(s) familiar(es)',
                     'Convive com familiar(es), sem companheiro(a)',
                     'Convive com outra(s) pessoa(s), sem laços consanguíneos e/ou conjugais',
                     'Vive só',
                     'Não quis declarar');

-- O código antigo 1 a 6 e 9 não existe no LEDI do e-SUS APS (decisão 113): nas linhas da semente (casadas pelo código
-- próprio) ele sai, para nenhuma exportação futura mandar um código inválido. Linha criada pelo cliente fica como está.
UPDATE situacao_convivio_familiar
   SET codigo_esus = NULL
 WHERE codigo_esus IN ('1','2','3','4','5','6','9')
   AND codigo IN ('convive_companheiro_e_filhos','convive_companheiro_sem_filhos','convive_companheiro_filhos_e_familiares',
                  'convive_familiares_sem_companheiro','convive_outras_pessoas','vive_so','nao_declarado');
