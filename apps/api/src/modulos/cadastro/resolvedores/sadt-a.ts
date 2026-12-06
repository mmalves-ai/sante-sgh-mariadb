// Resolvedores do acesso restrito: fatia sadt-a (C2-011). Formato e regras em ./tipos.ts.
// Hemoterapia (requisição, item prescrito, ato, reação), laudos especializados, pedido, amostra, recoleta, resultado e
// aviso crítico levam ao paciente; catálogo, de-para, posto e autocadastro não têm paciente; remessa, pendências do
// laboratório de apoio e mensagens/pedidos/resultados da interface de equipamento são lote (vários pacientes).
import type { FatiaResolvedores } from './tipos.js';

export const fatia: FatiaResolvedores = {
  // 'requisicao-transfusao' e 'exame-item' são declarados na fatia sadt-b (o mesmo SQL) e reusados aqui.
  recursos: {
    // O item da prescrição de hemocomponente (a hemoterapia a atender): o paciente está na prescrição.
    'item-hemoterapia':
      'SELECT p.paciente_id FROM prescricao_item pi JOIN prescricao p ON p.id = pi.prescricao_id WHERE pi.id = ?',
    'ato-transfusional': 'SELECT paciente_id FROM ato_transfusional WHERE id = ?',
    'reacao-transfusional': 'SELECT paciente_id FROM reacao_transfusional WHERE id = ?',
    'laudo-mama': 'SELECT paciente_id FROM laudo_mama WHERE id = ?',
    'laudo-anatomopatologico': 'SELECT paciente_id FROM laudo_anatomopatologico WHERE id = ?',
    'descricao-cirurgica':
      'SELECT ac.paciente_id FROM descricao_cirurgica dc JOIN ato_cirurgico ac ON ac.id = dc.ato_cirurgico_id WHERE dc.id = ?',
    'amostra-biologica':
      'SELECT r.paciente_id FROM amostra_biologica am JOIN requisicao_exame r ON r.id = am.requisicao_exame_id WHERE am.id = ?',
    'nova-coleta': 'SELECT paciente_id FROM nova_coleta WHERE id = ?',
    'aviso-valor-critico': 'SELECT paciente_id FROM aviso_valor_critico WHERE id = ?',
  },
  rotas: [
    { rota: /^\/api\/sadt\/transfusao\/itens\/:item(?:\/|$)/, param: 'item', recurso: 'item-hemoterapia' },
    {
      rota: /^\/api\/sadt\/transfusao\/requisicoes\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'requisicao-transfusao',
    },
    { rota: /^\/api\/sadt\/transfusao\/atos\/:id(?:\/|$)/, param: 'id', recurso: 'ato-transfusional' },
    { rota: /^\/api\/sadt\/transfusao\/reacoes\/:id(?:\/|$)/, param: 'id', recurso: 'reacao-transfusional' },
    {
      rota: /^\/api\/sadt\/laudos-especializados\/(?:mama|anatomopatologico)\/itens\/:item(?:\/|$)/,
      param: 'item',
      recurso: 'exame-item',
    },
    {
      rota: /^\/api\/sadt\/laudos-especializados\/mama\/laudos\/:laudo(?:\/|$)/,
      param: 'laudo',
      recurso: 'laudo-mama',
    },
    {
      rota: /^\/api\/sadt\/laudos-especializados\/anatomopatologico\/laudos\/:laudo(?:\/|$)/,
      param: 'laudo',
      recurso: 'laudo-anatomopatologico',
    },
    {
      rota: /^\/api\/sadt\/laudos-especializados\/pecas-enviadas\/:descricao(?:\/|$)/,
      param: 'descricao',
      recurso: 'descricao-cirurgica',
    },
    { rota: /^\/api\/sadt\/pedidos\/atendimentos\/:id(?:\/|$)/, param: 'id', recurso: 'atendimento' },
    { rota: /^\/api\/sadt\/itens\/:id(?:\/|$)/, param: 'id', recurso: 'exame-item' },
    { rota: /^\/api\/sadt\/amostras\/:id(?:\/|$)/, param: 'id', recurso: 'amostra-biologica' },
    { rota: /^\/api\/sadt\/recoletas\/:id(?:\/|$)/, param: 'id', recurso: 'nova-coleta' },
    { rota: /^\/api\/sadt\/exames\/:id(?:\/|$)/, param: 'id', recurso: 'exame-item' },
    { rota: /^\/api\/sadt\/atendimentos\/:id(?:\/|$)/, param: 'id', recurso: 'atendimento' },
    // O protocolo do portal é do atendimento (a porta lê o paciente do atendimento pelo :reg).
    { rota: /^\/api\/sadt\/requisicoes\/:reg(?:\/|$)/, param: 'reg', recurso: 'atendimento' },
    { rota: /^\/api\/sadt\/resultados\/:id(?:\/|$)/, param: 'id', recurso: 'exame-item' },
    { rota: /^\/api\/sadt\/criticos\/:id(?:\/|$)/, param: 'id', recurso: 'aviso-valor-critico' },
  ],
  semPaciente: [
    { rota: /^\/api\/sadt\/apoio\/remessas\/:id(?:\/|$)/, motivo: 'lote: conferência por item no método' },
    {
      rota: /^\/api\/sadt\/apoio\/:laboratorio\/pendentes(?:\/|$)/,
      motivo: 'lote: conferência por item no método',
    },
    {
      rota: /^\/api\/sadt\/apoio\/:laboratorio\/de-para(?:\/|$)/,
      motivo: 'de-para de exames do laboratório de apoio',
    },
    {
      rota: /^\/api\/api\/sadt\/catalogo\/exames\/:id(?:\/|$)/,
      motivo: 'catálogo de exames (sem dado de paciente)',
    },
    {
      rota: /^\/api\/api\/sadt\/catalogo\/analitos\/:id(?:\/|$)/,
      motivo: 'catálogo de analitos (sem dado de paciente)',
    },
    {
      rota: /^\/api\/api\/sadt\/catalogo\/analitos-exame\/:id(?:\/|$)/,
      motivo: 'faixas e fórmulas do analito no catálogo (sem dado de paciente)',
    },
    {
      rota: /^\/api\/sadt\/interfaces-equipamento\/:id\/de-para(?:\/|$)/,
      motivo: 'de-para da interface de equipamento (configuração)',
    },
    {
      rota: /^\/api\/sadt\/interfaces-equipamento\/:id\/(?:mensagens|pedidos|resultados)(?:\/|$)/,
      motivo: 'lote: conferência por item no método',
    },
    {
      rota: /^\/api\/sadt\/postos-coleta\/:id(?:\/|$)/,
      motivo: 'cadastro do posto de coleta (sem dado de paciente)',
    },
    {
      rota: /^\/api\/sadt\/amostras\/codigo\/:codigo(?:\/|$)/,
      motivo:
        'por código, não id: o método declara o paciente da amostra no sghAlvo antes de a resposta sair',
    },
    {
      rota: /^\/api\/sadt\/laudos\/codigo\/:codigo(?:\/|$)/,
      motivo: 'autenticação do laudo pelo código: devolve só número, emissão, estabelecimento e quantidade',
    },
    {
      rota: /^\/api\/sadt\/solicitantes\/autocadastro\/:id(?:\/|$)/,
      motivo: 'autocadastro de médico solicitante externo (sem dado de paciente)',
    },
  ],
};
