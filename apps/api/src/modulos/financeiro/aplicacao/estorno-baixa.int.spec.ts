// 07-FIN: contrato de efeito do estorno da baixa manual (a pagar e a receber) e do cancelamento do título da conta,
// contra o MariaDB real (massa SINTÉTICA "L0207"). O estorno devolve parcela, título e saldo da conta bancária ao que
// eram, sem apagar nada; a conta do paciente com título ativo não reabre, e reabre depois que o título é cancelado.
import { randomUUID } from 'node:crypto';
import type { ContextoNucleo, Operacao, ResultadoOperacao } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { reabrirConta } from '../../faturamento/operacoes.js';
import { versaoTexto } from '../../faturamento/esquemas.js';
import {
  OPERACOES_ESTORNO_BAIXA,
  pagamentosDaParcela,
  recebimentosDoTitulo,
} from '../estorno-baixa-propria.js';
import { PortaFinanceiroPropria } from '../porta-propria.js';
import { OPERACOES_RENEGOCIACAO } from '../renegociacao-propria.js';
import {
  CLIENTE,
  codigoDaGravacao,
  limparMassa,
  type MassaFinanceiro,
  montarMassa,
  SEM_BANCO,
  tituloDaMassa,
} from './massa-banco.spec-util.js';

const op = (c: ContextoNucleo) => ({ ...c, chaveIdempotencia: `t0207-eb-${randomUUID()}` });
const trilha = {
  estabelecimento: null,
  usuario: null,
  acao: 'operacao' as const,
  entidade: 'titulo_pagar',
  entidadeId: 0,
  correlacao: null,
};
const HOJE = new Date().toISOString().slice(0, 10);

