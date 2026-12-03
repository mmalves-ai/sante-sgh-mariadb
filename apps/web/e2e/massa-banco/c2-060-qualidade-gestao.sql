-- Massa SINTÉTICA do E2E com banco (tools/obra/e2e-vm.sh --banco; aplicada pelo tools/obra/e2e_banco.py no cliente
-- descartável, depois das contas sintéticas). C2-060 (gestão da qualidade): o cliente novo nasce com a funcionalidade
-- qualidade.gestao desligada (POL-3) e toda gravação da gestão respondia 403 recurso-desligado. Aqui, como na sessão
-- sintética (configuracao-fonte.ts, M48_E5_CHAVES), a chave do recurso fica ligada no estabelecimento inteiro de cada
-- estabelecimento sintético e o pré-requisito de aprovação do escritório da qualidade fica dispensado. Idempotente;
-- nada de dado real. Em produção a liberação é do administrador, pela tela Funcionalidades por estabelecimento.
INSERT INTO liberacao_chave (estabelecimento_id, tipo, chave, escopo, valor, ligada, criado_em)
  SELECT e.id, 'recurso', 'qualidade.gestao', 'hospital', '*', TRUE, UTC_TIMESTAMP(3) FROM estabelecimento e
   WHERE NOT EXISTS (SELECT 1 FROM liberacao_chave c
                      WHERE c.estabelecimento_id = e.id AND c.chave = 'qualidade.gestao'
                        AND c.escopo = 'hospital' AND c.valor = '*');
INSERT INTO recurso_prerequisito (estabelecimento_id, recurso, tipo, situacao, evidencia, criado_em)
  SELECT e.id, 'qualidade.gestao', 'aprovacao', 'dispensado',
         'E2E com banco descartável (sintético, sem dado real)', UTC_TIMESTAMP(3) FROM estabelecimento e
   WHERE NOT EXISTS (SELECT 1 FROM recurso_prerequisito p
                      WHERE p.estabelecimento_id = e.id AND p.recurso = 'qualidade.gestao' AND p.tipo = 'aprovacao');
