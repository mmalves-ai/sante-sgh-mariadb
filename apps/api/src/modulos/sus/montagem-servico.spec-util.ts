// A montagem de ponta a ponta com o serviço e a classificação do serviço automático (F7, 06-SUS linha 61), comum ao
// teste unitário (regras em memória) e ao contrato de efeito (regras gravadas no MariaDB e lidas pela porta própria):
// a produção SUS SINTÉTICA da porta em memória vai à montagem do BPA (BPA-I no arquivo BPA-Mag), ao procedimento da APAC
// e à linha 03 do SISAIH01. Os códigos SIGTAP da massa podem ser trocados para cair no grupo sintético do teste.
import {
  type CabecalhoBpa,
  gerarArquivoBpa,
  gerarArquivoSisaih,
  LEIAUTE_BPA_MAG,
  LEIAUTE_SISAIH01,
  lerLinha,
  FIM_DE_LINHA,
  type RegrasDaCriticaSus,
} from '@sgh/dominio-faturamento';
import { aihParaArquivo, type AihMontada, servicoDaAih } from './montagem-aih.js';
import { comServicoDoItem, montarBpaDaCompetencia, type ParametrosSus } from './montagem.js';
import { cnsSintetico, PortaSusMemoria } from './porta-memoria.js';
import type { DadosBpaLidos } from './porta.js';
import type { ItemAih } from './tipos.js';

/** Os códigos SIGTAP da massa: a consulta (id 9001, BPA-I), a hemodiálise (9005, APAC) e o ECG (9004, AIH). */
export interface CodigosDaMassa {
  readonly consulta: string;
  readonly apac: string;
  readonly ecg: string;
}

export const CODIGOS_DA_MASSA: CodigosDaMassa = {
  consulta: '0301010072',
  apac: '0305010107',
  ecg: '0211020036',
};

const CAB: CabecalhoBpa = {
  orgaoOrigem: 'HOSPITAL SINTETICO',
  siglaOrigem: 'HSINT',
  cnpj: '11222333000181',
  orgaoDestino: 'SECRETARIA MUNICIPAL DE SAUDE',
  indicadorDestino: 'M',
};

export function parametrosSinteticos(regras: RegrasDaCriticaSus | undefined): ParametrosSus {
  return {
    cnes: '3132471',
    conveniosSus: [1],
    conveniosParticular: [10],
    fontePadrao: 'plano-privado',
    fontePorConvenio: new Map([[10, 'particular-pf']]),
    habilitacoes: new Set<string>(),
    bpa: CAB,
    apac: { uf: '33' },
    ...(regras ? { regrasDaCritica: regras } : {}),
  };
}

/** A produção SUS sintética de setembro de 2026 com os códigos trocados pelos do teste. */
export async function dadosBpaSinteticos(c: CodigosDaMassa): Promise<DadosBpaLidos> {
  const dados = await new PortaSusMemoria().ler({ rede: 'r', hospital: 'pc' }, (l) =>
    l.dadosBpa({ inicio: '2026-09-01', fim: '2026-09-30' }, [1], []),
  );
  const troca = new Map([
    [9001, c.consulta],
    [9005, c.apac],
    [9004, c.ecg],
  ]);
  return {
    ...dados,
    procedimentos: dados.procedimentos.map((x) => ({ ...x, codigo: troca.get(x.id) ?? x.codigo })),
  };
}

export interface ServicoNaSaida {
  /** BPA-I da consulta, lido da linha 03 do BPA-Mag: [procedimento, serviço, classificação]. */
  readonly bpaI: readonly (readonly [string, string, string])[];
  /** O procedimento da APAC (hemodiálise) com o serviço automático. */
  readonly apac: { readonly servico: string | null; readonly classificacao: string | null };
  /** As linhas 03 do SISAIH01 (consulta e ECG da AIH): [procedimento, serviço, classificação]. */
  readonly aih: readonly (readonly [string, string, string])[];
}