describe.skipIf(SEM_BANCO)('estorno da baixa manual e cancelamento do título da conta (MariaDB)', () => {
  let m: MassaFinanceiro;
  let porta: PortaFinanceiroPropria;
  const uma = (sql: string, p: unknown[]) =>
    m.nucleo.lerSomente({ cliente: CLIENTE, correlacao: 'eb-02-07' }, (l) => l.uma(sql, p));
  const parcelaLida = async (id: number) => {
    const r = await uma(
      `SELECT p.situacao, p.saldo, p.valor_pago, p.valor_desconto, p.valor_juros, p.valor_multa, p.valor_acrescimo,
              p.quitada_em, t.situacao AS titulo FROM parcela_pagar p JOIN titulo_pagar t ON t.id = p.titulo_pagar_id
        WHERE p.id = ?`,
      [id],
    );
    return {
      situacao: String(r?.['situacao']),
      saldo: Number(r?.['saldo']),
      pago: Number(r?.['valor_pago']),
      desconto: Number(r?.['valor_desconto']),
      juros: Number(r?.['valor_juros']),
      multa: Number(r?.['valor_multa']),
      acrescimo: Number(r?.['valor_acrescimo']),
      quitada: r?.['quitada_em'] !== null && r?.['quitada_em'] !== undefined,
      titulo: String(r?.['titulo']),
    };
  };
  const tituloAprovado = async (documento: number, valor: number) => {
    const c = m.ctx(m.lanca);
    const t = await porta.executar(
      c,
      'financeiro.criarTituloPagar',
      tituloDaMassa(m, documento, valor),
      op(c),
    );
    const parcela = Number(t.resultado['titulo']);
    await porta.gravarSgh(op(m.ctx(m.aprova)), trilha, (g) =>
      g.aprovarTitulo({ titulo: parcela, observacao: '', usuario: 'x', temPermissao: () => true }),
    );
    return parcela;
  };
  const pagar = (parcela: number, valores: Record<string, number> = {}) =>
    porta.executar(
      m.ctx(m.paga),
      'financeiro.baixarTitulo',
      {
        cenario: 'pagar',
        titulos: [{ titulo: parcela, versao: null, ...valores }],
        conta: m.contaA,
        dataPagamento: HOJE,
        formaPagamento: 1,
        porBordero: false,
      },
      op(m.ctx(m.paga)),
    );

  const rodar = (o: Operacao<never, ResultadoOperacao>, entrada: unknown, u: number, est?: number) =>
    m.nucleo.criarExecutor().executar(o as never, CLIENTE, entrada, op(m.ctx(u, est)) as never);
  const estornar = (nome: keyof typeof OPERACOES_ESTORNO_BAIXA, entrada: unknown, u = m.paga, est?: number) =>
    rodar(OPERACOES_ESTORNO_BAIXA[nome] as never, entrada, u, est);
  /** O saldo da conta pelos movimentos ativos: crédito soma, débito subtrai. */
  const saldoDaConta = async () =>
    Number(
      (
        await uma(
          `SELECT COALESCE(SUM(IF(natureza = 'credito', valor, -valor)), 0) AS s FROM movimento_bancario
            WHERE conta_bancaria_id = ? AND situacao = 'ativo' AND excluido_em IS NULL`,
          [m.contaA],
        )
      )?.['s'],
    );
  const baixas = (parcela: number) =>
    m.nucleo.lerSomente({ cliente: CLIENTE, correlacao: 'eb-02-07' }, (l) =>
      pagamentosDaParcela(l, m.est, parcela),
    );
  const MOTIVO = 'Lançado por engano';

  beforeAll(async () => {
    m = await montarMassa();
    porta = new PortaFinanceiroPropria(m.nucleo);
    await porta.gravarSgh(op(m.ctx(m.lanca)), trilha, (g) =>
      g.salvarFaixa({
        id: null,
        centroCusto: null,
        tipoCredor: null,
        valorDe: 0,
        valorAte: null,
        aprovacoes: 1,
        permissao: 'financeiro.tituloPagar.aprovar',
        vigenciaInicio: '2000-01-01',
        vigenciaFim: null,
        ativa: true,
        usuario: 'x',
      }),
    );
  }, 180_000);

  afterAll(async () => {
    if (m) {
      await limparMassa(m.nucleo, [m.est, m.outroEst]);
      await m.nucleo.encerrar();
    }
  });

  it('pagar: o estorno devolve o saldo do título e da conta; repetir e outro estabelecimento são recusados', async () => {
    const p = await tituloAprovado(965001, 1000);
    const antes = { parcela: await parcelaLida(p), conta: await saldoDaConta() };
    await pagar(p, { valorPago: 400.55, desconto: 30, juros: 10 });
    const parcial = await parcelaLida(p);
    // 400,55 + 30 de desconto - 10 de juros = 420,55 liquidados; ficam 579,45.
    expect(parcial.saldo).toBe(579.45);
    await pagar(p);
    expect(await parcelaLida(p)).toMatchObject({ situacao: 'paga', saldo: 0, titulo: 'pago' });
    expect(await saldoDaConta()).toBeCloseTo(antes.conta - 400.55 - 579.45, 2);
    const [segunda, primeira] = await baixas(p);
    expect([segunda!.valor, primeira!.valor, segunda!.estornavel]).toEqual([579.45, 400.55, true]);

    expect(
      await codigoDaGravacao(
        estornar('financeiro.estornarPagamento', { baixa: segunda!.id, motivo: MOTIVO }, m.paga, m.outroEst),
      ),
    ).toBe('baixa-inexistente');
    await estornar('financeiro.estornarPagamento', { baixa: segunda!.id, motivo: MOTIVO });
    expect(await parcelaLida(p)).toEqual(parcial);
    expect(await saldoDaConta()).toBeCloseTo(antes.conta - 400.55, 2);
    expect(
      await codigoDaGravacao(
        estornar('financeiro.estornarPagamento', { baixa: segunda!.id, motivo: MOTIVO }),
      ),
    ).toBe('baixa-estornada');
    await estornar('financeiro.estornarPagamento', { baixa: primeira!.id, motivo: MOTIVO });
    expect(await parcelaLida(p)).toEqual(antes.parcela);
    expect(await saldoDaConta()).toBeCloseTo(antes.conta, 2);
    expect((await baixas(p)).map((b) => [b.situacao, b.motivoEstorno, b.estornavel])).toEqual([
      ['estornada', MOTIVO, false],
      ['estornada', MOTIVO, false],
    ]);
  });

  it('receber: a conta com título não reabre; estornado o recebimento e cancelado o título, reabre', async () => {
    const conta = m.contasHospitalares[2]!;
    const c = m.ctx(m.lanca);
    const criado = await porta.executar(
      c,
      'financeiro.criarTituloReceber',
      { contas: [{ conta, versao: null }], vencimento: HOJE, documento: 965_002, referente: '' },
      op(c),
    );
    const titulo = Number(criado.resultado['titulo']);
    const lido = async () => {
      const r = await uma(
        `SELECT t.situacao, t.valor_recebido, p.saldo, p.situacao AS parcela FROM titulo_receber t
           JOIN parcela_receber p ON p.titulo_receber_id = t.id WHERE t.id = ?`,
        [titulo],
      );
      return [r?.['situacao'], Number(r?.['valor_recebido']), Number(r?.['saldo']), r?.['parcela']];
    };
    const reabrir = async () => {
      const v = await uma('SELECT versao FROM conta_hospitalar WHERE id = ?', [conta]);
      return codigoDaGravacao(
        rodar(
          reabrirConta as never,
          { conta, versao: versaoTexto(Number(v?.['versao'])), motivo: 'Corrigir o item cobrado a mais' },
          m.lanca,
        ),
      );
    };
    expect(await lido()).toEqual(['aberto', 0, 1000.55, 'aberta']);
    expect(await reabrir()).toBe('conta-com-titulo');

    const saldo = await saldoDaConta();
    await porta.executar(
      m.ctx(m.paga),
      'financeiro.baixarTitulo',
      {
        cenario: 'receber',
        titulo,
        versao: null,
        conta: m.contaA,
        dataRecebimento: HOJE,
        valorRecebido: 500.5,
        formaPagamento: 1,
        motivo: 'Baixa de teste',
      },
      op(m.ctx(m.paga)),
    );
    expect(await lido()).toEqual(['recebido_parcial', 500.5, 500.05, 'parcial']);
    expect(await saldoDaConta()).toBeCloseTo(saldo + 500.5, 2);
    expect(
      await codigoDaGravacao(
        estornar('financeiro.cancelarTituloReceber', { titulo, motivo: MOTIVO }, m.lanca),
      ),
    ).toBe('titulo-movimentado');
    const [r] = await m.nucleo.lerSomente({ cliente: CLIENTE, correlacao: 'eb-02-07' }, (l) =>
      recebimentosDoTitulo(l, m.est, titulo),
    );
    expect([r!.valor, r!.estornavel]).toEqual([500.5, true]);
    await estornar('financeiro.estornarRecebimento', { recebimento: r!.id, motivo: MOTIVO });
    expect(await lido()).toEqual(['aberto', 0, 1000.55, 'aberta']);
    expect(await saldoDaConta()).toBeCloseTo(saldo, 2);

    await estornar('financeiro.cancelarTituloReceber', { titulo, motivo: MOTIVO }, m.lanca);
    expect(await lido()).toEqual(['cancelado', 0, 0, 'cancelada']);
    expect(await reabrir()).toBe('gravou');
  });

  it('receber: com o saldo num acordo, o recebimento não se estorna nem o título se cancela até desfazer o acordo', async () => {
    const c = m.ctx(m.lanca);
    const criado = await porta.executar(
      c,
      'financeiro.criarTituloReceber',
      {
        contas: [{ conta: m.contasHospitalares[1]!, versao: null }],
        vencimento: HOJE,
        documento: 965_003,
        referente: '',
      },
      op(c),
    );
    const titulo = Number(criado.resultado['titulo']);
    const lido = async () => {
      const r = await uma(
        `SELECT t.situacao, t.valor_recebido, t.valor_liquido, p.id, p.saldo, p.situacao AS parcela
           FROM titulo_receber t JOIN parcela_receber p ON p.titulo_receber_id = t.id WHERE t.id = ?`,
        [titulo],
      );
      return {
        titulo: r?.['situacao'],
        recebido: Number(r?.['valor_recebido']),
        valor: Number(r?.['valor_liquido']),
        saldo: Number(r?.['saldo']),
        parcela: r?.['parcela'],
        idParcela: Number(r?.['id']),
      };
    };
    const { valor, idParcela } = await lido();
    const renegociar = () =>
      rodar(
        OPERACOES_RENEGOCIACAO['financeiro.renegociarTitulosReceber'] as never,
        { titulos: [titulo], quantidadeParcelas: 2, primeiroVencimento: HOJE },
        m.lanca,
      );
    const desfazer = (renegociacao: unknown) =>
      rodar(
        OPERACOES_RENEGOCIACAO['financeiro.desfazerRenegociacaoReceber'] as never,
        { renegociacao: Number(renegociacao), motivo: MOTIVO },
        m.lanca,
      );
    await porta.executar(
      m.ctx(m.paga),
      'financeiro.baixarTitulo',
      {
        cenario: 'receber',
        titulo,
        versao: null,
        conta: m.contaA,
        dataRecebimento: HOJE,
        valorRecebido: 50.1,
        formaPagamento: 1,
        motivo: 'Baixa de teste',
      },
      op(m.ctx(m.paga)),
    );
    const [r] = await m.nucleo.lerSomente({ cliente: CLIENTE, correlacao: 'eb-02-07' }, (l) =>
      recebimentosDoTitulo(l, m.est, titulo),
    );
    const estorno = () => estornar('financeiro.estornarRecebimento', { recebimento: r!.id, motivo: MOTIVO });
    const cancelar = () => estornar('financeiro.cancelarTituloReceber', { titulo, motivo: MOTIVO }, m.lanca);
    const restante = Math.round((valor - 50.1) * 100) / 100;
    const conta = await saldoDaConta();

    const acordo = await renegociar();
    expect(await codigoDaGravacao(estorno())).toBe('titulo-renegociado');
    expect(await lido()).toMatchObject({ titulo: 'renegociado', recebido: 50.1, saldo: 0 });
    expect(await saldoDaConta()).toBeCloseTo(conta, 2);

    // Desfeito o acordo, o saldo levado volta inteiro e o estorno segue.
    await desfazer(acordo.resultado['renegociacao']);
    expect(await lido()).toMatchObject({ titulo: 'recebido_parcial', saldo: restante, parcela: 'parcial' });

    // Parcela em protesto ou dada como perda também não volta a "aberta" pelo estorno.
    const situar = (tabela: string, id: number, situacao: string) =>
      m.nucleo.escrever({ cliente: CLIENTE, correlacao: 'eb-02-07' }, (e) =>
        e.executar(`UPDATE ${tabela} SET situacao = ? WHERE id = ?`, [situacao, id]),
      );
    for (const situacao of ['protestada', 'perdida']) {
      await situar('parcela_receber', idParcela, situacao);
      expect(await codigoDaGravacao(estorno())).toBe('parcela-encerrada');
    }
    await situar('parcela_receber', idParcela, 'parcial');
    await estorno();
    expect(await lido()).toMatchObject({ titulo: 'aberto', recebido: 0, saldo: valor, parcela: 'aberta' });

    // Título reaberto por engano com o acordo ainda ativo (gravação antiga): o cancelamento é barrado pelo acordo.
    const outro = await renegociar();
    await situar('titulo_receber', titulo, 'aberto');
    expect(await codigoDaGravacao(cancelar())).toBe('titulo-amarrado');
    await desfazer(outro.resultado['renegociacao']);
    expect(await codigoDaGravacao(cancelar())).toBe('gravou');
  });
});
