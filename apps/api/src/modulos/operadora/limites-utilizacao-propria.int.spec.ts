// P10-08 (F7, 08-SGO linha 98): contrato de efeito do limite de utilização por período no MariaDB real (cliente f22_o2,
// massa sintética "L0209"). A porta inclui o limite do produto (limite_utilizacao_periodo, trilha na mesma transação),
// recusa o cadastro sem alvo e o sobreposto sem gravar, consome dentro do limite (consumo_limite_utilizacao e o saldo
// mensal em saldo_utilizacao_beneficiario), recusa o excedente com 'bloquear' sem gravar nada, segue o excedente com
// 'alertar' marcado como excedido, mostra o saldo da janela e encerra pela vigência (a linha fica). O consumo é
// idempotente por evento: a mesma conta médica repetida devolve o registrado (repetido) sem somar, com outros dados é
// recusada, e a conta médica de outro estabelecimento ou de outro beneficiário é recusada sem gravar.
// P08b (nível de acúmulo): o limite da família soma o titular e os dependentes do mesmo titular (outro titular do mesmo
// contrato não entra), o do contrato soma todos os beneficiários do contrato, dois consumos simultâneos no limite do
// contrato passam um por vez (a trava do grupo: um segue, o outro é recusado), e o nível ainda não classificado sai
// 'nao_apurado' sem bloquear. Escrito, não rodado (rodada construir-parciais, trabalho leve).
// P10-resto-corr: a sessão resolve o estabelecimento pelo mapa da API; a de outro estabelecimento não consome nem lê a
// soma da família e do contrato. Escrito, não rodado.
// SGH_NUCLEO_SEM_BANCO=1 pula.
import { NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { desligarMapaEstabelecimentos, ligarMapaEstabelecimentos } from '../cadastro/contexto-nucleo.js';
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

  /** O nível de acúmulo sintético com a classificação dada (linha de domínio, reaproveitada entre execuções). */
  const nivelAcumulo = (codigo: string, abrangencia: string) =>
    nucleo.escrever({ cliente: CLIENTE, correlacao: 't-p10-08b-nivel' }, async (e) => {
      const l = await e.uma<{ id: number }>('SELECT id FROM nivel_acumulo_limite WHERE codigo = ?', [codigo]);
      if (l) {
        await e.executar('UPDATE nivel_acumulo_limite SET abrangencia = ?, ativo = TRUE WHERE id = ?', [
          abrangencia,
          l.id,
        ]);
        return Number(l.id);
      }
      return e.inserir(
        'INSERT INTO nivel_acumulo_limite (codigo, descricao, abrangencia, criado_em) VALUES (?, ?, ?, ?)',
        [codigo, `NIVEL SINTETICO ${codigo}`, abrangencia, new Date()],
      );
    });
  const OUTRO_TITULAR = 'TITULAR 2 SINTETICO L0209';
  const MATRICULA_OUTRO = `${P}LIM3`;
  /** Outro titular (outra família) no mesmo contrato da massa; sai no afterAll, depois dos consumos. */
  const outroTitular = () =>
    nucleo.escrever({ cliente: CLIENTE, correlacao: 't-p10-08b-titular' }, async (e) => {
      const ja = await e.uma<{ id: number }>('SELECT id FROM beneficiario_plano WHERE matricula = ?', [
        MATRICULA_OUTRO,
      ]);
      if (ja) return Number(ja.id);
      const agora = new Date();
      const pessoa = await e.inserir(
        "INSERT INTO pessoa_fisica (nome, data_nascimento, criado_em) VALUES (?, '1982-07-20', ?)",
        [OUTRO_TITULAR, agora],
      );
      const base = await e.uma<{ plano_comercializado_id: number }>(
        'SELECT plano_comercializado_id FROM beneficiario_plano WHERE id = ?',
        [m.beneficiario],
      );
      return e.inserir(
        `INSERT INTO beneficiario_plano (contrato_plano_id, plano_comercializado_id, pessoa_fisica_id, tipo, matricula,
           data_adesao, inicio_vigencia, criado_em) VALUES (?, ?, ?, 'titular', ?, '2024-01-01', '2024-01-01', ?)`,
        [m.contrato, base?.plano_comercializado_id, pessoa, MATRICULA_OUTRO, agora],
      );
    });
  const removerOutroTitular = () =>
    nucleo.escrever({ cliente: CLIENTE, correlacao: 't-p10-08b-titular' }, async (e) => {
      // Ordem das FKs: os consumos e os saldos (limpar) já saíram; o beneficiário antes da pessoa.
      await e.executar('DELETE FROM beneficiario_plano WHERE matricula = ?', [MATRICULA_OUTRO]);
      await e.executar(
        'DELETE FROM pessoa_fisica WHERE nome = ? AND id NOT IN (SELECT pessoa_fisica_id FROM beneficiario_plano)',
        [OUTRO_TITULAR],
      );
    });

  beforeAll(async () => {
    nucleo = new NucleoProprio();
    m = await prepararMassa(nucleo);
    // A sessão resolve o estabelecimento pelo mapa da API, como em produção.
    desligarMapaEstabelecimentos();
    await ligarMapaEstabelecimentos(CLIENTE, nucleo);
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
      await removerOutroTitular();
      await limparNegocio(nucleo, m);
    }
    desligarMapaEstabelecimentos();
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
  // ── P08b: limite somado por família e por contrato (nivel_acumulo_limite) ──────────────────────────────────────────
  const MAIO = '2026-05-12';
  const de = (beneficiario: number, quantidade: number, valor = 0) => ({
    ...evento(quantidade),
    beneficiario,
    data: MAIO,
    valor,
  });

  it('família: titular e dependente somam no mesmo limite; o outro titular do contrato tem o seu', async () => {
    await limpar();
    expect(m.dependente).toBeGreaterThan(0);
    const outro = await outroTitular();
    const fam = await nivelAcumulo(`${P}-ACU-FAM`, 'familia');
    await porta.incluir(
      contexto(m),
      m.operadora,
      cadastro({ nivelAcumulo: fam }),
      trilha('operadora.limite-utilizacao.incluido'),
    );
    const t = trilha('operadora.limite-utilizacao.consumido');
    const r1 = await porta.consumir(contexto(m), de(m.beneficiario, 1), t);
    expect(r1.limites[0]).toMatchObject({ situacao: 'dentro', nivel: 'familia' });
    const r2 = await porta.consumir(contexto(m), de(m.dependente, 1), t);
    expect(r2.limites[0]?.avaliacao).toMatchObject({ saldoAntes: 1, excedente: 0 });
    // A família chegou a 2: o dependente e o titular já não passam.
    expect(await porta.avaliar(contexto(m), de(m.beneficiario, 1))).toMatchObject({
      permitido: false,
      acao: 'bloquear',
    });
    expect(await recusada(porta.consumir(contexto(m), de(m.dependente, 1), t))).toBe('limite-excedido');
    // O outro titular é outra família: o limite dele está inteiro.
    const r3 = await porta.consumir(contexto(m), de(outro, 2), t);
    expect(r3.limites[0]).toMatchObject({ situacao: 'dentro', nivel: 'familia' });
    expect((await porta.saldo(contexto(m), m.dependente, MAIO))[0]).toMatchObject({
      nivel: 'familia',
      consumido: 2,
      restante: 0,
      motivoNaoApurado: null,
    });
    expect((await porta.saldo(contexto(m), outro, MAIO))[0]).toMatchObject({ consumido: 2, restante: 0 });
    // O saldo mensal gravado continua por beneficiário (o consumo de cada um), a soma é da janela.
    const saldos = await ler(
      `SELECT beneficiario_plano_id AS b, quantidade_utilizada AS q FROM saldo_utilizacao_beneficiario
        WHERE limite_utilizacao_periodo_id IN (SELECT id FROM limite_utilizacao_periodo WHERE operadora_saude_id = ?)
        ORDER BY beneficiario_plano_id`,
      [m.operadora],
    );
    expect(saldos.map((x) => [Number(x['b']), Number(x['q'])])).toEqual(
      [
        [m.beneficiario, 1],
        [m.dependente, 1],
        [outro, 2],
      ].sort((a, b) => a[0]! - b[0]!),
    );
    expect(await contar('consumo_limite_utilizacao')).toBe(3);
    // P10-resto-corr: a sessão de outro estabelecimento não vê a família: não consome, não lê o saldo, e a soma do
    // estabelecimento da massa não muda.
    const fora = contexto(m, m.outroEst);
    expect(await recusada(porta.consumir(fora, de(m.dependente, 1), t))).not.toBeNull();
    expect(await porta.saldo(fora, m.dependente, MAIO).catch(() => [])).toEqual([]);
    expect(await contar('consumo_limite_utilizacao')).toBe(3);
    expect((await porta.saldo(contexto(m), m.beneficiario, MAIO))[0]).toMatchObject({
      consumido: 2,
      restante: 0,
    });
  });

  it('contrato: todos os beneficiários do contrato somam em valor; o excedente bloqueado não grava', async () => {
    await limpar();
    const outro = await outroTitular();
    const ctr = await nivelAcumulo(`${P}-ACU-CTR`, 'contrato');
    await porta.incluir(
      contexto(m),
      m.operadora,
      cadastro({ nivelAcumulo: ctr, tipo: 'valor', quantidadeMaxima: null, valorMaximo: 300 }),
      trilha('operadora.limite-utilizacao.incluido'),
    );
    const t = trilha('operadora.limite-utilizacao.consumido');
    for (const b of [m.beneficiario, m.dependente, outro]) {
      const r = await porta.consumir(contexto(m), de(b, 1, 100), t);
      expect(r.limites[0]).toMatchObject({ situacao: 'dentro', nivel: 'contrato' });
    }
    expect(await recusada(porta.consumir(contexto(m), de(outro, 1, 0.01), t))).toBe('limite-excedido');
    expect(await contar('consumo_limite_utilizacao')).toBe(3);
    for (const b of [m.beneficiario, m.dependente, outro])
      expect((await porta.saldo(contexto(m), b, MAIO))[0]).toMatchObject({
        nivel: 'contrato',
        tipo: 'valor',
        maximo: 300,
        consumido: 300,
        restante: 0,
      });
    // P10-resto-corr: de outro estabelecimento, o contrato não existe para a sessão: nada consome nem soma.
    const fora = contexto(m, m.outroEst);
    expect(await recusada(porta.consumir(fora, de(outro, 1, 0), t))).not.toBeNull();
    expect(await porta.saldo(fora, outro, MAIO).catch(() => [])).toEqual([]);
    expect(await contar('consumo_limite_utilizacao')).toBe(3);
  });

  it('contrato: dois consumos simultâneos de famílias diferentes passam um por vez (um segue, o outro é recusado)', async () => {
    await limpar();
    const outro = await outroTitular();
    const ctr = await nivelAcumulo(`${P}-ACU-CTR`, 'contrato');
    await porta.incluir(
      contexto(m),
      m.operadora,
      cadastro({ nivelAcumulo: ctr, quantidadeMaxima: 1 }),
      trilha('operadora.limite-utilizacao.incluido'),
    );
    const t = trilha('operadora.limite-utilizacao.consumido');
    const r = await Promise.allSettled([
      porta.consumir(contexto(m), de(m.beneficiario, 1), t),
      new PortaLimitesUtilizacaoPropria(nucleo, CLIENTE).consumir(contexto(m), de(outro, 1), t),
    ]);
    expect(r.filter((x) => x.status === 'fulfilled')).toHaveLength(1);
    const falha = r.find((x) => x.status === 'rejected');
    expect(falha && codigoDe(falha.reason)).toBe('limite-excedido');
    expect(await contar('consumo_limite_utilizacao')).toBe(1);
  });

  it('nível não classificado (grupo, o da importação): consumo não apurado, não bloqueia nem inventa soma', async () => {
    await limpar();
    const grp = await nivelAcumulo(`${P}-ACU-GRP`, 'grupo');
    await porta.incluir(
      contexto(m),
      m.operadora,
      cadastro({ nivelAcumulo: grp, quantidadeMaxima: 1 }),
      trilha('operadora.limite-utilizacao.incluido'),
    );
    const r = await porta.consumir(
      contexto(m),
      de(m.beneficiario, 5),
      trilha('operadora.limite-utilizacao.consumido'),
    );
    expect(r).toMatchObject({ permitido: true, acao: null });
    expect(r.limites[0]).toMatchObject({
      situacao: 'nao_apurado',
      motivoNaoApurado: 'nivel-acumulo',
      nivel: null,
    });
    expect((await porta.saldo(contexto(m), m.beneficiario, MAIO))[0]).toMatchObject({
      consumido: null,
      restante: null,
      nivel: null,
      motivoNaoApurado: 'nivel-acumulo',
    });
  });
});
