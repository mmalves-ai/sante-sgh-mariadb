// Dados oncológicos do pedido de autorização prévia (06-FAT linha 27, C2-081): o modelo próprio que a quimioterapia e a
// radioterapia pedem (peso, altura, superfície corporal, ECOG, estadiamento TNM, finalidade, linha de tratamento, plano
// terapêutico, drogas e ciclos, diagnóstico por imagem, campos e doses), a conferência na hora e a montagem dos anexos
// clínicos ctm_anexoSolicitacaoQuimio e ctm_anexoSolicitacaoRadio da TISS 04.03.00. Regras puras: sem banco e sem relógio.
// O vocabulário é clínico (T1, N0, M1, estádio III, paliativa); os códigos da terminologia da TISS só nascem na montagem.
// Sem dado presumido: o que o pedido não tem (sexo, idade, telefone do médico) vira falta, nunca um valor de enchimento.
import { el, type Elemento, opcional } from './xml.js';

export const TUMORES = [
  'T0',
  'T1',
  'T2',
  'T3',
  'T4',
  'Tis',
  'Tx',
  'nao_se_aplica',
  'sem_informacao',
] as const;
export const NODULOS = ['N0', 'N1', 'N2', 'N3', 'Nx', 'nao_se_aplica', 'sem_informacao'] as const;
export const METASTASES = ['M0', 'M1', 'Mx', 'nao_se_aplica', 'sem_informacao'] as const;
export const ESTADIOS = ['0', 'I', 'II', 'III', 'IV', 'nao_se_aplica'] as const;
export const FINALIDADES_TRATAMENTO = [
  'curativa',
  'neoadjuvante',
  'adjuvante',
  'paliativa',
  'controle',
] as const;
export const DIAGNOSTICOS_IMAGEM = [
  'tomografia',
  'ressonancia',
  'raio_x',
  'ultrassonografia',
  'pet',
  'outras',
] as const;

export type Tumor = (typeof TUMORES)[number];
export type Nodulo = (typeof NODULOS)[number];
export type Metastase = (typeof METASTASES)[number];
export type Estadio = (typeof ESTADIOS)[number];
export type FinalidadeTratamento = (typeof FINALIDADES_TRATAMENTO)[number];
export type DiagnosticoImagem = (typeof DIAGNOSTICOS_IMAGEM)[number];

/** Terminologias da TISS 04.03.00 (tabelas de tumor, nódulo, metástase, estadiamento, finalidade e imagem). */
const COD_TUMOR: Readonly<Record<Tumor, string>> = {
  T1: '1',
  T2: '2',
  T3: '3',
  T4: '4',
  T0: '5',
  Tis: '6',
  Tx: '7',
  nao_se_aplica: '8',
  sem_informacao: '9',
};
const COD_NODULO: Readonly<Record<Nodulo, string>> = {
  N1: '1',
  N2: '2',
  N3: '3',
  N0: '4',
  Nx: '5',
  nao_se_aplica: '8',
  sem_informacao: '9',
};
const COD_METASTASE: Readonly<Record<Metastase, string>> = {
  M1: '1',
  M0: '2',
  Mx: '3',
  nao_se_aplica: '8',
  sem_informacao: '9',
};
const COD_ESTADIO: Readonly<Record<Estadio, string>> = {
  '0': '0',
  I: '1',
  II: '2',
  III: '3',
  IV: '4',
  nao_se_aplica: '5',
};
const COD_FINALIDADE: Readonly<Record<FinalidadeTratamento, string>> = {
  curativa: '1',
  neoadjuvante: '2',
  adjuvante: '3',
  paliativa: '4',
  controle: '5',
};
const COD_IMAGEM: Readonly<Record<DiagnosticoImagem, string>> = {
  tomografia: '1',
  ressonancia: '2',
  raio_x: '3',
  outras: '4',
  ultrassonografia: '5',
  pet: '6',
};

