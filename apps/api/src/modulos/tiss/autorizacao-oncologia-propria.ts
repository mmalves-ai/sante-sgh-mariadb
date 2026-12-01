// Dados oncológicos do pedido de autorização prévia (06-FAT linha 27, C2-081): entrada, gravação e leitura das tabelas
// solicitacao_autorizacao_oncologia e solicitacao_autorizacao_droga (migração 12_FAT/99zu_c12_c2081_dados_oncologicos).
// As regras (o que a quimioterapia e a radioterapia pedem, a montagem dos anexos da TISS) são do domínio
// (@sgh/dominio-faturamento, anexo-oncologico.ts); aqui só a entrada validada e o que fica no banco.
import {
  DIAGNOSTICOS_IMAGEM,
  type DadosOncologicos,
  ESTADIOS,
  FINALIDADES_TRATAMENTO,
  idadeNaData,
  METASTASES,
  NODULOS,
  superficieCorporal,
  TUMORES,
} from '@sgh/dominio-faturamento';
import type { Leitor, TxOperacao } from '@sgh/nucleo';
import { z } from 'zod';
import { num, numOuNull, txtOuNull } from '../../porta-estabelecimento-propria.js';

export const TABELAS_ONCOLOGIA = ['solicitacao_autorizacao_oncologia', 'solicitacao_autorizacao_droga'];

const data = z
  .string()
  .regex(/^\d{4}-\d{2}-\d{2}$/)
  .nullable()
  .default(null);
const texto = (n: number) => z.string().trim().max(n).nullable().default(null);
const inteiro = z.number().int().nullable().default(null);

export const esquemaOncologia = z
  .object({
    pesoKg: z.number().nullable().default(null),
    alturaCm: z.number().nullable().default(null),
    dataDiagnostico: data,
    estadio: z.enum(ESTADIOS).nullable().default(null),
    finalidade: z.enum(FINALIDADES_TRATAMENTO).nullable().default(null),
    ecog: inteiro,
    diagnosticoHistopatologico: texto(1000),
    informacoesRelevantes: texto(1000),
    tumor: z.enum(TUMORES).nullable().default(null),
    nodulo: z.enum(NODULOS).nullable().default(null),
    metastase: z.enum(METASTASES).nullable().default(null),
    linhaTratamento: inteiro,
    planoTerapeutico: texto(1000),
    numeroCiclos: inteiro,
    cicloAtual: inteiro,
    diasCicloAtual: inteiro,
    intervaloCiclos: inteiro,
    drogas: z
      .array(
        z
          .object({
            dataProvavel: z.string().trim(),
            codigoTabela: z.string().trim().max(2),
            codigo: z.string().trim().max(10),
            descricao: z.string().trim().max(150),
            dose: z.number(),
            unidadeMedida: z.string().trim().max(3),
            viaAdministracao: z.string().trim().max(2),
            frequencia: z.number().int(),
          })
          .strict(),
      )
      .max(30)
      .default([]),
    diagnosticoImagem: z.enum(DIAGNOSTICOS_IMAGEM).nullable().default(null),
    numeroCampos: inteiro,
    doseCampo: inteiro,
    doseTotal: inteiro,
    numeroDias: inteiro,
    dataPrevistaInicio: data,
    anterior: z
      .object({
        cirurgia: texto(40),
        dataCirurgia: data,
        areaIrradiada: texto(40),
        dataIrradiacao: data,
        quimioterapia: texto(40),
        dataQuimioterapia: data,
      })
      .strict()
      .nullable()
      .default(null),
    email: z.string().trim().email().max(60).nullable().default(null),
  })
  .strict();
export type EntradaOncologia = z.infer<typeof esquemaOncologia>;

/** O que a conferência do domínio recebe na criação (idade e sexo do cadastro só entram na montagem). */
export function oncologiaDaEntrada(e: EntradaOncologia): DadosOncologicos {
  return { ...e, idade: null, sexo: null };
}

/** Grava os dados oncológicos e as drogas do pedido recém-criado. */
export async function gravarOncologia(
  tx: TxOperacao,
  solicitacao: number,
  e: EntradaOncologia,
): Promise<void> {
  const a = e.anterior;
  await tx.incluir('solicitacao_autorizacao_oncologia', {
    solicitacao_autorizacao_id: solicitacao,
    peso_kg: e.pesoKg,
    altura_cm: e.alturaCm,
    data_diagnostico: e.dataDiagnostico,
    estadio: e.estadio,
    finalidade: e.finalidade,
    ecog: e.ecog,
    diagnostico_histopatologico: e.diagnosticoHistopatologico,
    informacoes_relevantes: e.informacoesRelevantes,
    tumor: e.tumor,
    nodulo: e.nodulo,
    metastase: e.metastase,
    linha_tratamento: e.linhaTratamento,
    plano_terapeutico: e.planoTerapeutico,
    numero_ciclos: e.numeroCiclos,
    ciclo_atual: e.cicloAtual,
    dias_ciclo_atual: e.diasCicloAtual,
    intervalo_ciclos_dias: e.intervaloCiclos,
    diagnostico_imagem: e.diagnosticoImagem,
    numero_campos: e.numeroCampos,
    dose_campo_cgy: e.doseCampo,
    dose_total_cgy: e.doseTotal,
    numero_dias: e.numeroDias,
    data_prevista_inicio: e.dataPrevistaInicio,
    cirurgia_anterior: a?.cirurgia ?? null,
    data_cirurgia_anterior: a?.dataCirurgia ?? null,
    area_irradiada_anterior: a?.areaIrradiada ?? null,
    data_irradiacao_anterior: a?.dataIrradiacao ?? null,
    quimioterapia_anterior: a?.quimioterapia ?? null,
    data_quimioterapia_anterior: a?.dataQuimioterapia ?? null,
    email_solicitante: e.email,
  });
  let seq = 0;
  for (const g of e.drogas)
    await tx.incluir('solicitacao_autorizacao_droga', {
      solicitacao_autorizacao_id: solicitacao,
      sequencia: ++seq,
      data_provavel: g.dataProvavel,
      codigo_tabela: g.codigoTabela,
      codigo: g.codigo,
      descricao: g.descricao,
      dose: g.dose,
      unidade_medida_codigo: g.unidadeMedida,
      via_administracao_codigo: g.viaAdministracao,
      frequencia: g.frequencia,
    });
}

