-- Recusas da carga (fase 3, S2a): competência em processamento da escrituração fiscal, parâmetros que a importação usa
-- para continuar a configuração do hospital (ADR 0006). Complementa a 99za, no mesmo formato e com o mesmo fundamento;
-- chaves, tipos, descrições e limites iguais aos de packages/contratos/src/parametros/continuidade.ts (conferido por
-- continuidade.spec.ts). Idempotente e válida em qualquer ordem (ADR 0002).

INSERT INTO modulo_sistema (codigo, descricao, ativo, ordem, criado_em)
  SELECT 'financeiro', 'Financeiro', TRUE, 0, UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM modulo_sistema WHERE codigo = 'financeiro');
DROP TEMPORARY TABLE IF EXISTS tmp_parametro_escrituracao;
CREATE TEMPORARY TABLE tmp_parametro_escrituracao AS
  SELECT * FROM (
    SELECT 'fiscal.escrituracao.anoProcessamento' AS chave, 'financeiro' AS modulo, 'Escrituração fiscal: ano da competência em processamento' AS descricao, 'inteiro' AS tipo, '0' AS valor_padrao, 0 AS minimo, 9999 AS maximo, 'financeiro' AS area_dona, NULL AS formato_expressao, TRUE AS permite_rede, TRUE AS permite_estabelecimento
    UNION ALL SELECT 'fiscal.escrituracao.mesProcessamento' AS chave, 'financeiro' AS modulo, 'Escrituração fiscal: mês da competência em processamento' AS descricao, 'inteiro' AS tipo, '0' AS valor_padrao, 0 AS minimo, 12 AS maximo, 'financeiro' AS area_dona, NULL AS formato_expressao, TRUE AS permite_rede, TRUE AS permite_estabelecimento
  ) x;
INSERT INTO parametro_definicao (chave, modulo_sistema_id, descricao, tipo, valor_padrao, permite_rede,
  permite_estabelecimento, minimo, maximo, area_dona, formato_expressao, fundamento, ativo, criado_em)
  SELECT x.chave, (SELECT MIN(m.id) FROM modulo_sistema m WHERE m.codigo = x.modulo), x.descricao, x.tipo, x.valor_padrao,
    x.permite_rede, x.permite_estabelecimento, x.minimo, x.maximo, x.area_dona, x.formato_expressao, 'Continuidade do hospital migrado (ADR 0006)', TRUE, UTC_TIMESTAMP(3)
  FROM tmp_parametro_escrituracao x
  WHERE NOT EXISTS (SELECT 1 FROM parametro_definicao d WHERE d.chave = x.chave);
UPDATE parametro_definicao d JOIN tmp_parametro_escrituracao x ON x.chave = d.chave
  SET d.descricao = x.descricao, d.tipo = x.tipo, d.valor_padrao = x.valor_padrao, d.minimo = x.minimo,
    d.maximo = x.maximo, d.area_dona = x.area_dona, d.formato_expressao = x.formato_expressao, d.alterado_em = UTC_TIMESTAMP(3)
  WHERE d.fundamento = 'Continuidade do hospital migrado (ADR 0006)'
    AND NOT (d.descricao <=> x.descricao AND d.tipo <=> x.tipo AND d.valor_padrao <=> x.valor_padrao
             AND d.minimo <=> x.minimo AND d.maximo <=> x.maximo AND d.area_dona <=> x.area_dona
             AND d.formato_expressao <=> x.formato_expressao);
DROP TEMPORARY TABLE tmp_parametro_escrituracao;