/** Droga do protocolo de quimioterapia (uma linha por droga, com dose, unidade, via e frequência). */
export interface DrogaSolicitada {
  /** AAAA-MM-DD. */
  readonly dataProvavel: string;
  readonly codigoTabela: string;
  readonly codigo: string;
  readonly descricao: string;
  readonly dose: number;
  /** Código da terminologia de unidade de medida da TISS (três dígitos). */
  readonly unidadeMedida: string;
  /** Código da terminologia de via de administração da TISS (dois dígitos). */
  readonly viaAdministracao: string;
  /** Vezes por dia (ou por ciclo, conforme o protocolo). */
  readonly frequencia: number;
}

export interface TratamentoAnterior {
  readonly cirurgia: string | null;
  readonly dataCirurgia: string | null;
  /** Área irradiada (no anexo de quimioterapia). */
  readonly areaIrradiada: string | null;
  readonly dataIrradiacao: string | null;
  /** Quimioterapia anterior (no anexo de radioterapia). */
  readonly quimioterapia: string | null;
  readonly dataQuimioterapia: string | null;
}

/** O que o pedido guarda da quimioterapia ou da radioterapia, além dos itens e das hipóteses diagnósticas. */
export interface DadosOncologicos {
  /** Do cadastro do paciente: idade em anos na data do pedido e sexo; nulos quando o cadastro não tem. */
  readonly idade: number | null;
  readonly sexo: 'masculino' | 'feminino' | null;
  readonly pesoKg: number | null;
  readonly alturaCm: number | null;
  readonly dataDiagnostico: string | null;
  readonly estadio: Estadio | null;
  readonly finalidade: FinalidadeTratamento | null;
  /** Escala de desempenho ECOG (0 a 4). */
  readonly ecog: number | null;
  readonly diagnosticoHistopatologico: string | null;
  readonly informacoesRelevantes: string | null;
  readonly tumor: Tumor | null;
  readonly nodulo: Nodulo | null;
  readonly metastase: Metastase | null;
  /** Linha da quimioterapia (1, 2, 3 ou mais). */
  readonly linhaTratamento: number | null;
  readonly planoTerapeutico: string | null;
  readonly numeroCiclos: number | null;
  readonly cicloAtual: number | null;
  readonly diasCicloAtual: number | null;
  readonly intervaloCiclos: number | null;
  readonly drogas: readonly DrogaSolicitada[];
  readonly diagnosticoImagem: DiagnosticoImagem | null;
  readonly numeroCampos: number | null;
  /** Dose por campo e dose total, em centigray. */
  readonly doseCampo: number | null;
  readonly doseTotal: number | null;
  readonly numeroDias: number | null;
  readonly dataPrevistaInicio: string | null;
  readonly anterior: TratamentoAnterior | null;
  readonly email: string | null;
}

export interface ProblemaOncologico {
  readonly campo: string;
  readonly mensagem: string;
}

/** Superfície corporal pela fórmula de Mosteller (raiz de peso × altura / 3600), em m², duas casas. */
export function superficieCorporal(pesoKg: number, alturaCm: number): number {
  return Math.round(Math.sqrt((pesoKg * alturaCm) / 3600) * 100) / 100;
}

/** Idade em anos completos na data (AAAA-MM-DD), a partir do nascimento (AAAA-MM-DD). */
export function idadeNaData(nascimento: string, data: string): number {
  const [an, mn, dn] = nascimento.split('-').map(Number) as [number, number, number];
  const [a, m, d] = data.split('-').map(Number) as [number, number, number];
  return a - an - (m < mn || (m === mn && d < dn) ? 1 : 0);
}

const DATA = /^\d{4}-\d{2}-\d{2}$/;
const inteiro = (v: number | null, min: number, max: number) =>
  v !== null && Number.isInteger(v) && v >= min && v <= max;

/**
 * Conferência na hora do pedido (antes de gravar): o que a quimioterapia e a radioterapia pedem, com as faixas do
 * padrão. Os campos de cadastro (idade, sexo) não entram aqui: são do paciente e viram falta só na montagem.
 */
