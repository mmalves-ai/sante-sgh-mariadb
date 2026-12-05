// P10-08a: o plano de lançamento da coparticipação e da franquia a partir da conta médica recebida (regra pura).
import { describe, expect, it } from 'vitest';
import {
  chaveEventoConta,
  consumosDaConta,
  destinoDaCoparticipacao,
  diasDeInternacao,
  type GuiaContaCobranca,
  type ItemContaCobranca,
  liberadoDoItem,
  pagadorDaCobranca,
  planoCobrancaDaConta,
  problemasDaContaParaCobranca,
} from './coparticipacao-conta.js';

const guia = (x: Partial<GuiaContaCobranca> = {}): GuiaContaCobranca => ({
  guia: 10,
  numero: 'G1',
  beneficiario: 7,
  contrato: 3,
  contratacao: 'individual_familiar',
  titular: null,
  tipoGuia: 2,
  regime: 4,
  prestador: 9,
  inicio: '2026-10-05',
  fim: '2026-10-05',
  internacao: false,
  ...x,
});
const item = (x: Partial<ItemContaCobranca> = {}): ItemContaCobranca => ({
  item: 100,
  guia: 10,
  descricao: 'CONSULTA',
  data: '2026-10-05',
  apresentado: 200,
  glosado: 0,
  liberado: null,
  procedimento: 55,
  grupo: null,
  ...x,
});

describe('situação da conta', () => {
  it('só a conta analisada ou paga gera cobrança', () => {
    expect(problemasDaContaParaCobranca('analisada')).toEqual([]);
    expect(problemasDaContaParaCobranca('paga')).toEqual([]);
    expect(problemasDaContaParaCobranca('recebida')).toEqual(['conta-nao-analisada']);
    expect(problemasDaContaParaCobranca('devolvida')).toEqual(['conta-nao-analisada']);
  });
});

describe('valores do evento', () => {
  it('liberado gravado prevalece; sem ele, apresentado menos glosado, nunca negativo', () => {
    expect(liberadoDoItem({ apresentado: 200, glosado: 50, liberado: null })).toBe(150);
    expect(liberadoDoItem({ apresentado: 200, glosado: 50, liberado: 120 })).toBe(120);
    expect(liberadoDoItem({ apresentado: 10, glosado: 30, liberado: null })).toBe(0);
    expect(liberadoDoItem({ apresentado: 0.3, glosado: 0.1, liberado: null })).toBe(0.2);
  });
  it('dias de internação: saída menos entrada; o mesmo dia conta 1', () => {
    expect(diasDeInternacao('2026-10-01', '2026-10-04')).toBe(3);
    expect(diasDeInternacao('2026-10-01', '2026-10-01')).toBe(1);
  });
});