/** Monta as três saídas com as regras dadas (do teste ou do banco) e devolve o serviço e a classificação de cada uma. */
export async function montarSaidasComServico(
  regras: RegrasDaCriticaSus | undefined,
  c: CodigosDaMassa = CODIGOS_DA_MASSA,
  caraterAih: '1' | '2' = '1',
): Promise<ServicoNaSaida> {
  const dados = await dadosBpaSinteticos(c);
  const p = parametrosSinteticos(regras);
  // BPA: a montagem inteira da competência e o arquivo BPA-Mag.
  const bpa = montarBpaDaCompetencia('202609', dados, p, []);
  const arquivoBpa = gerarArquivoBpa(
    '202609',
    '3132471',
    CAB,
    bpa.resultado.consolidado,
    bpa.resultado.individualizado,
    bpa.resultado.individualizado.length,
  );
  const bpaI = arquivoBpa.conteudo
    .split(FIM_DE_LINHA)
    .filter((l) => l.startsWith('03'))
    .map((l) => lerLinha(LEIAUTE_BPA_MAG, '03', l))
    .map((x) => [x['procedimento'] ?? '', x['servico'] ?? '', x['classificacao'] ?? ''] as const);
  // APAC: o mesmo passo que a montagem da APAC aplica ao procedimento (conta da ficha da hemodiálise).
  const idDoCodigo = new Map(dados.procedimentos.map((x) => [x.codigo, x.id]));
  const ficha = dados.atendimentos.find((a) => a.itens.some((i) => i.sigtap === 9005));
  const conta = ficha?.conta.conta ?? null;
  const onde = new Map(
    conta === null
      ? []
      : [[conta, { setor: ficha?.conta.setor ?? null, local: ficha?.conta.local ?? null, urgencia: false }]],
  );
  const proc = comServicoDoItem(regras, idDoCodigo, onde, { conta, codigo: c.apac }, c.apac);
  // AIH: a linha 03 do SISAIH01 pelo serviço automático da AIH montada.
  const linha = (procedimento: string, sequencia: number): ItemAih => ({
    tipo: 'secundario',
    procedimento,
    sigtap: idDoCodigo.get(procedimento) ?? null,
    quantidade: 1,
    cbo: '225125',
    item: null,
    tipoUti: null,
    opm: null,
    sequencia,
  });
  const montada = {
    aih: {
      id: 1,
      registro: 9001,
      numero: '3326100000011',
      dataAutorizacao: '2026-09-02',
      cnsAutorizador: cnsSintetico(881),
      carater: caraterAih === '2' ? '02' : '01',
      procedimentoSolicitado: '0303010010',
      procedimentoRealizado: null,
      cidPrincipal: 'I10',
      cidSecundario: null,
      prontuario: null,
      diariasUti: 0,
      diariasUtiAnterior: 0,
      permanencia: 3,
    },
    internacao: {
      entrada: '2026-09-01',
      alta: '2026-09-04',
      motivoSaida: 12,
      paciente: {
        cns: cnsSintetico(31),
        cpf: null,
        nome: 'PACIENTE SINTETICO DA AIH',
        nascimento: '1980-01-01',
        sexo: 'M',
        raca: 99,
        municipio: 330455,
        cep: null,
        logradouro: null,
        numero: null,
        complemento: null,
      },
    },
    especialidade: 3,
    ...(regras ? { servicoDoCodigo: servicoDaAih(regras, idDoCodigo, 1, caraterAih) } : {}),
  } as unknown as AihMontada;
  const paraArquivo = aihParaArquivo(montada, [linha(c.consulta, 1), linha(c.ecg, 2)], '0'.repeat(15));
  const sisaih = gerarArquivoSisaih('202609', '3132471', cnsSintetico(882), paraArquivo ? [paraArquivo] : []);
  const aih = sisaih.conteudo
    .split(FIM_DE_LINHA)
    .filter((l) => l.startsWith('03'))
    .map((l) => lerLinha(LEIAUTE_SISAIH01, '03', l))
    .map((x) => [x['procedimento'] ?? '', x['servico'] ?? '', x['classificacao'] ?? ''] as const);
  return {
    bpaI,
    apac: { servico: proc.servico ?? null, classificacao: proc.classificacao ?? null },
    aih,
  };
}