export function conferirDadosOncologicos(
  tipo: 'quimioterapia' | 'radioterapia',
  d: DadosOncologicos,
): ProblemaOncologico[] {
  const r: ProblemaOncologico[] = [];
  const p = (campo: string, mensagem: string) => r.push({ campo: `oncologia.${campo}`, mensagem });
  if (d.dataDiagnostico !== null && !DATA.test(d.dataDiagnostico))
    p('dataDiagnostico', 'A data do diagnóstico é AAAA-MM-DD.');
  if (!d.estadio) p('estadio', 'Informe o estadiamento (0 a IV ou não se aplica).');
  if (!d.finalidade) p('finalidade', 'Informe a finalidade do tratamento.');
  if (!inteiro(d.ecog, 0, 4)) p('ecog', 'O ECOG vai de 0 a 4.');
  if (tipo === 'quimioterapia') {
    if (d.pesoKg === null || !(d.pesoKg > 0 && d.pesoKg < 1000)) p('pesoKg', 'Informe o peso em kg.');
    if (d.alturaCm === null || !(d.alturaCm > 0 && d.alturaCm < 300))
      p('alturaCm', 'Informe a altura em cm.');
    if (!d.tumor || !d.nodulo || !d.metastase)
      p('tnm', 'Informe o estadiamento TNM (tumor, nódulo e metástase).');
    if (!inteiro(d.linhaTratamento, 1, 99))
      p('linhaTratamento', 'Informe a linha da quimioterapia (1 ou mais).');
    if (!d.planoTerapeutico?.trim()) p('planoTerapeutico', 'Informe o plano terapêutico.');
    if (!inteiro(d.numeroCiclos, 1, 99)) p('numeroCiclos', 'O número de ciclos vai de 1 a 99.');
    if (!inteiro(d.cicloAtual, 1, 99) || (d.numeroCiclos !== null && (d.cicloAtual ?? 0) > d.numeroCiclos))
      p('cicloAtual', 'O ciclo atual vai de 1 ao número de ciclos.');
    if (!inteiro(d.diasCicloAtual, 1, 999)) p('diasCicloAtual', 'Os dias do ciclo atual vão de 1 a 999.');
    if (!inteiro(d.intervaloCiclos, 0, 999))
      p('intervaloCiclos', 'O intervalo entre ciclos vai de 0 a 999 dias.');
    if (!d.drogas.length) p('drogas', 'A quimioterapia pede ao menos uma droga.');
    d.drogas.forEach((g, n) => {
      const c = `drogas.${n}`;
      if (!DATA.test(g.dataProvavel)) p(c, `Droga ${n + 1}: a data provável é AAAA-MM-DD.`);
      if (!/^\d{2}$/.test(g.codigoTabela)) p(c, `Droga ${n + 1}: a tabela tem dois dígitos.`);
      if (!g.codigo.trim() || g.codigo.length > 10)
        p(c, `Droga ${n + 1}: o código tem de 1 a 10 caracteres.`);
      if (!g.descricao.trim()) p(c, `Droga ${n + 1}: falta a descrição.`);
      if (!(g.dose > 0 && g.dose < 100000)) p(c, `Droga ${n + 1}: a dose é positiva (até 99999,99).`);
      if (!/^\d{3}$/.test(g.unidadeMedida)) p(c, `Droga ${n + 1}: a unidade de medida tem três dígitos.`);
      if (!/^\d{2}$/.test(g.viaAdministracao))
        p(c, `Droga ${n + 1}: a via de administração tem dois dígitos.`);
      if (!inteiro(g.frequencia, 1, 99)) p(c, `Droga ${n + 1}: a frequência vai de 1 a 99.`);
    });
  } else {
    if (d.drogas.length) p('drogas', 'A radioterapia não leva drogas.');
    if (!inteiro(d.numeroCampos, 1, 999)) p('numeroCampos', 'O número de campos vai de 1 a 999.');
    if (!inteiro(d.doseCampo, 1, 9999)) p('doseCampo', 'A dose por campo vai de 1 a 9999 cGy.');
    if (!inteiro(d.doseTotal, 1, 9999) || (d.doseTotal ?? 0) < (d.doseCampo ?? 0))
      p('doseTotal', 'A dose total vai de 1 a 9999 cGy e não é menor que a dose por campo.');
    if (!inteiro(d.numeroDias, 1, 999)) p('numeroDias', 'O número de dias vai de 1 a 999.');
    if (!d.dataPrevistaInicio || !DATA.test(d.dataPrevistaInicio))
      p('dataPrevistaInicio', 'Informe a data prevista do início (AAAA-MM-DD).');
  }
  return r;
}

