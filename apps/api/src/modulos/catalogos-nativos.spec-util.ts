// Os valores de fábrica que a API procura nos cadastros do cliente, pelo código fixo ou pelo atributo que os distingue
// (categoria, etapa...). Cada um precisa vir de db/migracoes ou de db/sementes: sem ele, o cliente criado do zero recusa a
// operação. catalogos-nativos.spec.ts confere contra os arquivos do banco; catalogos-nativos.int.spec.ts, num cliente.
import {
  CANAIS_MARCACAO,
  MOTIVOS_BLOQUEIO,
  MOTIVOS_BLOQUEIO_VISITA,
  MOTIVOS_CANCELAMENTO,
  RESULTADOS_CONFIRMACAO,
  ROTULOS_ESCALA,
  ROTULOS_ESTAGIO_LPP,
  ROTULOS_REGIAO_LESAO,
  ROTULOS_TIPO_LESAO,
  SITIOS_IRAS,
  TIPOS_ALERTA,
} from '@sgh/contratos';
import { GRAUS_PARENTESCO_RESPONSAVEL } from './atendimento/parentesco-responsavel.js';
import { CARGA_DOMINIOS_CONTRATUALIZACAO } from './contratualizacao/vocabulario.js';
import { PARAMETRO_DO_SINAL_VITAL } from './enfermagem/parametro-vital.js';
import { GRAUS_DO_VINCULO } from './operadora/vocabulario-banco.js';
import { TIPO_MOVIMENTO } from './suprimentos/porta-propria.js';

/** Tabela, valores e a coluna em que a API os procura (sem ela, o código). */
export type Nativo = readonly [tabela: string, valores: readonly string[], coluna?: string];