const dia = (v: unknown): string | null =>
  v === null || v === undefined
    ? null
    : v instanceof Date
      ? v.toISOString().slice(0, 10)
      : String(v).slice(0, 10);
const dec = (v: unknown): number | null => (v === null || v === undefined ? null : Number(v));

type Consulta = Pick<Leitor, 'uma' | 'consultar'>;

/**
 * Os dados oncológicos do pedido, com a idade (na data informada) e o sexo do cadastro do paciente; nulo quando o
 * pedido não os tem. Sem dado presumido: sexo fora de masculino e feminino, ou nascimento ausente, fica nulo.
 */
export async function lerOncologia(
  l: Consulta,
  solicitacao: number,
  paciente: number,
  naData: string,
): Promise<(DadosOncologicos & { superficieCorporal: number | null }) | null> {
  const o = await l.uma(
    'SELECT * FROM solicitacao_autorizacao_oncologia WHERE solicitacao_autorizacao_id = ? AND excluido_em IS NULL',
    [solicitacao],
  );
  if (!o) return null;
  const drogas = (
    await l.consultar(
      'SELECT * FROM solicitacao_autorizacao_droga WHERE solicitacao_autorizacao_id = ? AND excluido_em IS NULL ORDER BY sequencia',
      [solicitacao],
    )
  ).map((g) => ({
    dataProvavel: dia(g['data_provavel']) ?? '',
    codigoTabela: String(g['codigo_tabela']),
    codigo: String(g['codigo']),
    descricao: String(g['descricao']),
    dose: Number(g['dose']),
    unidadeMedida: String(g['unidade_medida_codigo']),
    viaAdministracao: String(g['via_administracao_codigo']),
    frequencia: num(g['frequencia']),
  }));
  const pf = await l.uma(
    `SELECT pf.data_nascimento, sx.sigla FROM paciente p JOIN pessoa_fisica pf ON pf.id = p.pessoa_fisica_id
       LEFT JOIN sexo sx ON sx.id = pf.sexo_id WHERE p.id = ?`,
    [paciente],
  );
  const nascimento = dia(pf?.['data_nascimento']);
  const sigla = txtOuNull(pf?.['sigla']);
  const peso = dec(o['peso_kg']);
  const altura = dec(o['altura_cm']);
  const anteriorTxt = [
    'cirurgia_anterior',
    'data_cirurgia_anterior',
    'area_irradiada_anterior',
    'data_irradiacao_anterior',
    'quimioterapia_anterior',
    'data_quimioterapia_anterior',
  ].some((k) => o[k] !== null && o[k] !== undefined);
  return {
    idade: nascimento && naData ? idadeNaData(nascimento, naData) : null,
    sexo: sigla === 'M' ? 'masculino' : sigla === 'F' ? 'feminino' : null,
    pesoKg: peso,
    alturaCm: altura,
    superficieCorporal: peso && altura ? superficieCorporal(peso, altura) : null,
    dataDiagnostico: dia(o['data_diagnostico']),
    estadio: txtOuNull(o['estadio']) as DadosOncologicos['estadio'],
    finalidade: txtOuNull(o['finalidade']) as DadosOncologicos['finalidade'],
    ecog: numOuNull(o['ecog']),
    diagnosticoHistopatologico: txtOuNull(o['diagnostico_histopatologico']),
    informacoesRelevantes: txtOuNull(o['informacoes_relevantes']),
    tumor: txtOuNull(o['tumor']) as DadosOncologicos['tumor'],
    nodulo: txtOuNull(o['nodulo']) as DadosOncologicos['nodulo'],
    metastase: txtOuNull(o['metastase']) as DadosOncologicos['metastase'],
    linhaTratamento: numOuNull(o['linha_tratamento']),
    planoTerapeutico: txtOuNull(o['plano_terapeutico']),
    numeroCiclos: numOuNull(o['numero_ciclos']),
    cicloAtual: numOuNull(o['ciclo_atual']),
    diasCicloAtual: numOuNull(o['dias_ciclo_atual']),
    intervaloCiclos: numOuNull(o['intervalo_ciclos_dias']),
    drogas,
    diagnosticoImagem: txtOuNull(o['diagnostico_imagem']) as DadosOncologicos['diagnosticoImagem'],
    numeroCampos: numOuNull(o['numero_campos']),
    doseCampo: numOuNull(o['dose_campo_cgy']),
    doseTotal: numOuNull(o['dose_total_cgy']),
    numeroDias: numOuNull(o['numero_dias']),
    dataPrevistaInicio: dia(o['data_prevista_inicio']),
    anterior: anteriorTxt
      ? {
          cirurgia: txtOuNull(o['cirurgia_anterior']),
          dataCirurgia: dia(o['data_cirurgia_anterior']),
          areaIrradiada: txtOuNull(o['area_irradiada_anterior']),
          dataIrradiacao: dia(o['data_irradiacao_anterior']),
          quimioterapia: txtOuNull(o['quimioterapia_anterior']),
          dataQuimioterapia: dia(o['data_quimioterapia_anterior']),
        }
      : null,
    email: txtOuNull(o['email_solicitante']),
  };
}
