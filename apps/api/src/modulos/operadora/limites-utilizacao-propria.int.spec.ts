// P10-08 (F7, 08-SGO linha 98): contrato de efeito do limite de utilização por período no MariaDB real (cliente f22_o2,
// massa sintética "L0209"). A porta inclui o limite do produto (limite_utilizacao_periodo, trilha na mesma transação),
// recusa o cadastro sem alvo e o sobreposto sem gravar, consome dentro do limite (consumo_limite_utilizacao e o saldo
// mensal em saldo_utilizacao_beneficiario), recusa o excedente com 'bloquear' sem gravar nada, segue o excedente com
// 'alertar' marcado como excedido, mostra o saldo da janela e encerra pela vigência (a linha fica).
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
    await limparNegocio(nucleo, m);
    await limpar();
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
});
