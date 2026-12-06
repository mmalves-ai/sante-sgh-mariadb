// Resolvedores do acesso restrito: fatia cirurgia (C2-011). Formato e regras em ./tipos.ts.
// recursos: { 'tipo-do-recurso': 'SELECT paciente_id FROM tabela WHERE id = ?' }
// rotas: { rota: /^\/api\/<modulo>\/<caminho>\/:id(?:\/|$)/, param: 'id', recurso: 'tipo-do-recurso' }
// semPaciente: { rota: /^\/api\/<modulo>\/<caminho>\/:id(?:\/|$)/, motivo: 'catálogo de ... (sem dado de paciente)' }
//
// Caminhos do paciente (db/migracoes/08_CC): a solicitação e o movimento de material estéril levam o paciente pelo
// agendamento cirúrgico (o atendimento deles é sempre copiado do agendamento: cme-propria e cme-movimento-propria); o
// recebimento de material de terceiro guarda o próprio paciente_id (o do agendamento quando não informado). Sem
// agendamento (reposição de setor, expurgo, teste de equipamento) a linha não tem paciente.
import type { FatiaResolvedores } from './tipos.js';

export const fatia: FatiaResolvedores = {
  recursos: {
    'solicitacao-material-esteril':
      'SELECT a.paciente_id FROM solicitacao_material_esteril s JOIN agendamento_cirurgico a ON a.id = s.agendamento_cirurgico_id WHERE s.id = ?',
    'movimento-material-esteril':
      'SELECT a.paciente_id FROM movimento_material_esteril m JOIN agendamento_cirurgico a ON a.id = m.agendamento_cirurgico_id WHERE m.id = ?',
    'recebimento-material-terceiro': 'SELECT paciente_id FROM recebimento_material_terceiro WHERE id = ?',
  },
  rotas: [
    // estado da solicitação cirúrgica = o próprio agendamento_cirurgico (TABELA_ESTADO no controller)
    { rota: /^\/api\/cirurgia\/estados\/:id(?:\/|$)/, param: 'id', recurso: 'agendamento-cirurgico' },
    // 'descricao-cirurgica' é declarado em sadt-a (mesmo SQL pelo ato_cirurgico)
    // cirurgia realizada = ato_cirurgico (porta.realizada; TABELA_LIGACAO)
    { rota: /^\/api\/cirurgia\/realizadas\/:id(?:\/|$)/, param: 'id', recurso: 'ato-cirurgico' },
    {
      rota: /^\/api\/cirurgia\/cme\/cirurgias\/:agendamento(?:\/|$)/,
      param: 'agendamento',
      recurso: 'agendamento-cirurgico',
    },
    { rota: /^\/api\/cirurgia\/descricoes\/:id(?:\/|$)/, param: 'id', recurso: 'descricao-cirurgica' },
    {
      rota: /^\/api\/cirurgia\/cme\/fluxo\/solicitacoes\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'solicitacao-material-esteril',
    },
    {
      rota: /^\/api\/cirurgia\/cme\/fluxo\/movimentos\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'movimento-material-esteril',
    },
    {
      rota: /^\/api\/cirurgia\/cme\/terceiros\/recebimentos\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'recebimento-material-terceiro',
    },
  ],
  semPaciente: [
    {
      rota: /^\/api\/cirurgia\/cartoes-preferencia\/:id(?:\/|$)/,
      motivo: 'cartão de preferência do cirurgião (cadastro, sem paciente)',
    },
    {
      rota: /^\/api\/cirurgia\/salas\/:sala(?:\/|$)/,
      motivo: 'sala cirúrgica: usuários e grade (configuração, sem paciente)',
    },
    {
      rota: /^\/api\/cirurgia\/grade-sala\/:faixa(?:\/|$)/,
      motivo: 'faixa da grade da sala (configuração, sem paciente)',
    },
    {
      rota: /^\/api\/cirurgia\/cme\/cadastro\/caixas\/:id(?:\/|$)/,
      motivo: 'caixa de instrumental da CME (cadastro, sem paciente)',
    },
    {
      rota: /^\/api\/cirurgia\/cme\/cadastro\/produtos\/:id(?:\/|$)/,
      motivo: 'produto reprocessável da CME (cadastro, sem paciente)',
    },
    {
      rota: /^\/api\/cirurgia\/cme\/cadastro\/:alvo\/:id\/foto$/,
      motivo: 'foto da caixa ou da peça da CME (cadastro, sem paciente)',
    },
    {
      rota: /^\/api\/cirurgia\/documentos-exigidos\/tipos\/:tipo(?:\/|$)/,
      motivo: 'tipo de documento pré-operatório (configuração, sem paciente)',
    },
    {
      rota: /^\/api\/cirurgia\/documentos-exigidos\/regras\/:regra(?:\/|$)/,
      motivo: 'regra de documento exigido (configuração, sem paciente)',
    },
    {
      rota: /^\/api\/cirurgia\/gasto-sala\/lista\/:id(?:\/|$)/,
      motivo: 'linha da lista padrão de gasto de sala (catálogo, sem paciente)',
    },
    {
      rota: /^\/api\/cirurgia\/mutiroes\/justificativas\/:item(?:\/|$)/,
      motivo: 'justificativa de mutirão (catálogo, sem paciente)',
    },
    {
      rota: /^\/api\/cirurgia\/procedimentos-cirurgicos\/:id(?:\/|$)/,
      motivo: 'procedimento cirúrgico (catálogo, sem paciente)',
    },
    {
      rota: /^\/api\/cirurgia\/profilaxia\/protocolos\/:protocolo(?:\/|$)/,
      motivo: 'protocolo de profilaxia (catálogo, sem paciente)',
    },
    {
      rota: /^\/api\/cirurgia\/textos-padrao\/:id(?:\/|$)/,
      motivo: 'texto padrão da cirurgia (catálogo; a prévia só lê os valores do corpo)',
    },
    // Registros de vários pacientes ou sem paciente até o uso: o paciente de cada item vem do corpo ou do item.
    { rota: /^\/api\/cirurgia\/cme\/ciclos\/:id(?:\/|$)/, motivo: 'lote: conferência por item no método' },
    { rota: /^\/api\/cirurgia\/cme\/rejeicoes\/:id(?:\/|$)/, motivo: 'lote: conferência por item no método' },
    { rota: /^\/api\/cirurgia\/cme\/pacotes\/:id(?:\/|$)/, motivo: 'lote: conferência por item no método' },
    { rota: /^\/api\/cirurgia\/mutiroes\/:projeto(?:\/|$)/, motivo: 'lote: conferência por item no método' },
  ],
};