/** O que falta para montar o anexo (além da conferência do pedido): cadastro do paciente e telefone do médico. */
export function faltasDoAnexoOncologico(
  tipo: 'quimioterapia' | 'radioterapia',
  d: DadosOncologicos | null | undefined,
  telefoneSolicitante: string | null,
): string[] {
  if (!d) return ['dados oncológicos do pedido'];
  const f = conferirDadosOncologicos(tipo, d).map((x) => x.mensagem.replace(/\.$/, '').toLowerCase());
  if (!inteiro(d.idade, 0, 150)) f.push('data de nascimento do paciente no cadastro (idade)');
  if (!d.sexo) f.push('sexo do paciente no cadastro');
  if (!telefoneSolicitante?.replace(/\D/g, '')) f.push('telefone do solicitante (anexo oncológico)');
  return f;
}

/** O que a guia de solicitação passa ao anexo: cabeçalho, beneficiário e médico solicitante. */
export interface ContextoAnexo {
  readonly registroAns: string;
  readonly numeroGuiaAnexo: string;
  readonly numeroGuiaReferenciada: string;
  readonly dataSolicitacao: string;
  readonly beneficiario: Elemento;
  readonly nomeSolicitante: string;
  readonly telefoneSolicitante: string;
  /** Hipóteses diagnósticas do pedido (CID-10, a primeira é a principal). */
  readonly cids: readonly string[];
}

const dec = (v: number) => v.toFixed(2);
const txt = (t: string | null, n: number) => (t?.trim() ? t.trim().slice(0, n) : null);

function diagnostico(d: DadosOncologicos, cids: readonly string[], nome: string): Elemento {
  return el(
    nome,
    opcional('dataDiagnostico', d.dataDiagnostico),
    ...cids.slice(0, 4).map((c) => el('diagnosticoCID', c.replace(/\W/g, '').slice(0, 4))),
    el('estadiamento', COD_ESTADIO[d.estadio!]),
    el('finalidade', COD_FINALIDADE[d.finalidade!]),
    el('ecog', String(d.ecog)),
    opcional('diagnosticoHispatologico', txt(d.diagnosticoHistopatologico, 1000)),
    opcional('infoRelevantes', txt(d.informacoesRelevantes, 1000)),
  );
}

function cabecalho(c: ContextoAnexo, sufixo: string): Elemento[] {
  return [
    el(
      'cabecalhoAnexo',
      el('registroANS', c.registroAns),
      el('numeroGuiaAnexo', `${c.numeroGuiaAnexo}-${sufixo}`.slice(0, 20)),
      el('numeroGuiaReferenciada', c.numeroGuiaReferenciada.slice(0, 20)),
      el('dataSolicitacao', c.dataSolicitacao),
    ),
    c.beneficiario,
  ];
}

function medico(c: ContextoAnexo, d: DadosOncologicos): Elemento {
  return el(
    'medicoSolicitante',
    el('nomeProfissional', c.nomeSolicitante.slice(0, 70)),
    el('telefoneProfissional', c.telefoneSolicitante.replace(/\D/g, '').slice(0, 11)),
    opcional('emailProfissional', txt(d.email, 60)),
  );
}

const sexo = (d: DadosOncologicos) => (d.sexo === 'masculino' ? '1' : '3');

