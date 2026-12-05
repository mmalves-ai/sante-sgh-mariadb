import { describe, expect, it } from 'vitest';
import {
  acaoDosRegistrados,
  avaliarLimite,
  avaliarLimites,
  consumirSaldo,
  janelaDoLimite,
  limitesDoEvento,
  problemasDoLimite,
  repeticaoDoConsumo,
  type ConsumoLimiteRegistrado,
  type EventoLimite,
  type RegraLimiteUtilizacao,
} from './limite-utilizacao.js';

const base: RegraLimiteUtilizacao = {
  abrangencia: 'procedimento',
  procedimento: 10,
  grupo: null,
  especialidade: null,
  grupoCarencia: null,
  plano: null,
  contrato: null,
  prestador: null,
  tipo: 'quantidade',
  quantidadeMaxima: 2,
  valorMaximo: null,
  periodoQuantidade: 1,
  periodoUnidade: 'ano',
  consideraMesAtendimento: false,
  reiniciaAniversarioContrato: false,
  acaoExcedente: 'bloquear',
  inicio: '2026-01-01',
  fim: null,
};
const evento: EventoLimite = {
  data: '2026-06-10',
  procedimento: 10,
  grupo: 3,
  especialidade: 7,
  grupoCarencia: null,
  plano: 1,
  contrato: 5,
  prestador: 9,
};
const contrato = { inicio: '2025-03-15', fim: null };

describe('limite de utilização por período (C2-116)', () => {
  it('valida o cadastro', () => {
    expect(problemasDoLimite(base)).toEqual([]);
    expect(problemasDoLimite({ ...base, procedimento: null })).toEqual(
      expect.arrayContaining(['limite-sem-alvo', 'limite-sem-procedimento']),
    );
    expect(problemasDoLimite({ ...base, tipo: 'valor' })).toContain('limite-valor-invalido');
    expect(problemasDoLimite({ ...base, periodoQuantidade: 0 })).toContain('limite-periodo-invalido');
    expect(problemasDoLimite({ ...base, fim: '2025-12-31' })).toContain('limite-fim-invalido');
  });

  it('calcula a janela corrida, civil, pelo aniversário e pela vigência', () => {
    expect(
      janelaDoLimite({ ...base, periodoUnidade: 'dia', periodoQuantidade: 30 }, '2026-03-10', contrato),
    ).toEqual({
      inicio: '2026-02-09',
      fim: '2026-03-10',
    });
    expect(janelaDoLimite({ ...base, periodoUnidade: 'mes' }, '2026-03-10', contrato)).toEqual({
      inicio: '2026-02-11',
      fim: '2026-03-10',
    });
    expect(
      janelaDoLimite(
        { ...base, periodoUnidade: 'mes', periodoQuantidade: 3, consideraMesAtendimento: true },
        '2026-03-10',
        contrato,
      ),
    ).toEqual({ inicio: '2026-01-01', fim: '2026-03-31' });
    expect(janelaDoLimite({ ...base, consideraMesAtendimento: true }, '2026-03-10', contrato)).toEqual({
      inicio: '2026-01-01',
      fim: '2026-12-31',
    });
    expect(janelaDoLimite({ ...base, reiniciaAniversarioContrato: true }, '2026-03-10', contrato)).toEqual({
      inicio: '2025-03-15',
      fim: '2026-03-14',
    });
    expect(janelaDoLimite({ ...base, reiniciaAniversarioContrato: true }, '2026-03-20', contrato)).toEqual({
      inicio: '2026-03-15',
      fim: '2027-03-14',
    });
    expect(janelaDoLimite({ ...base, periodoUnidade: 'vigencia_contrato' }, '2026-03-20', contrato)).toEqual({
      inicio: '2025-03-15',
      fim: '9999-12-31',
    });
  });

  it('escolhe os limites do evento, o do contrato prevalece no mesmo alvo', () => {
    const geral = { ...base, id: 1 };
    const doPlano = { ...base, id: 2, plano: 1 };
    const doContrato = { ...base, id: 3, contrato: 5 };
    const outroContrato = { ...base, id: 4, contrato: 6 };
    const doGrupo = {
      ...base,
      id: 5,
      abrangencia: 'grupo_procedimento' as const,
      procedimento: null,
      grupo: 3,
    };
    const vencido = {
      ...base,
      id: 6,
      abrangencia: 'especialidade' as const,
      especialidade: 7,
      fim: '2026-05-31',
    };
    const ids = limitesDoEvento([geral, doPlano, doContrato, outroContrato, doGrupo, vencido], evento).map(
      (r) => r.id,
    );
    expect(ids.sort()).toEqual([3, 5]);
  });

  it('avalia o pedido: dentro, bloqueio, alerta e auditoria', () => {
    expect(avaliarLimite(base, { quantidade: 1, valor: 0 }, { quantidade: 1, valor: 80 })).toMatchObject({
      situacao: 'dentro',
      permitido: true,
      acao: null,
      saldoAntes: 1,
      excedente: 0,
      consumoDepois: { quantidade: 2, valor: 80 },
    });
    expect(avaliarLimite(base, { quantidade: 2, valor: 0 }, { quantidade: 1, valor: 80 })).toMatchObject({
      situacao: 'excedido',
      permitido: false,
      acao: 'bloquear',
      excedente: 1,
    });
    const porValor = {
      ...base,
      tipo: 'valor' as const,
      quantidadeMaxima: null,
      valorMaximo: 500,
      acaoExcedente: 'alertar' as const,
    };
    expect(
      avaliarLimite(porValor, { quantidade: 3, valor: 450 }, { quantidade: 1, valor: 80.5 }),
    ).toMatchObject({
      permitido: true,
      acao: 'alertar',
      saldoAntes: 50,
      excedente: 30.5,
    });
    const geral = avaliarLimites(
      [
        { regra: porValor, consumo: { quantidade: 3, valor: 450 } },
        {
          regra: { ...base, acaoExcedente: 'auditar' } as RegraLimiteUtilizacao,
          consumo: { quantidade: 2, valor: 0 },
        },
      ],
      { quantidade: 1, valor: 80 },
    );
    expect(geral).toMatchObject({ permitido: true, acao: 'auditar' });
    expect(avaliarLimites([], { quantidade: 1, valor: 1 })).toMatchObject({ permitido: true, acao: null });
  });

  it('consome o saldo e recusa consumo negativo', () => {
    expect(
      consumirSaldo({ quantidadeUtilizada: 1, valorAcumulado: 10.1 }, { quantidade: 1, valor: 0.2 }),
    ).toEqual({
      quantidadeUtilizada: 2,
      valorAcumulado: 10.3,
    });
    expect(() =>
      consumirSaldo({ quantidadeUtilizada: 0, valorAcumulado: 0 }, { quantidade: -1, valor: 0 }),
    ).toThrow();
  });
});