export const NATIVOS: readonly Nativo[] = [
  // Privacidade, recepção e atendimento
  ['tipo_termo_lgpd', ['cadastro_paciente', 'portal_paciente']],
  ['motivo_cancelamento_operacao', MOTIVOS_CANCELAMENTO.map((m) => m.codigo)],
  ['canal_marcacao', CANAIS_MARCACAO.map((c) => c.codigo)],
  ['motivo_bloqueio_agenda', MOTIVOS_BLOQUEIO.map((m) => m.codigo)],
  ['situacao_confirmacao', RESULTADOS_CONFIRMACAO.map((r) => r.codigo)],
  ['categoria_atendimento', ['consulta', 'pa', 'exame', 'requisicaoLab']],
  ['grau_parentesco_dependente', GRAUS_PARENTESCO_RESPONSAVEL],
  ['grau_parentesco_dependente', GRAUS_DO_VINCULO],
  [
    'tipo_indicacao',
    [
      'proprio_paciente',
      'medico_externo',
      'hospital',
      'colaborador',
      'parceiro',
      'formador_opiniao',
      'outro',
    ],
  ],
  // Administração e turnos
  ['canal_notificacao', ['painel', 'telefone', 'presencial', 'portal_medico_externo']],
  ['cenario_alerta', TIPOS_ALERTA],
  ['tipo_certificado', ['nuvem'], 'modalidade'],
  ['turno_padrao', ['diurno', 'noturno']],
  // Prontuário, prescrição e enfermagem
  ['tipo_receita', ['simples', 'controle_especial', 'antimicrobiano']],
  [
    'situacao_termo_consentimento',
    ['pendente', 'emitido', 'assinado', 'recusado', 'revogado', 'cancelado'],
    'etapa',
  ],
  [
    'situacao_assinatura_documento',
    ['pendente', 'em_processamento', 'assinado', 'recusado', 'expirado', 'erro', 'cancelado'],
    'categoria',
  ],
  ['situacao_aprazamento', ['pendente', 'aprazado', 'reaprazado', 'suspenso', 'cancelado'], 'categoria'],
  [
    'tipo_item_prescricao',
    [
      'medicamento',
      'solucao',
      'dieta',
      'cuidado',
      'procedimento',
      'exame_laboratorio',
      'exame_imagem',
      'ventilacao',
      'oxigenoterapia',
      'hemocomponente',
      'material',
      'equipamento',
      'quimioterapia',
      'outro',
    ],
    'categoria',
  ],
  [
    'tipo_intervencao_farmaceutica',
    [
      'dose',
      'via',
      'diluicao',
      'frequencia',
      'interacao',
      'duplicidade',
      'alergia',
      'troca_padronizado',
      'tempo_tratamento',
      'outra',
    ],
    'categoria',
  ],
  ['modelo_impressao_clinica', ['atestado_medico', 'declaracao_comparecimento', 'requerimento']],
  ['tipo_modelo_impressao', ['ficha', 'relatorio', 'atestado']],
  ['grupo_balanco_hidrico', ['hemocomponente']],
  ['parametro_vital', Object.values(PARAMETRO_DO_SINAL_VITAL)],
  ['escala_clinica', Object.keys(ROTULOS_ESCALA)],
  ['tipo_lesao_pele', Object.keys(ROTULOS_TIPO_LESAO)],
  ['estagio_lesao_pele', Object.keys(ROTULOS_ESTAGIO_LPP)],
  ['regiao_corporal', Object.keys(ROTULOS_REGIAO_LESAO)],
  // Internação, hotelaria e centro cirúrgico
  ['carater_admissao', ['1', '2'], 'codigo_tiss'],
  [
    'desfecho_internacao',
    [
      'alta_melhorado',
      'alta_curado',
      'alta_a_pedido',
      'alta_administrativa',
      'transferencia',
      'evasao',
      'obito',
      'permanencia',
    ],
  ],
  ['motivo_bloqueio_visita', MOTIVOS_BLOQUEIO_VISITA],
  ['motivo_baixa_enxoval', ['extravio', 'dano', 'mancha', 'desgaste', 'evasao', 'outro'], 'categoria'],
  [
    'funcao_equipe_cirurgica',
    [
      'cirurgiao',
      'auxiliar1',
      'auxiliar2',
      'auxiliar3',
      'instrumentador',
      'anestesista',
      'pediatra',
      'circulante',
    ],
  ],
  [
    'motivo_suspensao_cirurgia',
    [
      'PAC-DESISTIU',
      'PAC-CLINICO',
      'PAC-JEJUM',
      'PAC-AUSENTE',
      'EQUIPE-INDISPONIVEL',
      'SALA-INDISPONIVEL',
      'MATERIAL',
      'LEITO-UTI',
      'CONV-NAO-AUTORIZOU',
      'URGENCIA',
      'ERRO-AGENDAMENTO',
      'OUTRO',
    ],
  ],
  [
    'tipo_pendencia_cirurgica',
    ['autorizacao', 'apa', 'termo', 'asa', 'jejum', 'exames', 'sangue', 'leito-uti'],
  ],
  ['porte_cirurgico', ['pequeno', 'medio', 'grande']],
  [
    'classe_contaminacao_cirurgica',
    ['limpa', 'potencialmente_contaminada', 'contaminada', 'infectada'],
    'classe',
  ],
  // Estoque, faturamento e finanças
  ['tipo_movimento_estoque', Object.values(TIPO_MOVIMENTO)],
  ['tipo_entrada_estoque', ['compra', 'doacao']],
  ['motivo_ajuste_estoque', ['inventario']],
  ['origem_lancamento', ['estoque']],
  ['tipo_guia_plano', ['consulta', 'sp_sadt', 'internacao', 'resumo_internacao', 'honorario']],
  ['tipo_lancamento_fatura', ['franquia']],
  ['funcao_equipe_cobranca', ['cirurgiao', 'auxiliar', 'anestesista', 'instrumentador'], 'tipo_funcao'],
  ['dominio_contratualizacao_sus', [...new Set(CARGA_DOMINIOS_CONTRATUALIZACAO.map((d) => d.codigo))]],
  ['classificacao_centro_custo', ['produtivo', 'auxiliar', 'administrativo'], 'classe'],
  ['moeda', ['BRL'], 'codigo_iso'],
  // Operadora, integração, qualidade, hemoterapia e pessoal
  [
    'classificacao_plano',
    ['individual_familiar', 'coletivo_empresarial', 'coletivo_adesao'],
    'tipo_contratacao',
  ],
  [
    'motivo_contato_beneficiario',
    ['informacao', 'solicitacao', 'reclamacao', 'denuncia', 'elogio', 'sugestao'],
    'tipo_contato',
  ],
  ['motivo_solicitacao_cartao', ['perda', 'roubo', 'dano', 'alteracao_dados']],
  ['situacao_movimento_rede', ['inclusao', 'alteracao', 'exclusao', 'reinclusao']],
  ['padrao_troca', ['hl7v2', 'fhir', 'dicom', 'tiss', 'api', 'arquivo', 'proprio'], 'familia'],
  ['tipo_teste_imuno_hematologico', ['abo_rh', 'pai', 'prova_cruzada']],
  ['tipo_solicitacao_colaborador', ['ferias', 'abono', 'ajuste_ponto', 'alteracao_cadastral', 'atestado']],
  ['tipo_incidente', ['medicacao', 'queda', 'lesao_pressao', 'identificacao', 'cirurgia', 'outro']],
  [
    'classificacao_incidente',
    ['circunstancia_notificavel', 'quase_erro', 'incidente_sem_dano', 'evento_adverso'],
  ],
  ['grau_dano', ['nenhum', 'leve', 'moderado', 'grave', 'obito']],
  ['sitio_infeccao', SITIOS_IRAS.map((s) => s.codigo)],
];