function anteriores(a: TratamentoAnterior | null, radio: boolean): Elemento | null {
  if (!a) return null;
  const filhos = radio
    ? [
        opcional('cirurgia', txt(a.cirurgia, 40)),
        opcional('datacirurgia', a.dataCirurgia),
        opcional('quimioterapia', txt(a.quimioterapia, 40)),
        opcional('dataQuimioterapia', a.dataQuimioterapia),
      ]
    : [
        opcional('cirurgia', txt(a.cirurgia, 40)),
        opcional('datacirurgia', a.dataCirurgia),
        opcional('areaIrradiada', txt(a.areaIrradiada, 40)),
        opcional('dataIrradiacao', a.dataIrradiacao),
      ];
  return filhos.some((x) => x !== null) ? el('tratamentosAnteriores', ...filhos) : null;
}

/** Anexo de solicitação de quimioterapia (ctm_anexoSolicitacaoQuimio), no elemento solicitacaoQuimioterapia. */
export function anexoQuimioterapia(
  c: ContextoAnexo,
  d: DadosOncologicos,
  observacao: string | null,
): Elemento {
  const linha = Math.min(d.linhaTratamento ?? 1, 4);
  return el(
    'solicitacaoQuimioterapia',
    ...cabecalho(c, 'Q'),
    el(
      'dadosComplementaresBeneficiario',
      el('peso', dec(d.pesoKg!)),
      el('altura', dec(d.alturaCm!)),
      el('superficieCorporal', dec(superficieCorporal(d.pesoKg!, d.alturaCm!))),
      el('idade', String(d.idade)),
      el('sexo', sexo(d)),
    ),
    medico(c, d),
    el(
      'diagnosticoOncologicoQuimioterapia',
      diagnostico(d, c.cids, 'diagQuimio'),
      el('tumor', COD_TUMOR[d.tumor!]),
      el('nodulo', COD_NODULO[d.nodulo!]),
      el('metastase', COD_METASTASE[d.metastase!]),
      el('tipoQuimioterapia', String(linha)),
      el('planoTerapeutico', (d.planoTerapeutico ?? '').trim().slice(0, 1000)),
    ),
    el(
      'drogasSolicitadas',
      ...d.drogas.map((g) =>
        el(
          'drogaSolicitada',
          el('dataProvavel', g.dataProvavel),
          el(
            'identificacao',
            el('codigoTabela', g.codigoTabela),
            el('codigoProcedimento', g.codigo),
            el('descricaoProcedimento', g.descricao.slice(0, 150)),
          ),
          el('qtDoses', dec(g.dose)),
          el('unidadeMedida', g.unidadeMedida),
          el('viaAdministracao', g.viaAdministracao),
          el('frequencia', String(g.frequencia)),
        ),
      ),
    ),
    anteriores(d.anterior, false),
    el('numeroCiclos', String(d.numeroCiclos)),
    el('cicloAtual', String(d.cicloAtual)),
    el('diasCicloAtual', String(d.diasCicloAtual)),
    el('intervaloCiclos', String(d.intervaloCiclos)),
    opcional('observacao', txt(observacao, 500)),
  );
}

/** Anexo de solicitação de radioterapia (ctm_anexoSolicitacaoRadio), no elemento solicitacaoRadioterapia. */
export function anexoRadioterapia(
  c: ContextoAnexo,
  d: DadosOncologicos,
  observacao: string | null,
): Elemento {
  return el(
    'solicitacaoRadioterapia',
    ...cabecalho(c, 'R'),
    el('dadosComplementaresBeneficiario', el('idade', String(d.idade)), el('sexo', sexo(d))),
    medico(c, d),
    el(
      'diagnosticoOncologicoRadio',
      diagnostico(d, c.cids, 'diagRadio'),
      opcional('diagnosticoImagem', d.diagnosticoImagem ? COD_IMAGEM[d.diagnosticoImagem] : null),
    ),
    anteriores(d.anterior, true),
    el('numeroCampos', String(d.numeroCampos)),
    el('doseCampo', String(d.doseCampo)),
    el('doseTotal', String(d.doseTotal)),
    el('nrDias', String(d.numeroDias)),
    el('dtPrevistaInicio', d.dataPrevistaInicio!),
    opcional('observacao', txt(observacao, 500)),
  );
}
