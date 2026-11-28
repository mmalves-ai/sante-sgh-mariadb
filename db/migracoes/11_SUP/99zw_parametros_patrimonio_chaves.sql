-- Recusas da carga (fase 3, S2b): catálogo das 18 opções do patrimônio (parametro_definicao, chave patrimonio.<nome>),
-- para o parâmetro trazido da implantação ligar pela chave (sem ela cada item recusa com codigo_inexistente_destino).
-- Valem para a rede e o estabelecimento. Marcação: booleano sim/nao; dias: inteiro; código da lista do hospital: texto.
-- Idempotente (chave única; módulo criado só se faltar).
INSERT INTO modulo_sistema (codigo, descricao, ativo, ordem, criado_em)
  SELECT 'patrimonio', 'Patrimônio', TRUE, 0, UTC_TIMESTAMP(3) FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM modulo_sistema WHERE codigo = 'patrimonio');
INSERT IGNORE INTO parametro_definicao (chave, modulo_sistema_id, descricao, tipo, permite_rede, permite_estabelecimento, permite_unidade, permite_perfil, permite_usuario, critico, obrigatorio, area_dona, fundamento, ativo, criado_em)
  SELECT x.chave, m.id, x.descricao, x.tipo, TRUE, TRUE, FALSE, FALSE, FALSE, FALSE, FALSE, 'patrimonio', 'Continuidade das opções do patrimônio trazidas da implantação', TRUE, UTC_TIMESTAMP(3)
  FROM (
    SELECT 'patrimonio.apuracao_por_centro_custo' AS chave, 'Apuração por centro de custo (sim/nao)' AS descricao, 'booleano' AS tipo
    UNION ALL SELECT 'patrimonio.integra_contabilidade' AS chave, 'Integra com a contabilidade (sim/nao)' AS descricao, 'booleano' AS tipo
    UNION ALL SELECT 'patrimonio.integra_custos' AS chave, 'Integra com os custos (sim/nao)' AS descricao, 'booleano' AS tipo
    UNION ALL SELECT 'patrimonio.depreciar' AS chave, 'Deprecia os bens (sim/nao)' AS descricao, 'booleano' AS tipo
    UNION ALL SELECT 'patrimonio.integra_financeiro' AS chave, 'Integra com o financeiro (sim/nao)' AS descricao, 'booleano' AS tipo
    UNION ALL SELECT 'patrimonio.aviso_seguro_revisao' AS chave, 'Avisa vencimento de seguro e revisão (sim/nao)' AS descricao, 'booleano' AS tipo
    UNION ALL SELECT 'patrimonio.tipo_depreciacao' AS chave, 'Tipo de depreciação (código da lista do hospital)' AS descricao, 'texto' AS tipo
    UNION ALL SELECT 'patrimonio.responsavel' AS chave, 'Responsável pelo patrimônio (código)' AS descricao, 'texto' AS tipo
    UNION ALL SELECT 'patrimonio.dias_aviso_revisao' AS chave, 'Dias de antecedência do aviso de revisão' AS descricao, 'inteiro' AS tipo
    UNION ALL SELECT 'patrimonio.dias_aviso_seguro' AS chave, 'Dias de antecedência do aviso de seguro' AS descricao, 'inteiro' AS tipo
    UNION ALL SELECT 'patrimonio.nome_responsavel' AS chave, 'Nome do responsável pelo patrimônio' AS descricao, 'texto' AS tipo
    UNION ALL SELECT 'patrimonio.dias_garantia' AS chave, 'Dias de garantia padrão' AS descricao, 'inteiro' AS tipo
    UNION ALL SELECT 'patrimonio.apurar_centro_custo_por' AS chave, 'Apurar centro de custo por (código)' AS descricao, 'texto' AS tipo
    UNION ALL SELECT 'patrimonio.forma_integracao' AS chave, 'Forma de integração (código)' AS descricao, 'texto' AS tipo
    UNION ALL SELECT 'patrimonio.coeficiente_depreciacao_acelerada' AS chave, 'Coeficiente de depreciação acelerada (código)' AS descricao, 'texto' AS tipo
    UNION ALL SELECT 'patrimonio.aplicar_coeficiente' AS chave, 'Aplicar coeficiente (código)' AS descricao, 'texto' AS tipo
    UNION ALL SELECT 'patrimonio.tipo_calculo_depreciacao' AS chave, 'Tipo de cálculo da depreciação (código)' AS descricao, 'texto' AS tipo
    UNION ALL SELECT 'patrimonio.considera_valor_residual' AS chave, 'Considera o valor residual (sim/nao)' AS descricao, 'booleano' AS tipo
  ) x JOIN modulo_sistema m ON m.codigo = 'patrimonio';
