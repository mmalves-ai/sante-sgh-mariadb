// Resolvedores do acesso restrito: fatia internacao (C2-011). Formato e regras em ./tipos.ts.
// recursos: { 'tipo-do-recurso': 'SELECT paciente_id FROM tabela WHERE id = ?' }
// rotas: { rota: /^\/api\/<modulo>\/<caminho>\/:id(?:\/|$)/, param: 'id', recurso: 'tipo-do-recurso' }
// semPaciente: { rota: /^\/api\/<modulo>\/<caminho>\/:id(?:\/|$)/, motivo: 'catálogo de ... (sem dado de paciente)' }
import type { FatiaResolvedores } from './tipos.js';

export const fatia: FatiaResolvedores = {
  recursos: {
    // O próprio paciente pelo id (o formato do registro só aceita "SELECT paciente_id ... WHERE id = ?").
    'paciente-domiciliar':
      'SELECT x.paciente_id FROM paciente p JOIN (SELECT id AS paciente_id FROM paciente) x ON x.paciente_id = p.id WHERE p.id = ?',
    'chamado-ambulancia': 'SELECT paciente_id FROM chamado_ambulancia WHERE id = ?',
    'solicitacao-transporte': 'SELECT paciente_id FROM solicitacao_transporte_paciente WHERE id = ?',
    'comunicacao-operadora':
      'SELECT i.paciente_id FROM comunicacao_internacao_operadora c JOIN internacao i ON i.id = c.internacao_id WHERE c.id = ?',
    // Formulário em branco (sem declaração): sem paciente; a gravação segue retida pela conferência do alvo.
    'formulario-obito':
      'SELECT d.paciente_id FROM formulario_declaracao_obito f JOIN declaracao_obito d ON d.id = f.declaracao_obito_id WHERE f.id = ?',
    'auditoria-isolamento':
      'SELECT i.paciente_id FROM auditoria_isolamento a JOIN internacao i ON i.id = a.internacao_id WHERE a.id = ?',
    // Aviso sem paciente gravado (paciente_id é opcional): pelo atendimento ou pela internação da auditoria de origem.
    'aviso-clinico':
      "SELECT COALESCE(v.paciente_id, a.paciente_id, i.paciente_id) AS paciente_id FROM aviso_clinico v LEFT JOIN atendimento a ON a.id = v.atendimento_id LEFT JOIN auditoria_isolamento ai ON ai.id = v.entidade_origem_chave AND v.entidade_origem = 'auditoria_isolamento' LEFT JOIN internacao i ON i.id = ai.internacao_id WHERE v.id = ?",
    'solicitacao-regulacao': 'SELECT paciente_id FROM solicitacao_regulacao WHERE id = ?',
    'declaracao-obito': 'SELECT paciente_id FROM declaracao_obito WHERE id = ?',
    'liberacao-corpo': 'SELECT paciente_id FROM liberacao_corpo WHERE id = ?',
    'uso-gas-medicinal':
      'SELECT a.paciente_id FROM uso_gas_medicinal u JOIN atendimento a ON a.id = u.atendimento_id WHERE u.id = ?',
    'orcamento-domiciliar': 'SELECT paciente_id FROM orcamento_internacao_domiciliar WHERE id = ?',
    'internacao-domiciliar': 'SELECT paciente_id FROM internacao_domiciliar WHERE id = ?',
    'chamado-domiciliar': 'SELECT paciente_id FROM chamado_domiciliar WHERE id = ?',
    'visita-domiciliar': 'SELECT paciente_id FROM visita_domiciliar WHERE id = ?',
    'agendamento-internacao': 'SELECT paciente_id FROM agendamento_internacao WHERE id = ?',
  },
  rotas: [
    { rota: /^\/api\/internacao\/ambulancias\/:id(?:\/|$)/, param: 'id', recurso: 'chamado-ambulancia' },
    {
      rota: /^\/api\/internacao\/maqueiros\/transportes\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'solicitacao-transporte',
    },
    { rota: /^\/api\/internacao\/transportes\/:id(?:\/|$)/, param: 'id', recurso: 'solicitacao-transporte' },
    { rota: /^\/api\/internacao\/transportes\/internacao\/:id(?:\/|$)/, param: 'id', recurso: 'internacao' },
    {
      rota: /^\/api\/internacao\/comunicacoes-operadora\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'comunicacao-operadora',
    },
    {
      rota: /^\/api\/internacao\/controles\/formularios-obito\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'formulario-obito',
    },
    {
      rota: /^\/api\/internacao\/controles\/isolamentos\/auditorias\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'auditoria-isolamento',
    },
    {
      rota: /^\/api\/internacao\/controles\/isolamentos\/avisos\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'aviso-clinico',
    },
    {
      rota: /^\/api\/internacao\/controles\/regulacao\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'solicitacao-regulacao',
    },
    {
      rota: /^\/api\/internacao\/destino-corpo\/declaracoes\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'declaracao-obito',
    },
    {
      rota: /^\/api\/internacao\/destino-corpo\/guardas\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'liberacao-corpo',
    },
    { rota: /^\/api\/internacao\/gases\/internacoes\/:reg(?:\/|$)/, param: 'reg', recurso: 'internacao' },
    { rota: /^\/api\/internacao\/gases\/usos\/:id(?:\/|$)/, param: 'id', recurso: 'uso-gas-medicinal' },
    {
      rota: /^\/api\/internacao\/domiciliar\/pacientes\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'paciente-domiciliar',
    },
    {
      rota: /^\/api\/internacao\/domiciliar\/orcamentos\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'orcamento-domiciliar',
    },
    {
      rota: /^\/api\/internacao\/domiciliar\/internacoes\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'internacao-domiciliar',
    },
    {
      rota: /^\/api\/internacao\/domiciliar\/chamados\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'chamado-domiciliar',
    },
    {
      rota: /^\/api\/internacao\/domiciliar\/visitas\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'visita-domiciliar',
    },
    {
      rota: /^\/api\/internacao\/pre-internacao\/:id(?:\/|$)/,
      param: 'id',
      recurso: 'agendamento-internacao',
    },
  ],
  semPaciente: [
    {
      rota: /^\/api\/internacao\/domiciliar\/areas\/cep\/:cep(?:\/|$)/,
      motivo: 'consulta da área de atendimento domiciliar pelo CEP (cadastro, sem dado de paciente)',
    },
    {
      rota: /^\/api\/internacao\/domiciliar\/areas\/:id(?:\/|$)/,
      motivo: 'cadastro da área de atendimento domiciliar e dos profissionais dela (sem dado de paciente)',
    },
    {
      rota: /^\/api\/internacao\/domiciliar\/vinculos\/:id(?:\/|$)/,
      motivo: 'vínculo do profissional com a área domiciliar (cadastro, sem dado de paciente)',
    },
    {
      rota: /^\/api\/internacao\/domiciliar\/escalas\/:id(?:\/|$)/,
      motivo: 'escala de profissionais do atendimento domiciliar (configuração, sem dado de paciente)',
    },
    {
      rota: /^\/api\/internacao\/destino-corpo\/funerarias\/:id(?:\/|$)/,
      motivo: 'cadastro do serviço funerário (sem dado de paciente)',
    },
    {
      rota: /^\/api\/internacao\/gases\/regras\/:id(?:\/|$)/,
      motivo: 'regra de cobrança de gás medicinal por fonte pagadora (configuração, sem dado de paciente)',
    },
    {
      rota: /^\/api\/internacao\/gases\/setores\/consumos\/:id(?:\/|$)/,
      motivo: 'consumo de gás do setor, sem atendimento (a porta só aceita atendimento_id IS NULL)',
    },
    {
      rota: /^\/api\/internacao\/leitos-sus\/habilitacoes\/:id(?:\/|$)/,
      motivo: 'habilitação de leitos no SUS e leitos vinculados (configuração, sem dado de paciente)',
    },
    {
      rota: /^\/api\/internacao\/leitos-sus\/leitos\/:id(?:\/|$)/,
      motivo: 'leito habilitado no SUS (configuração, sem dado de paciente)',
    },
  ],
};
