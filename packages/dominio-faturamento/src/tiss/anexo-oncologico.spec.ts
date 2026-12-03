// Anexos clínicos de quimioterapia e radioterapia (06-FAT linha 27, C2-081): conferência dos dados oncológicos e
// mensagem SOLICITACAO_PROCEDIMENTOS com o anexo validada no XSD oficial da TISS 04.03.00. Dados sintéticos.
import { beforeAll, describe, expect, it } from 'vitest';
import {
  conferirDadosOncologicos,
  type DadosOncologicos,
  faltasDoAnexoOncologico,
  idadeNaData,
  superficieCorporal,
} from './anexo-oncologico.js';
import { type DadosMensagemSolicitacao, mensagemSolicitacaoAutorizacao } from './autorizacao-previa.js';
import { conferirHashEpilogo } from './lote.js';
import { type ArquivoEsquema, carregarEsquemas, iso88591, validarNoXsd } from './validacao.js';

const quimio = (x: Partial<DadosOncologicos> = {}): DadosOncologicos => ({
  idade: 58,
  sexo: 'feminino',
  pesoKg: 64.5,
  alturaCm: 162,
  dataDiagnostico: '2026-10-02',
  estadio: 'III',
  finalidade: 'adjuvante',
  ecog: 1,
  diagnosticoHistopatologico: 'Carcinoma sintético',
  informacoesRelevantes: null,
  tumor: 'T2',
  nodulo: 'N1',
  metastase: 'M0',
  linhaTratamento: 1,
  planoTerapeutico: 'Protocolo sintético a cada 21 dias',
  numeroCiclos: 6,
  cicloAtual: 1,
  diasCicloAtual: 1,
  intervaloCiclos: 21,
  drogas: [
    {
      dataProvavel: '2026-12-05',
      codigoTabela: '20',
      codigo: '90000001',
      descricao: 'Droga sintética',
      dose: 120.5,
      unidadeMedida: '036',
      viaAdministracao: '10',
      frequencia: 1,
    },
  ],
  diagnosticoImagem: null,
  numeroCampos: null,
  doseCampo: null,
  doseTotal: null,
  numeroDias: null,
  dataPrevistaInicio: null,
  anterior: null,
  email: null,
  ...x,
});
const radio = (x: Partial<DadosOncologicos> = {}): DadosOncologicos =>
  quimio({
    pesoKg: null,
    alturaCm: null,
    tumor: null,
    nodulo: null,
    metastase: null,
    linhaTratamento: null,
    planoTerapeutico: null,
    numeroCiclos: null,
    cicloAtual: null,
    diasCicloAtual: null,
    intervaloCiclos: null,
    drogas: [],
    diagnosticoImagem: 'tomografia',
    numeroCampos: 2,
    doseCampo: 200,
    doseTotal: 5000,
    numeroDias: 25,
    dataPrevistaInicio: '2026-12-10',
    ...x,
  });

describe('dados oncológicos do pedido', () => {
  it('superfície corporal pela fórmula de Mosteller', () => {
    expect(superficieCorporal(64.5, 162)).toBe(1.7);
    expect(superficieCorporal(80, 180)).toBe(2);
    expect(idadeNaData('1968-12-02', '2026-12-01')).toBe(57);
    expect(idadeNaData('1968-12-01', '2026-12-01')).toBe(58);
  });

  it('quimioterapia completa passa; sem TNM, drogas e ciclo coerente é recusada', () => {
    expect(conferirDadosOncologicos('quimioterapia', quimio())).toEqual([]);
    const campos = conferirDadosOncologicos(
      'quimioterapia',
      quimio({ tumor: null, drogas: [], cicloAtual: 7, ecog: 5, pesoKg: null }),
    ).map((p) => p.campo);
    expect(campos).toEqual(
      expect.arrayContaining([
        'oncologia.tnm',
        'oncologia.drogas',
        'oncologia.cicloAtual',
        'oncologia.ecog',
        'oncologia.pesoKg',
      ]),
    );
    const droga = { ...quimio().drogas[0]!, unidadeMedida: '36', dose: 0 };
    expect(
      conferirDadosOncologicos('quimioterapia', quimio({ drogas: [droga] })).map((p) => p.mensagem),
    ).toEqual(
      expect.arrayContaining([
        'Droga 1: a dose é positiva (até 99999,99).',
        'Droga 1: a unidade de medida tem três dígitos.',
      ]),
    );
  });

  it('radioterapia pede campos, doses, dias e início; dose total menor que a do campo é recusada', () => {
    expect(conferirDadosOncologicos('radioterapia', radio())).toEqual([]);
    const campos = conferirDadosOncologicos(
      'radioterapia',
      radio({ doseTotal: 100, dataPrevistaInicio: null, drogas: quimio().drogas }),
    ).map((p) => p.campo);
    expect(campos).toEqual(
      expect.arrayContaining(['oncologia.doseTotal', 'oncologia.dataPrevistaInicio', 'oncologia.drogas']),
    );
  });

  it('sem dado presumido: sexo, idade e telefone do médico ausentes viram falta', () => {
    expect(faltasDoAnexoOncologico('radioterapia', radio({ sexo: null, idade: null }), null)).toEqual([
      'data de nascimento do paciente no cadastro (idade)',
      'sexo do paciente no cadastro',
      'telefone do solicitante (anexo oncológico)',
    ]);
    expect(faltasDoAnexoOncologico('quimioterapia', null, '11999990000')).toEqual([
      'dados oncológicos do pedido',
    ]);
  });
});

