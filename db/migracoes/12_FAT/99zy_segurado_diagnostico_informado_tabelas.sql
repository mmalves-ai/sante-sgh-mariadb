-- Conciliação com vários escritores (rodada conciliacao-escritores, ESC-A, 08/12/2026): o diagnóstico informado ao
-- órgão no formulário do servidor é dado do formulário (conta_hospitalar_segurado), não a observação da conta. Antes a
-- carga o gravava por cima de conta_hospitalar.observacao, que tem outro dono (a observação da própria conta): 8.592
-- observações apagadas pelo diagnóstico vazio no ensaio (13.850 de 13.851 formulários sem diagnóstico). Coluna própria,
-- um dono por coluna. Idempotente e válida em qualquer ordem (ADD COLUMN IF NOT EXISTS).
ALTER TABLE conta_hospitalar_segurado
  ADD COLUMN IF NOT EXISTS diagnostico_informado TEXT NULL COMMENT 'Diagnóstico informado ao órgão no formulário do servidor' AFTER numero_ordem;