describe('plano de lançamento da conta', () => {
  it('coparticipação por item com o escopo do evento e franquia pela soma liberada da guia', () => {
    const p = planoCobrancaDaConta(
      [guia()],
      [item(), item({ item: 101, glosado: 50, procedimento: null, grupo: 8 })],
      new Set(),
    );
    expect(p.jaLancados).toBe(0);
    expect(p.eventos.map((e) => [e.tipo, e.chave, e.valor])).toEqual([
      ['coparticipacao', 'coparticipacao:i100', 200],
      ['coparticipacao', 'coparticipacao:i101', 150],
      ['franquia', 'franquia:g10', 350],
    ]);
    expect(p.eventos[0]!.escopo).toEqual({ procedimento: 55, grupo: null, tipoGuia: 2, regime: 4 });
    expect(p.eventos[1]!.escopo).toEqual({ procedimento: null, grupo: 8, tipoGuia: 2, regime: 4 });
    expect(p.eventos[2]!.escopo).toEqual({ procedimento: null, grupo: null, tipoGuia: 2, regime: 4 });
    expect(p.eventos[2]!.diasInternacao).toBeNull();
  });
  it('idempotente: o evento já lançado sai do plano e conta em jaLancados', () => {
    const lancadas = new Set([
      chaveEventoConta('coparticipacao', 10, 100),
      chaveEventoConta('franquia', 10, null),
    ]);
    const p = planoCobrancaDaConta([guia()], [item()], lancadas);
    expect(p.eventos).toEqual([]);
    expect(p.jaLancados).toBe(2);
  });
  it('guia sem beneficiário e item sem valor liberado não geram cobrança (sem presumir)', () => {
    const p = planoCobrancaDaConta(
      [guia(), guia({ guia: 11, beneficiario: null, contrato: null })],
      [item({ glosado: 200 }), item({ item: 102, guia: 11 })],
      new Set(),
    );
    expect(p.eventos).toEqual([]);
    expect(p.ignorados).toEqual([
      { guia: 10, item: 100, motivo: 'sem-valor-liberado' },
      { guia: 11, item: null, motivo: 'sem-beneficiario' },
    ]);
  });
  it('contratação não classificada: a guia vai para os ignorados com o motivo, sem presumir individual', () => {
    const p = planoCobrancaDaConta([guia({ contratacao: null })], [item()], new Set());
    expect(p.eventos).toEqual([]);
    expect(p.ignorados).toEqual([{ guia: 10, item: null, motivo: 'contratacao-nao-classificada' }]);
  });
  it('o pagador: o titular no individual ou familiar (o próprio beneficiário sem titular); nulo no coletivo', () => {
    expect(pagadorDaCobranca('individual_familiar', 7, 5)).toBe(5);
    expect(pagadorDaCobranca('individual_familiar', 7, null)).toBe(7);
    expect(pagadorDaCobranca('coletivo_empresarial', 7, 5)).toBeNull();
    expect(pagadorDaCobranca('coletivo_adesao', 7, null)).toBeNull();
    const ind = planoCobrancaDaConta([guia({ titular: 5 })], [item()], new Set());
    expect(ind.eventos.map((e) => [e.tipo, e.pagador])).toEqual([
      ['coparticipacao', 5],
      ['franquia', 5],
    ]);
    const col = planoCobrancaDaConta(
      [guia({ contratacao: 'coletivo_adesao', titular: 5 })],
      [item()],
      new Set(),
    );
    expect(col.eventos.every((e) => e.pagador === null)).toBe(true);
  });
  it('a franquia da guia de internação leva os dias internados', () => {
    const p = planoCobrancaDaConta([guia({ internacao: true, fim: '2026-10-09' })], [item()], new Set());
    expect(p.eventos.find((e) => e.tipo === 'franquia')!.diasInternacao).toBe(4);
  });
});

describe('destino do cálculo da coparticipação', () => {
  it('lança, registra o teto atingido, ou nada quando sem regra ou zero', () => {
    expect(destinoDaCoparticipacao({ calculado: 60, valor: 60, limitadoPor: null })).toBe('lancar');
    expect(destinoDaCoparticipacao({ calculado: 60, valor: 25, limitadoPor: 'mensal' })).toBe('lancar');
    expect(destinoDaCoparticipacao({ calculado: 60, valor: 0, limitadoPor: 'mensal' })).toBe('teto');
    expect(destinoDaCoparticipacao({ calculado: null, valor: null, limitadoPor: null })).toBe('sem-regra');
    expect(destinoDaCoparticipacao({ calculado: 0, valor: 0, limitadoPor: null })).toBe('zero');
  });
});

describe('consumo do limite de utilização da conta', () => {
  it('um consumo por guia: quantidade 1, o valor liberado e o procedimento só quando único', () => {
    const c = consumosDaConta(
      [guia(), guia({ guia: 11, numero: 'G2' }), guia({ guia: 12, beneficiario: null })],
      [
        item(),
        item({ item: 101, apresentado: 50 }),
        item({ item: 102, guia: 11, procedimento: 55 }),
        item({ item: 103, guia: 11, procedimento: 56 }),
        item({ item: 104, guia: 12 }),
      ],
    );
    expect(c.map((x) => [x.guiaContaRecebida, x.quantidade, x.valor, x.procedimento])).toEqual([
      [10, 1, 250, 55],
      [11, 1, 400, null],
    ]);
    expect(c[0]).toMatchObject({
      beneficiario: 7,
      prestador: 9,
      data: '2026-10-05',
      pedidoAutorizacao: null,
    });
  });
});
