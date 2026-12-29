-- Conta do paciente (revisão das telas): o tipo de pendência do próprio sistema, de código "outra", existe sempre. A semente
-- anterior só o cria quando a categoria está vazia, e no cliente que já recebeu a carga os tipos do hospital ocupam a
-- categoria: a pendência do sistema ficaria sem tipo próprio.
-- Só para frente e idempotente: o tipo que já existe fica como está, inclusive inativo.
INSERT IGNORE INTO tipo_pendencia_conta (codigo, descricao, categoria, controle, criado_em)
SELECT 'outra', 'Outra pendência', 'outra', 'alerta', UTC_TIMESTAMP(3) FROM DUAL
 WHERE NOT EXISTS (SELECT 1 FROM tipo_pendencia_conta t WHERE t.codigo = 'outra');