describe('anexo clínico oncológico na mensagem (TISS 04.03.00)', () => {
  let esquemas: ArquivoEsquema[];
  beforeAll(async () => {
    esquemas = await carregarEsquemas();
  }, 60_000);
  const dados = (x: Partial<DadosMensagemSolicitacao> = {}): DadosMensagemSolicitacao => ({
    tipo: 'quimioterapia',
    sequencialTransacao: '31',
    data: '2026-12-01',
    hora: '09:00:00',
    registroAns: '999999',
    codigoPrestador: 'HSINT01',
    nomeContratado: 'Hospital sintético',
    cnes: '1234567',
    numeroGuia: 'SA-31',
    numeroGuiaPrincipal: 'SA-30',
    carteira: 'SINT0001',
    recemNascido: false,
    solicitante: {
      nome: 'Oncologista sintético',
      conselho: '06',
      numeroConselho: '12345',
      uf: '35',
      cbo: '225121',
      telefone: '(11) 3000-0000',
    },
    urgencia: false,
    indicacaoClinica: 'Indicação sintética',
    regime: null,
    tipoInternacao: null,
    diarias: null,
    dataAdmissao: null,
    cids: ['C50.9'],
    acidente: null,
    observacao: 'Observação sintética',
    itens: [
      {
        codigoTabela: '22',
        codigoProcedimento: '20104065',
        descricao: 'Sessão sintética',
        quantidade: 6,
        valorUnitario: null,
        opme: false,
        registroAnvisa: null,
        fabricante: null,
        opcaoFabricante: null,
      },
    ],
    oncologia: quimio({
      anterior: {
        cirurgia: 'Cirurgia sintética',
        dataCirurgia: '2026-09-01',
        areaIrradiada: null,
        dataIrradiacao: null,
        quimioterapia: null,
        dataQuimioterapia: null,
      },
    }),
    ...x,
  });

  it('quimioterapia: guia de SP/SADT com o anexo válida no XSD e com o hash do epílogo', async () => {
    const m = mensagemSolicitacaoAutorizacao(dados());
    const v = await validarNoXsd(m.bytes, esquemas);
    expect(v.erros).toEqual([]);
    expect(conferirHashEpilogo(iso88591(m.bytes)).confere).toBe(true);
    expect(m.xml).toContain('<ans:solicitacaoQuimioterapia>');
    expect(m.xml).toContain('<ans:superficieCorporal>1.70</ans:superficieCorporal>');
    expect(m.xml).toContain('<ans:tumor>2</ans:tumor>');
    expect(m.xml).toContain('<ans:nodulo>1</ans:nodulo>');
    expect(m.xml).toContain('<ans:metastase>2</ans:metastase>');
    expect(m.xml).toContain('<ans:estadiamento>3</ans:estadiamento>');
    expect(m.xml).toContain('<ans:sexo>3</ans:sexo>');
    expect(m.xml).toContain('<ans:telefoneProfissional>1130000000</ans:telefoneProfissional>');
    expect(m.xml).toContain('<ans:diagnosticoCID>C509</ans:diagnosticoCID>');
  });

  it('quimioterapia com OPME: os dois anexos no mesmo anexo clínico, na ordem do padrão', async () => {
    const d = dados();
    const opme = {
      ...d.itens[0]!,
      codigoProcedimento: '70000001',
      opme: true,
      registroAnvisa: '80000000001',
      quantidade: 1,
    };
    const m = mensagemSolicitacaoAutorizacao(dados({ itens: [...d.itens, opme] }));
    expect((await validarNoXsd(m.bytes, esquemas)).erros).toEqual([]);
    expect(m.xml.indexOf('<ans:solicitacaoQuimioterapia>')).toBeLessThan(
      m.xml.indexOf('<ans:solicitacaoOPME>'),
    );
  });

  it('radioterapia: anexo válido no XSD, sem peso nem drogas', async () => {
    const m = mensagemSolicitacaoAutorizacao(dados({ tipo: 'radioterapia', oncologia: radio() }));
    const v = await validarNoXsd(m.bytes, esquemas);
    expect(v.erros).toEqual([]);
    expect(m.xml).toContain('<ans:solicitacaoRadioterapia>');
    expect(m.xml).toContain('<ans:doseTotal>5000</ans:doseTotal>');
    expect(m.xml).toContain('<ans:diagnosticoImagem>1</ans:diagnosticoImagem>');
    expect(m.xml).not.toContain('drogaSolicitada');
  });

  it('sem os dados oncológicos a mensagem é recusada', () => {
    expect(() => mensagemSolicitacaoAutorizacao(dados({ oncologia: null }))).toThrow(
      /dados oncológicos do pedido/,
    );
  });
});
