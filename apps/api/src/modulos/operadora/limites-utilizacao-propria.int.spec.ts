// P10-08 (F7, 08-SGO linha 98): contrato de efeito do limite de utilização por período no MariaDB real (cliente f22_o2,
// massa sintética "L0209"). A porta inclui o limite do produto (limite_utilizacao_periodo, trilha na mesma transação),
// recusa o cadastro sem alvo e o sobreposto sem gravar, consome dentro do limite (consumo_limite_utilizacao e o saldo
// mensal em saldo_utilizacao_beneficiario), recusa o excedente com 'bloquear' sem gravar nada, segue o excedente com
// 'alertar' marcado como excedido, mostra o saldo da janela e encerra pela vigência (a linha fica). O consumo é
// idempotente por evento: a mesma conta médica repetida devolve o registrado (repetido) sem somar, com outros dados é
// recusada, e a conta médica de outro estabelecimento ou de outro beneficiário é recusada sem gravar.
// SGH_NUCLEO_SEM_BANCO=1 pula.
import { NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import {
  CLIENTE,
  codigoDe,
  contexto,
  limparNegocio,
  type MassaOperadora,
  P,
  prepararMassa,
  SEM_BANCO,
  trilhaTela,
} from './infra/massa-operadora.spec-util.js';
import { type LimiteCadastro, PortaLimitesUtilizacaoPropria } from './limites-utilizacao-propria.js';

const DESC = `${P}-LIM`;
const DATA = '2026-03-10';

describe.skipIf(SEM_BANCO)('limite de utilização por período (MariaDB, cliente f22_o2)', () => {
  let nucleo: NucleoProprio;
  let porta: PortaLimitesUtilizacaoPropria;
  let m: MassaOperadora;
  let procedimento: number;
  const ler = (sql: string, p: unknown[] = []) =>
    nucleo.lerSomente({ cliente: CLIENTE, correlacao: 't-p10-08' }, (l) => l.consultar(sql, p));
  const limpar = () =>
    nucleo.escrever({ cliente: CLIENTE, correlacao: 't-p10-08-massa' }, async (e) => {
      const ids = `SELECT id FROM limite_utilizacao_periodo WHERE operadora_saude_id = ${Number(m.operadora)}`;
      await e.executar(
        `DELETE FROM consumo_limite_utilizacao WHERE limite_utilizacao_periodo_id IN (${ids})`,
        [],
      );
      await e.executar(
        `DELETE FROM saldo_utilizacao_beneficiario WHERE limite_utilizacao_periodo_id IN (${ids})`,
        [],
      );
      await e.executar('DELETE FROM limite_utilizacao_periodo WHERE operadora_saude_id = ?', [m.operadora]);
    });
  const trilha = (evento: string) => trilhaTela(m, 'limite_utilizacao_periodo', evento);
  const cadastro = (x: Partial<LimiteCadastro> = {}): LimiteCadastro => ({
    abrangencia: 'procedimento',
    procedimento,
    grupo: null,
    especialidade: null,
    grupoCarencia: null,
    plano: m.produto,
    contrato: null,
    prestador: null,
    tipo: 'quantidade',
    quantidadeMaxima: 2,
    valorMaximo: null,
    periodoQuantidade: 1,
    periodoUnidade: 'mes',
    consideraMesAtendimento: true,
    reiniciaAniversarioContrato: false,
    consideraPrestador: false,
    acaoExcedente: 'bloquear',
    inicio: '2020-01-01',
    fim: null,
    ...x,
  });
  const evento = (quantidade = 1) => ({
    beneficiario: m.beneficiario,
    data: DATA,
    procedimento,
    grupo: null,
    especialidade: null,
    grupoCarencia: null,
    prestador: null,
    quantidade,
    valor: 0,
    descricao: `${DESC} EVENTO SINTETICO`,
    guiaContaRecebida: null,
    pedidoAutorizacao: null,
  });
  const contar = async (tabela: string) =>
    Number(
      (
        await ler(
          `SELECT COUNT(*) AS n FROM ${tabela} WHERE limite_utilizacao_periodo_id IN
             (SELECT id FROM limite_utilizacao_periodo WHERE operadora_saude_id = ?)`,
          [m.operadora],
        )
      )[0]?.['n'],
    );
  /** Uma conta médica sintética (lote e guia) no estabelecimento e do beneficiário informados. */
  const guiaConta = (est: number, beneficiario: number, n: number) =>
    nucleo.escrever({ cliente: CLIENTE, correlacao: 't-p10-08-guia' }, async (e) => {
      const agora = new Date();
      const lote = await e.inserir(
        `INSERT INTO lote_conta_recebida (estabelecimento_id, operadora_saude_id, prestador_rede_id, numero_protocolo,
           numero_lote_prestador, tipo_guia, competencia, canal_envio, recebido_em, criado_em)
         VALUES (?, ?, ?, ?, ?, 'sp_sadt', '2026-04-01', 'digitacao', ?, ?)`,
        [est, m.operadora, m.prestador, `${P}-LIM-${n}-${Date.now() % 1_000_000}`, `${P}L${n}`, agora, agora],
      );
      return e.inserir(
        `INSERT INTO guia_conta_recebida (estabelecimento_id, lote_conta_recebida_id, ordem_lote, tipo_guia_plano_id,
           numero_guia_prestador, numero_carteira, prestador_rede_id, beneficiario_plano_id, inicio_atendimento,
           valor_apresentado, valor_glosado, situacao, criado_em)
         VALUES (?, ?, 1, ?, ?, 'C21020000', ?, ?, '2026-04-06 10:00:00', 0, 0, 'recebida', ?)`,
        [est, lote, m.tipoGuia, `${P}LIMG${n}`, m.prestador, beneficiario, agora],
      );
    });
  const recusada = async (p: Promise<unknown>) => {
    try {
      await p;
      return null;
    } catch (e) {
      return codigoDe(e);
    }
  };

  beforeAll(async () => {
    nucleo = new NucleoProprio();
    m = await prepararMassa(nucleo);
    // Os consumos citam a conta médica: saem antes dela.
    await limpar();
    await limparNegocio(nucleo, m);
    procedimento = Number(
      (await ler('SELECT MIN(id) AS id FROM item_faturavel WHERE excluido_em IS NULL'))[0]?.['id'],
    );
    porta = new PortaLimitesUtilizacaoPropria(nucleo, CLIENTE);
  }, 120_000);
  afterAll(async () => {
    if (m) {
      await limpar();
      await limparNegocio(nucleo, m);
    }
    await nucleo?.encerrar();
  });

  it('inclui o limite do produto com a trilha; recusa sem alvo e o sobreposto sem gravar', async () => {
    expect(procedimento).toBeGreaterThan(0);
    const g = await porta.incluir(
      contexto(m),
      m.operadora,
      cadastro(),
      trilha('operadora.limite-utilizacao.incluido'),
    );
    const [l] = await ler('SELECT * FROM limite_utilizacao_periodo WHERE id = ?', [g.id]);
    expect(l).toMatchObject({
      abrangencia: 'procedimento',
      tipo_limite: 'quantidade',
      acao_excedente: 'bloquear',
    });
    expect(Number(l?.['produto_plano_id'])).toBe(m.produto);
    const t = await ler(
      "SELECT COUNT(*) AS n FROM trilha_auditoria WHERE entidade = 'limite_utilizacao_periodo' AND entidade_id = ?",
      [String(g.id)],
    );
    expect(Number(t[0]?.['n'])).toBeGreaterThan(0);
    expect(
      await recusada(
        porta.incluir(
          contexto(m),
          m.operadora,
          cadastro({ procedimento: null }),
          trilha('operadora.limite-utilizacao.incluido'),
        ),
      ),
    ).toBe('limite-sem-alvo');
    expect(
      await recusada(
        porta.incluir(contexto(m), m.operadora, cadastro(), trilha('operadora.limite-utilizacao.incluido')),
      ),
    ).toBe('limite-sobreposto');
    expect(
      Number(
        (
          await ler('SELECT COUNT(*) AS n FROM limite_utilizacao_periodo WHERE operadora_saude_id = ?', [
            m.operadora,
          ])
        )[0]?.['n'],
      ),
    ).toBe(1);
  });

  it('consome dentro do limite, grava o consumo e o saldo mensal; o excedente bloqueado não grava', async () => {
    const r = await porta.consumir(contexto(m), evento(2), trilha('operadora.limite-utilizacao.consumido'));
    expect(r.permitido).toBe(true);
    expect(r.limites[0]).toMatchObject({
      situacao: 'dentro',
      janela: { inicio: '2026-03-01', fim: '2026-03-31' },
    });
    expect(await contar('consumo_limite_utilizacao')).toBe(1);
    const [s] = await ler(
      `SELECT quantidade_utilizada, ano, mes, tipo_controle FROM saldo_utilizacao_beneficiario
        WHERE beneficiario_plano_id = ? AND limite_utilizacao_periodo_id IS NOT NULL`,
      [m.beneficiario],
    );
    expect(s).toMatchObject({ ano: 2026, mes: 3, tipo_controle: 'limite_utilizacao' });
    expect(Number(s?.['quantidade_utilizada'])).toBe(2);

    const av = await porta.avaliar(contexto(m), evento(1));
    expect(av).toMatchObject({ permitido: false, acao: 'bloquear' });
    expect(
      await recusada(porta.consumir(contexto(m), evento(1), trilha('operadora.limite-utilizacao.consumido'))),
    ).toBe('limite-excedido');
    expect(await contar('consumo_limite_utilizacao')).toBe(1);

    const saldo = await porta.saldo(contexto(m), m.beneficiario, DATA);
    expect(saldo[0]).toMatchObject({ maximo: 2, consumido: 2, restante: 0, acaoExcedente: 'bloquear' });
    // Fora da janela (abril), o saldo volta inteiro.
    expect((await porta.saldo(contexto(m), m.beneficiario, '2026-04-02'))[0]).toMatchObject({
      consumido: 0,
      restante: 2,
    });
  });

  it('encerra o limite; um novo com alerta segue e marca o excedente', async () => {
    const [l] = await ler('SELECT id, versao FROM limite_utilizacao_periodo WHERE operadora_saude_id = ?', [
      m.operadora,
    ]);
    const g = await porta.encerrar(
      contexto(m),
      Number(l?.['id']),
      { versao: Number(l?.['versao']), fim: '2026-03-31' },
      trilha('operadora.limite-utilizacao.encerrado'),
    );
    expect(g.versao).toBe(Number(l?.['versao']) + 1);
    await porta.incluir(
      contexto(m),
      m.operadora,
      cadastro({ inicio: '2026-04-01', acaoExcedente: 'alertar', quantidadeMaxima: 1 }),
      trilha('operadora.limite-utilizacao.incluido'),
    );
    const e = { ...evento(2), data: '2026-04-05' };
    const r = await porta.consumir(contexto(m), e, trilha('operadora.limite-utilizacao.consumido'));
    expect(r).toMatchObject({ permitido: true, acao: 'alertar' });
    const [c] = await ler(
      `SELECT situacao, acao_excedente FROM consumo_limite_utilizacao
        WHERE beneficiario_plano_id = ? AND data_evento = '2026-04-05'`,
      [m.beneficiario],
    );
    expect(c).toMatchObject({ situacao: 'excedido', acao_excedente: 'alertar' });
  });

  it('a mesma conta médica consome uma vez (repetida devolve o registrado); outro estabelecimento ou beneficiário recusa', async () => {
    const guia = await guiaConta(m.est, m.beneficiario, 1);
    const e = { ...evento(1), data: '2026-04-06', guiaContaRecebida: guia };
    const consumidos = async () =>
      Number(
        (
          await ler('SELECT COUNT(*) AS n FROM consumo_limite_utilizacao WHERE guia_conta_recebida_id = ?', [
            guia,
          ])
        )[0]?.['n'],
      );
    const saldoAbril = async () =>
      Number(
        (
          await ler(
            `SELECT SUM(quantidade_utilizada) AS q FROM saldo_utilizacao_beneficiario
              WHERE beneficiario_plano_id = ? AND ano = 2026 AND mes = 4 AND limite_utilizacao_periodo_id IS NOT NULL`,
            [m.beneficiario],
          )
        )[0]?.['q'],
      );
    const r1 = await porta.consumir(contexto(m), e, trilha('operadora.limite-utilizacao.consumido'));
    expect(r1).toMatchObject({ permitido: true, repetido: false });
    const n1 = await consumidos();
    const s1 = await saldoAbril();
    expect(n1).toBeGreaterThan(0);

    // A mesma guia, de novo: o mesmo resultado, sem somar no consumo nem no saldo.
    const r2 = await porta.consumir(contexto(m), e, trilha('operadora.limite-utilizacao.consumido'));
    expect(r2).toMatchObject({ permitido: r1.permitido, acao: r1.acao, repetido: true });
    expect(r2.limites.map((x) => [x.limite, x.situacao, x.acao])).toEqual(
      r1.limites.map((x) => [x.limite, x.situacao, x.acao]),
    );
    expect(await consumidos()).toBe(n1);
    expect(await saldoAbril()).toBe(s1);

    // A mesma guia com outros dados: recusa, nada muda.
    expect(
      await recusada(
        porta.consumir(contexto(m), { ...e, quantidade: 2 }, trilha('operadora.limite-utilizacao.consumido')),
      ),
    ).toBe('limite-consumo-divergente');
    expect(await consumidos()).toBe(n1);

    // A conta médica de outro estabelecimento (mesmo beneficiário) não existe para esta sessão.
    const deFora = await guiaConta(m.outroEst, m.beneficiario, 2);
    expect(
      await recusada(
        porta.consumir(
          contexto(m),
          { ...e, guiaContaRecebida: deFora },
          trilha('operadora.limite-utilizacao.consumido'),
        ),
      ),
    ).toBe('referencia-inexistente');
    // A conta médica de outro beneficiário, no mesmo estabelecimento, também recusa.
    const deOutro = await guiaConta(m.est, m.dependente, 3);
    expect(
      await recusada(
        porta.consumir(
          contexto(m),
          { ...e, guiaContaRecebida: deOutro },
          trilha('operadora.limite-utilizacao.consumido'),
        ),
      ),
    ).toBe('referencia-outro-beneficiario');
    expect(
      Number(
        (
          await ler(
            'SELECT COUNT(*) AS n FROM consumo_limite_utilizacao WHERE guia_conta_recebida_id IN (?, ?)',
            [deFora, deOutro],
          )
        )[0]?.['n'],
      ),
    ).toBe(0);
    expect(await saldoAbril()).toBe(s1);
  });
});