describe('consumo idempotente por evento (a mesma guia ou o mesmo pedido consome uma vez)', () => {
  const reg = (x: Partial<ConsumoLimiteRegistrado> = {}): ConsumoLimiteRegistrado => ({
    limite: 1,
    data: '2026-03-10',
    quantidade: 2,
    valor: 0,
    guiaContaRecebida: 7,
    pedidoAutorizacao: null,
    situacao: 'dentro',
    acaoExcedente: null,
    ...x,
  });
  const ev = { data: '2026-03-10', quantidade: 2, valor: 0, guiaContaRecebida: 7, pedidoAutorizacao: null };

  it('novo sem registro, ou sem guia nem pedido', () => {
    expect(repeticaoDoConsumo([], ev)).toBe('novo');
    expect(repeticaoDoConsumo([reg({ guiaContaRecebida: 8 })], ev)).toBe('novo');
    expect(repeticaoDoConsumo([reg()], { ...ev, guiaContaRecebida: null })).toBe('novo');
  });

  it('repetido quando a mesma guia volta com os mesmos dados (em todo limite registrado)', () => {
    expect(
      repeticaoDoConsumo([reg(), reg({ limite: 2, situacao: 'excedido', acaoExcedente: 'alertar' })], ev),
    ).toBe('repetido');
    expect(
      repeticaoDoConsumo([reg({ guiaContaRecebida: null, pedidoAutorizacao: 5 })], {
        ...ev,
        guiaContaRecebida: null,
        pedidoAutorizacao: 5,
      }),
    ).toBe('repetido');
  });

  it('divergente quando a guia ou o pedido já consumiram com outros dados', () => {
    expect(repeticaoDoConsumo([reg()], { ...ev, quantidade: 3 })).toBe('divergente');
    expect(repeticaoDoConsumo([reg()], { ...ev, data: '2026-03-11' })).toBe('divergente');
    expect(repeticaoDoConsumo([reg({ pedidoAutorizacao: 5 })], ev)).toBe('divergente');
    expect(
      repeticaoDoConsumo([reg({ guiaContaRecebida: null, pedidoAutorizacao: 5 })], {
        ...ev,
        pedidoAutorizacao: 5,
      }),
    ).toBe('divergente');
  });

  it('a ação do repetido é a mais forte registrada', () => {
    expect(acaoDosRegistrados([reg()])).toBeNull();
    expect(
      acaoDosRegistrados([
        reg({ situacao: 'excedido', acaoExcedente: 'alertar' }),
        reg({ limite: 2, situacao: 'excedido', acaoExcedente: 'auditar' }),
      ]),
    ).toBe('auditar');
  });
});
