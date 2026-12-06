// Resolvedores do acesso restrito: fatia sadt-b (C2-011). Formato e regras em ./tipos.ts.
// recursos: { 'tipo-do-recurso': 'SELECT paciente_id FROM tabela WHERE id = ?' }
// rotas: { rota: /^\/api\/<modulo>\/<caminho>\/:id(?:\/|$)/, param: 'id', recurso: 'tipo-do-recurso' }
// semPaciente: { rota: /^\/api\/<modulo>\/<caminho>\/:id(?:\/|$)/, motivo: 'catálogo de ... (sem dado de paciente)' }
import type { FatiaResolvedores } from './tipos.js';

export const fatia: FatiaResolvedores = {
  recursos: {
    'requisicao-transfusao': 'SELECT paciente_id FROM requisicao_transfusao WHERE id = ?',
    // A bolsa em estoque não é de paciente (null: a rota segue). Leva ao paciente: a reserva (zerada ao concluir a
    // transfusão), o ato transfusional da bolsa (depois de transfundida) e a doação autóloga (o próprio doador).
    'bolsa-hemocomponente':
      "SELECT COALESCE(r.paciente_id, t.paciente_id, d.paciente_id) AS paciente_id FROM bolsa_hemocomponente b LEFT JOIN requisicao_transfusao r ON r.id = b.reservada_requisicao_transfusao_id LEFT JOIN ato_transfusional t ON t.bolsa_hemocomponente_id = b.id AND t.excluido_em IS NULL LEFT JOIN doacao_sangue d ON d.id = b.doacao_sangue_id AND d.tipo_doacao = 'autologa' WHERE b.id = ?",
    // O teste do receptor guarda o paciente; o feito só pela requisição leva ao paciente dela.
    'teste-imuno-hematologico':
      'SELECT COALESCE(t.paciente_id, r.paciente_id) AS paciente_id FROM teste_imuno_hematologico t LEFT JOIN requisicao_transfusao r ON r.id = t.requisicao_transfusao_id WHERE t.id = ?',
    'busca-ativa-resultado': 'SELECT paciente_id FROM busca_ativa_resultado WHERE id = ?',
    'exame-item':
      'SELECT r.paciente_id FROM exame_item ei JOIN requisicao_exame r ON r.id = ei.requisicao_exame_id WHERE ei.id = ?',
    'entrega-resultado': 'SELECT paciente_id FROM entrega_resultado WHERE id = ?',
    'registro-hemodinamica': 'SELECT paciente_id FROM registro_hemodinamica WHERE id = ?',
    'resultado-exame': 'SELECT paciente_id FROM resultado_exame WHERE id = ?',
    'isolado-microbiano':
      'SELECT re.paciente_id FROM isolado_microbiano im JOIN resultado_cultura rc ON rc.id = im.resultado_cultura_id JOIN resultado_exame re ON re.id = rc.resultado_exame_id WHERE im.id = ?',
    'orcamento-particular': 'SELECT paciente_id FROM orcamento_particular WHERE id = ?',
    'item-lista-trabalho-imagem':
      'SELECT r.paciente_id FROM item_lista_trabalho_imagem i JOIN exame_item ei ON ei.id = i.exame_item_id JOIN requisicao_exame r ON r.id = ei.requisicao_exame_id WHERE i.id = ?',
    'guarda-amostra':
      'SELECT r.paciente_id FROM guarda_amostra g JOIN amostra_biologica a ON a.id = g.amostra_biologica_id JOIN requisicao_exame r ON r.id = a.requisicao_exame_id WHERE g.id = ?',
  },
  rotas: [
    {
      rota: /^\/api\/sadt\/agencia\/requisicoes\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'requisicao-transfusao',
    },
    { rota: /^\/api\/sadt\/agencia\/bolsas\/:id(?:\/|$)/, param: 'id', recurso: 'bolsa-hemocomponente' },
    { rota: /^\/api\/sadt\/agencia\/imuno\/:id(?:\/|$)/, param: 'id', recurso: 'teste-imuno-hematologico' },
    { rota: /^\/api\/api\/sadt\/busca-ativa\/:id(?:\/|$)/, param: 'id', recurso: 'busca-ativa-resultado' },
    {
      rota: /^\/api\/api\/sadt\/consumo-padrao\/exames\/:item(?:\/|$)/,
      param: 'item',
      recurso: 'exame-item',
    },
    { rota: /^\/api\/sadt\/entregas\/protocolo\/:id(?:\/|$)/, param: 'id', recurso: 'entrega-resultado' },
    { rota: /^\/api\/sadt\/hemodinamica\/itens\/:item(?:\/|$)/, param: 'item', recurso: 'exame-item' },
    {
      rota: /^\/api\/sadt\/hemodinamica\/registros\/:registro(?:\/|$)/,
      param: 'registro',
      recurso: 'registro-hemodinamica',
    },
    { rota: /^\/api\/sadt\/laudos\/redacao\/:item(?:\/|$)/, param: 'item', recurso: 'exame-item' },
    {
      rota: /^\/api\/sadt\/microbiologia\/culturas\/:resultado(?:\/|$)/,
      param: 'resultado',
      recurso: 'resultado-exame',
    },
    { rota: /^\/api\/sadt\/microbiologia\/exames\/:item(?:\/|$)/, param: 'item', recurso: 'exame-item' },
    {
      rota: /^\/api\/sadt\/microbiologia\/isolados\/:isolado(?:\/|$)/,
      param: 'isolado',
      recurso: 'isolado-microbiano',
    },
    { rota: /^\/api\/sadt\/orcamentos-exames\/:id(?:\/|$)/, param: 'id', recurso: 'orcamento-particular' },
    {
      rota: /^\/api\/sadt\/imagem\/worklist\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'item-lista-trabalho-imagem',
    },
    { rota: /^\/api\/sadt\/exames-pedidos\/:exame(?:\/|$)/, param: 'exame', recurso: 'exame-item' },
    { rota: /^\/api\/sadt\/soroteca\/guardas\/:id(?:\/|$)/, param: 'id', recurso: 'guarda-amostra' },
  ],
  semPaciente: [
    {
      rota: /^\/api\/sadt\/autoliberacao\/:tipo\/:id\/desativar(?:\/|$)/,
      motivo: 'cadastro das regras de autoliberação de resultado (sem dado de paciente)',
    },
    {
      rota: /^\/api\/api\/sadt\/catalogo\/grupos-resposta\/:id(?:\/|$)/,
      motivo: 'catálogo de grupos de resposta do exame (sem dado de paciente)',
    },
    {
      rota: /^\/api\/sadt\/entregas\/:tipo\/:id\/desativar(?:\/|$)/,
      motivo: 'cadastro de forma e local de entrega de resultado (sem dado de paciente)',
    },
    {
      rota: /^\/api\/sadt\/escalas-execucao\/:id(?:\/|$)/,
      motivo: 'configuração da escala de execução de exames (sem dado de paciente)',
    },
    {
      rota: /^\/api\/api\/sadt\/catalogo\/laudo-estruturado\/grandezas\/:id(?:\/|$)/,
      motivo: 'catálogo das grandezas do laudo estruturado (sem dado de paciente)',
    },
    {
      rota: /^\/api\/sadt\/limites\/:tipo\/:id\/desativar(?:\/|$)/,
      motivo: 'cadastro dos limites de exame (sem dado de paciente)',
    },
    {
      rota: /^\/api\/sadt\/microbiologia\/paineis\/:painel(?:\/|$)/,
      motivo: 'catálogo dos painéis de antibiograma (sem dado de paciente)',
    },
    {
      rota: /^\/api\/sadt\/microbiologia\/pontos-corte\/:ponto(?:\/|$)/,
      motivo: 'catálogo dos pontos de corte do antibiograma (sem dado de paciente)',
    },
    {
      rota: /^\/api\/sadt\/soroteca\/:tipo\/:id\/desativar(?:\/|$)/,
      motivo: 'cadastro da soroteca: equipamento, suporte e motivo (sem dado de paciente)',
    },
    {
      rota: /^\/api\/sadt\/imagem\/status\/:hospital(?:\/|$)/,
      motivo: 'lote: conferência por item no método (entrada do PACS pelo estabelecimento, não por paciente)',
    },
    {
      rota: /^\/api\/sadt\/soroteca\/amostras\/:codigo(?:\/|$)/,
      motivo:
        'lote: conferência por item no método (amostra pelo código de barras, não pelo id; sem resolvedor por id)',
    },
  ],
};
