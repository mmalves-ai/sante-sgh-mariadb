-- Recusas da cauda (rodada L, L6, decisão L6-1): catálogos-base da internação que o cliente criado tinha vazios
-- (0 linhas no ensaio 8), sem os quais a internação migrada (9.160), a troca de dado da internação (445) e a troca de
-- leito (7.099) eram recusadas. Espelha db/sementes/07_internacao.json para o cliente que já existe (a semente em
-- JSON só entra no "criar novo cliente"), como a 99zk. Nada é presumido:
--   - modalidade de internação = tipo de internação da TISS (1 clínica, 2 cirúrgica, 3 obstétrica, 4 pediátrica,
--     5 psiquiátrica), achada pelo código TISS que a clínica da internação traz da origem;
--   - tipo de troca = o dado trocado, um por valor do CHECK que a origem usa (cada tabela de troca da origem é de um
--     dado só: clínica, convênio, especialidade, médico responsável);
--   - motivo de troca de leito 'migracao' INATIVO: o neutro "não informado na origem" (decisão 47), que nunca é
--     oferecido para a troca nova (a operação só lista os ativos).
-- Idempotente e válida em qualquer ordem (ADR 0002): só inclui o código que falta; o que o cliente já tem (editado ou
-- inativado) fica como está.
INSERT INTO modalidade_internacao (codigo, descricao, codigo_tiss, classificacao, criado_em)
  SELECT 'clinica', 'Clínica', '1', 'clinica', UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM modalidade_internacao WHERE codigo = 'clinica');
INSERT INTO modalidade_internacao (codigo, descricao, codigo_tiss, classificacao, criado_em)
  SELECT 'cirurgica', 'Cirúrgica', '2', 'cirurgica', UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM modalidade_internacao WHERE codigo = 'cirurgica');
INSERT INTO modalidade_internacao (codigo, descricao, codigo_tiss, classificacao, criado_em)
  SELECT 'obstetrica', 'Obstétrica', '3', 'obstetrica', UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM modalidade_internacao WHERE codigo = 'obstetrica');
INSERT INTO modalidade_internacao (codigo, descricao, codigo_tiss, classificacao, criado_em)
  SELECT 'pediatrica', 'Pediátrica', '4', 'pediatrica', UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM modalidade_internacao WHERE codigo = 'pediatrica');
INSERT INTO modalidade_internacao (codigo, descricao, codigo_tiss, classificacao, criado_em)
  SELECT 'psiquiatrica', 'Psiquiátrica', '5', 'psiquiatrica', UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM modalidade_internacao WHERE codigo = 'psiquiatrica');
INSERT INTO tipo_troca_internacao (codigo, descricao, dado_trocado, criado_em)
  SELECT 'clinica', 'Troca de clínica', 'clinica', UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tipo_troca_internacao WHERE codigo = 'clinica');
INSERT INTO tipo_troca_internacao (codigo, descricao, dado_trocado, criado_em)
  SELECT 'fonte_pagadora', 'Troca de fonte pagadora', 'fonte_pagadora', UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tipo_troca_internacao WHERE codigo = 'fonte_pagadora');
INSERT INTO tipo_troca_internacao (codigo, descricao, dado_trocado, criado_em)
  SELECT 'especialidade', 'Troca de especialidade', 'especialidade', UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tipo_troca_internacao WHERE codigo = 'especialidade');
INSERT INTO tipo_troca_internacao (codigo, descricao, dado_trocado, criado_em)
  SELECT 'profissional_responsavel', 'Troca de médico responsável', 'profissional_responsavel', UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tipo_troca_internacao WHERE codigo = 'profissional_responsavel');
INSERT INTO motivo_troca_leito (codigo, descricao, ativo, criado_em)
  SELECT 'migracao', 'Não informado na origem (migração)', FALSE, UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM motivo_troca_leito WHERE codigo = 'migracao');
