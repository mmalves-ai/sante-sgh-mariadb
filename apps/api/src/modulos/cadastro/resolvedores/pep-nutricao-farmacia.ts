// Resolvedores do acesso restrito: fatia pep-nutricao-farmacia (C2-011). Formato e regras em ./tipos.ts.
// recursos: { 'tipo-do-recurso': 'SELECT paciente_id FROM tabela WHERE id = ?' }
// rotas: { rota: /^\/api\/<modulo>\/<caminho>\/:id(?:\/|$)/, param: 'id', recurso: 'tipo-do-recurso' }
// semPaciente: { rota: /^\/api\/<modulo>\/<caminho>\/:id(?:\/|$)/, motivo: 'catálogo de ... (sem dado de paciente)' }
import type { FatiaResolvedores } from './tipos.js';

export const fatia: FatiaResolvedores = {
  recursos: {
    'pep-reserva-leito': 'SELECT paciente_id FROM reserva_leito WHERE id = ?',
    'pep-anotacao-administrativa': 'SELECT paciente_id FROM anotacao_administrativa_caso WHERE id = ?',
    'pep-solicitacao-copia': 'SELECT paciente_id FROM solicitacao_copia_prontuario WHERE id = ?',
    'pep-interconsulta': 'SELECT paciente_id FROM interconsulta WHERE id = ?',
    'pep-documento-prontuario': 'SELECT paciente_id FROM documento_prontuario WHERE id = ?',
    'pep-supervisao':
      'SELECT r.paciente_id FROM registro_assistencial_supervisao s JOIN registro_assistencial r ON r.id = s.registro_assistencial_id WHERE s.id = ?',
    'pep-registro-assistencial': 'SELECT paciente_id FROM registro_assistencial WHERE id = ?',
    'pep-membro-equipe':
      'SELECT e.paciente_id FROM equipe_assistencial_membro m JOIN equipe_assistencial_paciente e ON e.id = m.equipe_assistencial_paciente_id WHERE m.id = ?',
    // O próprio paciente pelo id da rota: toda marca de acesso restrito tem a linha; sem marca, nada a conferir.
    'pep-paciente-marcado':
      'SELECT m.paciente_id FROM paciente p JOIN paciente_acesso_restrito m ON m.paciente_id = p.id WHERE p.id = ?',
    'pep-triagem-pesquisa': 'SELECT paciente_id FROM triagem_elegibilidade_pesquisa WHERE id = ?',
    'pep-participante-pesquisa': 'SELECT paciente_id FROM participante_pesquisa WHERE id = ?',
    'pep-rascunho': 'SELECT paciente_id FROM registro_assistencial_rascunho WHERE id = ?',
    'pep-indice-uti': 'SELECT paciente_id FROM indice_gravidade_uti WHERE id = ?',
    'farm-dose-dispensada':
      'SELECT d.paciente_id FROM dose_dispensada dd JOIN dispensacao_item di ON di.id = dd.dispensacao_item_id JOIN dispensacao d ON d.id = di.dispensacao_id WHERE dd.id = ?',
    'farm-item-prescricao':
      'SELECT p.paciente_id FROM prescricao_item pi JOIN prescricao p ON p.id = pi.prescricao_id WHERE pi.id = ?',
    'farm-intervencao':
      'SELECT a.paciente_id FROM intervencao_farmaceutica iv JOIN avaliacao_farmaceutica a ON a.id = iv.avaliacao_farmaceutica_id WHERE iv.id = ?',
    'nutri-escolha-cardapio':
      'SELECT a.paciente_id FROM escolha_cardapio_paciente e JOIN atendimento a ON a.id = e.atendimento_id WHERE e.id = ?',
    'nutri-refeicao-acompanhante':
      'SELECT a.paciente_id FROM refeicao_acompanhante r JOIN atendimento a ON a.id = r.atendimento_id WHERE r.id = ?',
    'nutri-plano-acompanhante':
      'SELECT i.paciente_id FROM plano_refeicao_acompanhante p JOIN internacao i ON i.id = p.internacao_id WHERE p.id = ?',
    'nutri-triagem': 'SELECT paciente_id FROM triagem_nutricional WHERE id = ?',
    'nutri-acompanhamento-terapia':
      'SELECT t.paciente_id FROM acompanhamento_terapia_nutricional a JOIN terapia_nutricional t ON t.id = a.terapia_nutricional_id WHERE a.id = ?',
    'nutri-terapia': 'SELECT paciente_id FROM terapia_nutricional WHERE id = ?',
    'nutri-ocorrencia-refeicao': 'SELECT paciente_id FROM ocorrencia_entrega_refeicao WHERE id = ?',
  },
  rotas: [
    // PEP
    {
      rota: /^\/api\/pep\/anotacoes-administrativas\/reserva\/:reserva(?:\/|$)/,
      param: 'reserva',
      recurso: 'pep-reserva-leito',
    },
    {
      rota: /^\/api\/pep\/anotacoes-administrativas\/:anotacao(?:\/|$)/,
      param: 'anotacao',
      recurso: 'pep-anotacao-administrativa',
    },
    {
      rota: /^\/api\/pep\/copias-prontuario\/:pedido(?:\/|$)/,
      param: 'pedido',
      recurso: 'pep-solicitacao-copia',
    },
    { rota: /^\/api\/pep\/interconsultas\/:id(?:\/|$)/, param: 'id', recurso: 'pep-interconsulta' },
    { rota: /^\/api\/pep\/assinaturas\/:id(?:\/|$)/, param: 'id', recurso: 'pep-documento-prontuario' },
    { rota: /^\/api\/pep\/supervisao\/:id(?:\/|$)/, param: 'id', recurso: 'pep-supervisao' },
    {
      rota: /^\/api\/pep\/supervisao\/registro\/:registro(?:\/|$)/,
      param: 'registro',
      recurso: 'pep-registro-assistencial',
    },
    { rota: /^\/api\/pep\/equipe\/membro\/:membro(?:\/|$)/, param: 'membro', recurso: 'pep-membro-equipe' },
    { rota: /^\/api\/pep\/pesquisa\/pacientes\/:id(?:\/|$)/, param: 'id', recurso: 'pep-paciente-marcado' },
    {
      rota: /^\/api\/pep\/prontuario-restrito\/paciente\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'pep-paciente-marcado',
    },
    { rota: /^\/api\/pep\/pesquisa\/triagens\/:id(?:\/|$)/, param: 'id', recurso: 'pep-triagem-pesquisa' },
    {
      rota: /^\/api\/pep\/pesquisa\/participantes\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'pep-participante-pesquisa',
    },
    { rota: /^\/api\/pep\/rascunhos\/:id(?:\/|$)/, param: 'id', recurso: 'pep-rascunho' },
    { rota: /^\/api\/pep\/sumario-alta\/atendimento\/:a(?:\/|$)/, param: 'a', recurso: 'atendimento' },
    { rota: /^\/api\/pep\/uti\/indices\/:id(?:\/|$)/, param: 'id', recurso: 'pep-indice-uti' },
    // Farmácia
    { rota: /^\/api\/farmacia\/atendimentos\/:reg(?:\/|$)/, param: 'reg', recurso: 'atendimento' },
    { rota: /^\/api\/farmacia\/doses\/:dose(?:\/|$)/, param: 'dose', recurso: 'farm-dose-dispensada' },
    { rota: /^\/api\/farmacia\/avaliacao\/:item(?:\/|$)/, param: 'item', recurso: 'farm-item-prescricao' },
    { rota: /^\/api\/farmacia\/intervencoes\/:id(?:\/|$)/, param: 'id', recurso: 'farm-intervencao' },
    // Nutrição
    {
      rota: /^\/api\/nutricao\/cardapio\/escolhas\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'nutri-escolha-cardapio',
    },
    { rota: /^\/api\/nutricao\/refeicoes-acompanhante\/:reg(?:\/|$)/, param: 'reg', recurso: 'internacao' },
    {
      rota: /^\/api\/nutricao\/refeicoes-acompanhante\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'nutri-refeicao-acompanhante',
    },
    { rota: /^\/api\/nutricao\/internacoes\/:reg(?:\/|$)/, param: 'reg', recurso: 'internacao' },
    { rota: /^\/api\/nutricao\/terapias\/:reg(?:\/|$)/, param: 'reg', recurso: 'internacao' },
    { rota: /^\/api\/nutricao\/acompanhantes\/:reg(?:\/|$)/, param: 'reg', recurso: 'internacao' },
    {
      rota: /^\/api\/nutricao\/acompanhantes\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'nutri-plano-acompanhante',
    },
    { rota: /^\/api\/nutricao\/triagens\/:id(?:\/|$)/, param: 'id', recurso: 'nutri-triagem' },
    {
      rota: /^\/api\/nutricao\/terapias\/acompanhamentos\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'nutri-acompanhamento-terapia',
    },
    { rota: /^\/api\/nutricao\/terapias\/metas\/:id(?:\/|$)/, param: 'id', recurso: 'nutri-terapia' },
    {
      rota: /^\/api\/nutricao\/mapa\/ocorrencias\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'nutri-ocorrencia-refeicao',
    },
  ],
  semPaciente: [
    // PEP
    {
      rota: /^\/api\/pep\/cabecalhos-impressao\/:regra(?:\/|$)/,
      motivo: 'configuração do cabeçalho de impressão (sem dado de paciente)',
    },
    {
      rota: /^\/api\/pep\/documentos-exigidos\/regras\/:regra(?:\/|$)/,
      motivo: 'regra de documento exigido (configuração, sem dado de paciente)',
    },
    {
      rota: /^\/api\/pep\/equipe\/profissional\/:profissional(?:\/|$)/,
      motivo: 'especialidades do profissional (cadastro, sem dado de paciente)',
    },
    {
      rota: /^\/api\/pep\/equipe\/padroes\/:padrao(?:\/|$)/,
      motivo: 'padrão de equipe assistencial (configuração, sem dado de paciente)',
    },
    {
      rota: /^\/api\/pep\/admin\/formularios-novos\/:id(?:\/|$)/,
      motivo: 'versão do formulário do prontuário (catálogo, sem dado de paciente)',
    },
    {
      rota: /^\/api\/pep\/nota-soap\/correspondencia\/:ciap(?:\/|$)/,
      motivo: 'correspondência da CIAP (catálogo, sem dado de paciente)',
    },
    {
      rota: /^\/api\/pep\/painel\/filtros\/:filtro(?:\/|$)/,
      motivo: 'filtro do painel do usuário (configuração, sem dado de paciente)',
    },
    {
      rota: /^\/api\/pep\/pesquisa\/:id\/situacao$/,
      motivo: 'situação do estudo clínico (cadastro do estudo, sem dado de paciente)',
    },
    {
      rota: /^\/api\/pep\/pesquisa\/:id\/equipe$/,
      motivo: 'equipe do estudo clínico (cadastro do estudo, sem dado de paciente)',
    },
    {
      rota: /^\/api\/pep\/pesquisa\/:id\/criterios(?:\/|$)/,
      motivo: 'critérios do estudo clínico (cadastro do estudo, sem dado de paciente)',
    },
    { rota: /^\/api\/pep\/pesquisa\/:id$/, motivo: 'lote: conferência por item no método' },
    { rota: /^\/api\/pep\/pesquisa\/:id\/triagem$/, motivo: 'lote: conferência por item no método' },
    {
      rota: /^\/api\/pep\/prescricao\/catalogo\/nao-padronizados\/:id(?:\/|$)/,
      motivo: 'item não padronizado do catálogo de prescrição (sem dado de paciente)',
    },
    {
      rota: /^\/api\/pep\/prescricao\/catalogo\/itens\/:id(?:\/|$)/,
      motivo: 'complementos do item do catálogo de prescrição (sem dado de paciente)',
    },
    {
      rota: /^\/api\/pep\/prescricao\/padroes\/kits\/:id(?:\/|$)/,
      motivo: 'kit padrão de prescrição (catálogo, sem dado de paciente)',
    },
    {
      rota: /^\/api\/pep\/prescricao\/cadastros\/:secao(?:\/|$)/,
      motivo: 'cadastros de apoio da prescrição (catálogo, sem dado de paciente)',
    },
    {
      rota: /^\/api\/pep\/prescricao\/protocolos\/:id(?:\/|$)/,
      motivo: 'itens do protocolo de prescrição (catálogo, sem dado de paciente)',
    },
    {
      rota: /^\/api\/pep\/prescricao\/favoritos\/:id(?:\/|$)/,
      motivo: 'favorito do prescritor (preferência do usuário, sem dado de paciente)',
    },
    {
      rota: /^\/api\/pep\/admin\/modelos\/:id(?:\/|$)/,
      motivo: 'modelo de documento clínico (catálogo, sem dado de paciente)',
    },
    {
      rota: /^\/api\/pep\/resultados\/filtros\/:id(?:\/|$)/,
      motivo: 'filtro de resultados do usuário (preferência, sem dado de paciente)',
    },
    // Farmácia
    { rota: /^\/api\/farmacia\/entregas\/:controle(?:\/|$)/, motivo: 'lote: conferência por item no método' },
    { rota: /^\/api\/farmacia\/controlados\/:item(?:\/|$)/, motivo: 'lote: conferência por item no método' },
    // Nutrição
    {
      rota: /^\/api\/nutricao\/cardapio\/preparacoes\/:id(?:\/|$)/,
      motivo: 'preparação do cardápio (catálogo, sem dado de paciente)',
    },
    {
      rota: /^\/api\/nutricao\/cardapio\/planejamentos\/:id(?:\/|$)/,
      motivo: 'planejamento do cardápio e produção agregada (sem dado de paciente)',
    },
    {
      rota: /^\/api\/nutricao\/composicao\/alimentos\/:id(?:\/|$)/,
      motivo: 'alimento da tabela de composição (catálogo, sem dado de paciente)',
    },
    {
      rota: /^\/api\/nutricao\/direito-refeicao\/:id(?:\/|$)/,
      motivo: 'regra de direito a refeição do acompanhante (configuração, sem dado de paciente)',
    },
  ],
};
