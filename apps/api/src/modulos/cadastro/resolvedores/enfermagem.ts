// Resolvedores do acesso restrito: fatia enfermagem (C2-011). Formato e regras em ./tipos.ts.
// recursos: { 'tipo-do-recurso': 'SELECT paciente_id FROM tabela WHERE id = ?' }
// rotas: { rota: /^\/api\/<modulo>\/<caminho>\/:id(?:\/|$)/, param: 'id', recurso: 'tipo-do-recurso' }
// semPaciente: { rota: /^\/api\/<modulo>\/<caminho>\/:id(?:\/|$)/, motivo: 'catálogo de ... (sem dado de paciente)' }
// A auditoria e o fechamento da checagem podem ser de um atendimento (leva ao paciente) ou da unidade inteira
// (atendimento_id nulo: o SELECT não acha linha e não há paciente a conferir; a conferência por item fica no método).
import type { FatiaResolvedores } from './tipos.js';

export const fatia: FatiaResolvedores = {
  recursos: {
    'enf-auditoria-checagem':
      'SELECT a.paciente_id FROM auditoria_checagem x JOIN atendimento a ON a.id = x.atendimento_id WHERE x.id = ?',
    'enf-ocorrencia-risco': 'SELECT paciente_id FROM ocorrencia_risco_clinico WHERE id = ?',
    'enf-meta-cuidado': 'SELECT paciente_id FROM meta_cuidado_24h WHERE id = ?',
    'enf-contencao': 'SELECT paciente_id FROM contencao_paciente WHERE id = ?',
    'enf-horario-administracao':
      'SELECT a.paciente_id FROM horario_administracao h JOIN atendimento a ON a.id = h.atendimento_id WHERE h.id = ?',
    'enf-conflito-checagem': 'SELECT paciente_id FROM conflito_sincronizacao_checagem WHERE id = ?',
    'enf-sinal-vital':
      'SELECT a.paciente_id FROM afericao_valor v JOIN afericao a ON a.id = v.afericao_id WHERE v.id = ?',
    'enf-escore': 'SELECT paciente_id FROM aplicacao_escala WHERE id = ?',
    'enf-reavaliacao-escala': 'SELECT paciente_id FROM reavaliacao_escala WHERE id = ?',
    'enf-classificacao-paciente': 'SELECT paciente_id FROM classificacao_paciente WHERE id = ?',
    'enf-fechamento-checagem':
      'SELECT a.paciente_id FROM fechamento_horario_checagem f JOIN atendimento a ON a.id = f.atendimento_id WHERE f.id = ?',
    'enf-lesao': 'SELECT paciente_id FROM lesao_pele_paciente WHERE id = ?',
    'enf-lesao-avaliacao':
      'SELECT l.paciente_id FROM lesao_pele_avaliacao v JOIN lesao_pele_paciente l ON l.id = v.lesao_pele_paciente_id WHERE v.id = ?',
    'enf-inclusao-protocolo': 'SELECT paciente_id FROM inclusao_protocolo_paciente WHERE id = ?',
    'enf-etapa-protocolo-paciente':
      'SELECT p.paciente_id FROM inclusao_protocolo_etapa e JOIN inclusao_protocolo_paciente p ON p.id = e.inclusao_protocolo_paciente_id WHERE e.id = ?',
    'enf-trr': 'SELECT paciente_id FROM acionamento_resposta_rapida WHERE id = ?',
    'enf-trr-evento':
      'SELECT t.paciente_id FROM acionamento_resposta_rapida_evento e JOIN acionamento_resposta_rapida t ON t.id = e.acionamento_resposta_rapida_id WHERE e.id = ?',
    'enf-pcr': 'SELECT paciente_id FROM parada_cardiorrespiratoria_ficha WHERE id = ?',
  },
  rotas: [
    {
      rota: /^\/api\/enfermagem\/auditoria-checagem\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'enf-auditoria-checagem',
    },
    {
      rota: /^\/api\/enfermagem\/central-comando\/atendimentos\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'atendimento',
    },
    {
      rota: /^\/api\/enfermagem\/central-comando\/ocorrencias\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'enf-ocorrencia-risco',
    },
    {
      rota: /^\/api\/enfermagem\/central-comando\/metas\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'enf-meta-cuidado',
    },
    { rota: /^\/api\/enfermagem\/contencao\/:id(?:\/|$)/, param: 'id', recurso: 'enf-contencao' },
    { rota: /^\/api\/enfermagem\/horarios\/:id(?:\/|$)/, param: 'id', recurso: 'enf-horario-administracao' },
    { rota: /^\/api\/enfermagem\/conflitos\/:id(?:\/|$)/, param: 'id', recurso: 'enf-conflito-checagem' },
    { rota: /^\/api\/enfermagem\/sinais-vitais\/:id(?:\/|$)/, param: 'id', recurso: 'enf-sinal-vital' },
    { rota: /^\/api\/enfermagem\/escores\/:id(?:\/|$)/, param: 'id', recurso: 'enf-escore' },
    {
      rota: /^\/api\/enfermagem\/escores\/reavaliacoes\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'enf-reavaliacao-escala',
    },
    {
      rota: /^\/api\/enfermagem\/classificacao\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'enf-classificacao-paciente',
    },
    {
      rota: /^\/api\/enfermagem\/fechamento-checagem\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'enf-fechamento-checagem',
    },
    { rota: /^\/api\/enfermagem\/lesoes\/:id(?:\/|$)/, param: 'id', recurso: 'enf-lesao' },
    {
      rota: /^\/api\/enfermagem\/lesoes\/curativos\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'enf-lesao-avaliacao',
    },
    { rota: /^\/api\/enfermagem\/lesoes\/fotos\/:id(?:\/|$)/, param: 'id', recurso: 'enf-lesao-avaliacao' },
    {
      rota: /^\/api\/enfermagem\/protocolos-gerenciados\/inclusoes\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'enf-inclusao-protocolo',
    },
    {
      rota: /^\/api\/enfermagem\/protocolos-gerenciados\/etapas-paciente\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'enf-etapa-protocolo-paciente',
    },
    {
      rota: /^\/api\/enfermagem\/protocolos-internado\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'enf-inclusao-protocolo',
    },
    { rota: /^\/api\/enfermagem\/trr\/:id(?:\/|$)/, param: 'id', recurso: 'enf-trr' },
    { rota: /^\/api\/enfermagem\/trr\/eventos\/:id(?:\/|$)/, param: 'id', recurso: 'enf-trr-evento' },
    { rota: /^\/api\/enfermagem\/trr\/pcr\/:id(?:\/|$)/, param: 'id', recurso: 'enf-pcr' },
  ],
  semPaciente: [
    {
      rota: /^\/api\/enfermagem\/central-comando\/regras\/:id(?:\/|$)/,
      motivo: 'configuração da regra de risco clínico do estabelecimento (sem dado de paciente)',
    },
    {
      rota: /^\/api\/enfermagem\/central-comando\/alertas\/:id(?:\/|$)/,
      motivo: 'configuração do alerta de fluxo da unidade (sem dado de paciente)',
    },
    {
      rota: /^\/api\/enfermagem\/dispositivos\/:id(?:\/|$)/,
      motivo: 'cadastro do aparelho de beira de leito da unidade (sem dado de paciente)',
    },
    {
      rota: /^\/api\/enfermagem\/protocolos-gerenciados\/:id(?:\/|$)/,
      motivo:
        'catálogo do protocolo gerenciado: definição, critérios, fórmula, etapas e modelo (sem dado de paciente)',
    },
    {
      rota: /^\/api\/enfermagem\/protocolos-gerenciados\/criterios\/:id(?:\/|$)/,
      motivo: 'catálogo de critério do protocolo gerenciado (sem dado de paciente)',
    },
    {
      rota: /^\/api\/enfermagem\/protocolos-gerenciados\/etapas\/:id(?:\/|$)/,
      motivo: 'catálogo de etapa do protocolo gerenciado (sem dado de paciente)',
    },
    {
      rota: /^\/api\/enfermagem\/limites-sinais\/:id(?:\/|$)/,
      motivo: 'configuração do limite de parâmetro vital por setor (sem dado de paciente)',
    },
    { rota: /^\/api\/enfermagem\/plantao\/:id(?:\/|$)/, motivo: 'lote: conferência por item no método' },
    {
      rota: /^\/api\/enfermagem\/balanco\/unidades\/:unidade(?:\/|$)/,
      motivo: 'lote: conferência por item no método',
    },
    {
      rota: /^\/api\/enfermagem\/sae\/unidades\/:unidade(?:\/|$)/,
      motivo: 'lote: conferência por item no método',
    },
    {
      rota: /^\/api\/enfermagem\/vacinas\/unidades\/:unidade(?:\/|$)/,
      motivo: 'lote: conferência por item no método',
    },
  ],
};
