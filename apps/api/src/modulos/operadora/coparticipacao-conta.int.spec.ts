// P10-08a (08-SGO L98, C2-116): contrato de efeito do lançamento da coparticipação e da franquia a partir da conta
// médica analisada, no MariaDB real (cliente f22_o2, massa sintética "L0209"). A conta recebida e analisada gera a
// cobrança ao beneficiário pela regra do plano (fatura_plano de coparticipação, fatura_plano_item e
// lancamento_coparticipacao com a guia, o item e o item da fatura); a análise repetida não lança de novo (idempotente
// pela conta); a conta não analisada recusa; a conta de outro estabelecimento é inexistente; o consumo do limite da guia
// passa pela porta do limite. Escrito, não rodado (trabalho leve de 05/12). SGH_NUCLEO_SEM_BANCO=1 pula.
import { NucleoProprio } from '@sgh/nucleo';
import { consumosDaConta } from '@sgh/dominio-operadora';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { desligarMapaEstabelecimentos, ligarMapaEstabelecimentos } from '../cadastro/contexto-nucleo.js';
import { PortaContasOperadoraPropria } from './contas-porta-propria.js';
import { PortaCoparticipacaoContaPropria } from './coparticipacao-conta-propria.js';
import { PortaLimitesUtilizacaoPropria } from './limites-utilizacao-propria.js';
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
import { hojeNoFuso } from '../exames/relogio.js';

const COD = `${P}-P08A`;
const hoje = hojeNoFuso();
const competencia = hoje.slice(0, 7);
const vencimento = `${competencia}-28`;

describe.skipIf(SEM_BANCO)(
  'coparticipação e franquia a partir da conta médica (MariaDB, cliente f22_o2)',
  () => {
    let nucleo: NucleoProprio;
    let m: MassaOperadora;
    let contas: PortaContasOperadoraPropria;
    let porta: PortaCoparticipacaoContaPropria;
    const ler = (sql: string, p: unknown[] = []) =>
      nucleo.lerSomente({ cliente: CLIENTE, correlacao: 't-p08a' }, (l) => l.consultar(sql, p));
    const escrever = (sql: string, p: unknown[] = []) =>
      nucleo.escrever({ cliente: CLIENTE, correlacao: 't-p08a-massa' }, (e) => e.executar(sql, p));
    const T = (ev: string, est?: number) => trilhaTela(m, 'lote_conta_recebida', ev, est);

    /** Limpeza na ordem das chaves: lançamentos e consumos da conta antes das faturas e dos lotes; depois as regras. */
    const limpar = async () => {
      const est = [m.est, m.outroEst];
      await escrever('DELETE FROM lancamento_coparticipacao WHERE estabelecimento_id IN (?, ?)', est);
      await escrever(
        `DELETE c FROM consumo_limite_utilizacao c JOIN guia_conta_recebida g ON g.id = c.guia_conta_recebida_id
        WHERE g.estabelecimento_id IN (?, ?)`,
        est,
      );
      await escrever(
        `UPDATE saldo_utilizacao_beneficiario s JOIN guia_conta_recebida g ON g.id = s.ultima_guia_conta_recebida_id
          SET s.ultima_guia_conta_recebida_id = NULL WHERE g.estabelecimento_id IN (?, ?)`,
        est,
      );
      await limparNegocio(nucleo, m);
      await escrever('DELETE FROM regra_coparticipacao WHERE operadora_saude_id = ? AND codigo LIKE ?', [
        m.operadora,
        `${COD}%`,
      ]);
    };

    /** A regra geral de 30% do plano comercializado da massa. */
    const regra30 = async () => {
      const [plano] = await ler(
        'SELECT id FROM plano_comercializado WHERE estabelecimento_id = ? AND produto_plano_id = ?',
        [m.est, m.produto],
      );
      await escrever(
        `INSERT INTO regra_coparticipacao (operadora_saude_id, codigo, descricao, plano_comercializado_id, tipo_coparticipacao,
         percentual, vigencia_inicio, ativo, criado_em) VALUES (?, ?, 'REGRA SINTETICA P08A', ?, 'percentual', 30, '2020-01-01', TRUE, NOW(3))`,
        [m.operadora, `${COD}-30`, plano?.['id']],
      );
    };

    const receber = (lote: string, analisar: boolean) =>
      contas.gravar(contexto(m), T('operadora.contas.recebida'), async (g) => {
        const protocolo = await g.proximoProtocolo();
        const r = await g.receber({
          operadora: m.operadora,
          prestador: m.prestador,
          protocolo: `${P}-Q${protocolo}`,
          numeroLote: lote,
          tipoGuia: 'sp-sadt',
          competencia,
          prazoPagamento: vencimento,
          arquivo: {
            nome: 'lote.xml',
            bytes: 10,
            sha256: `p08a${lote}`,
            base64: '',
            hashEpilogo: `e${lote}`,
          },
          apresentado: 200,
          guias: [
            {
              ordem: 1,
              numeroGuiaPrestador: `G${lote}`,
              numeroGuiaOperadora: null,
              senha: null,
              carteirinha: 'L02090001',
              beneficiario: m.beneficiario,
              autorizacao: null,
              carater: '1',
              inicio: hoje,
              fim: hoje,
              criticas: [],
              apresentado: 200,
              itens: [
                {
                  ordem: 1,
                  sequencial: 1,
                  grupo: 'procedimento',
                  codigoDespesa: null,
                  tabela: '22',
                  codigo: '90209001',
                  descricao: 'PROCEDIMENTO SINTETICO P08A',
                  data: hoje,
                  quantidade: 1,
                  fator: 1,
                  valorUnitario: 200,
                  apresentado: 200,
                  glosado: 0,
                  motivo: null,
                  justificativa: null,
                  critica: null,
                },
              ],
            },
          ],
          texto: 'recebida',
          usuario: 'x',
        });
        if (analisar)
          await g.concluir({
            id: r.id,
            versao: 1,
            usuario: 'x',
            auditor: 1,
            situacao: 'analisada',
            observacao: null,
            texto: 'analisada',
          });
        return r;
      });

    const lancar = (conta: number, est = m.est) =>
      porta.lancarDaConta(
        contexto(m, est),
        { conta, competencia, vencimento, por: 'p08a.teste' },
        T('operadora.cobranca.gerada', est),
      );

    beforeAll(async () => {
      nucleo = new NucleoProprio();
      m = await prepararMassa(nucleo);
      // A sessão resolve o estabelecimento pelo mapa da API, como em produção.
      desligarMapaEstabelecimentos();
      await ligarMapaEstabelecimentos(CLIENTE, nucleo);
      await limpar();
      contas = new PortaContasOperadoraPropria(
        nucleo,
        CLIENTE,
        { elegibilidade: async () => null },
        { prestador: async () => null, prestadores: async () => ({ itens: [], proxima: null }) },
        { autorizacoesPorSenha: async () => [], designacoes: async () => [] },
      );
      porta = new PortaCoparticipacaoContaPropria(nucleo, CLIENTE);
      await regra30();
    }, 120_000);

    afterAll(async () => {
      if (m) await limpar();
      desligarMapaEstabelecimentos();
      await nucleo?.encerrar();
    });

    it('conta não analisada: recusa conta-nao-analisada e nada grava', async () => {
      const r = await receber('980001', false);
      expect(await lancar(r.id).catch((e: unknown) => codigoDe(e))).toBe('conta-nao-analisada');
      expect(
        await ler(
          `SELECT lc.id FROM lancamento_coparticipacao lc JOIN guia_conta_recebida g ON g.id = lc.guia_conta_recebida_id
          WHERE g.lote_conta_recebida_id = ?`,
          [r.id],
        ),
      ).toEqual([]);
    });

    it('conta analisada: lança 30% do liberado ao beneficiário (fatura, item e lançamento da guia e do item)', async () => {
      const r = await receber('980002', true);
      const x = await lancar(r.id);
      const copart = x.lancados.filter((l) => l.tipo === 'coparticipacao');
      expect(copart).toHaveLength(1);
      expect(copart[0]).toMatchObject({ beneficiario: m.beneficiario, valorEvento: 200, cobrado: 60 });
      const [lc] = await ler(
        `SELECT lc.tipo_cobranca, lc.valor_base, lc.valor_cobrado, lc.situacao, lc.guia_conta_recebida_item_id,
              lc.fatura_plano_item_id, lc.chave_evento_conta, i.valor AS valor_item, f.tipo_fatura, f.estabelecimento_id
         FROM lancamento_coparticipacao lc
         JOIN guia_conta_recebida g ON g.id = lc.guia_conta_recebida_id
         JOIN fatura_plano_item i ON i.id = lc.fatura_plano_item_id
         JOIN fatura_plano f ON f.id = i.fatura_plano_id
        WHERE g.lote_conta_recebida_id = ? AND lc.tipo_cobranca = 'coparticipacao'`,
        [r.id],
      );
      expect(lc).toMatchObject({
        tipo_cobranca: 'coparticipacao',
        situacao: 'apurada',
        tipo_fatura: 'coparticipacao',
      });
      expect(Number(lc!['valor_base'])).toBe(200);
      expect(Number(lc!['valor_cobrado'])).toBe(60);
      expect(Number(lc!['valor_item'])).toBe(60);
      expect(Number(lc!['estabelecimento_id'])).toBe(m.est);
      expect(String(lc!['chave_evento_conta'])).toBe(
        `coparticipacao:i${Number(lc!['guia_conta_recebida_item_id'])}`,
      );
    });

    it('a análise repetida não lança de novo (idempotente pela conta)', async () => {
      const r = await receber('980003', true);
      const primeira = await lancar(r.id);
      const segunda = await lancar(r.id);
      expect(segunda.lancados).toEqual([]);
      expect(segunda.jaLancados).toBe(primeira.lancados.length);
      const [n] = await ler(
        `SELECT COUNT(*) AS n FROM lancamento_coparticipacao lc JOIN guia_conta_recebida g ON g.id = lc.guia_conta_recebida_id
        WHERE g.lote_conta_recebida_id = ?`,
        [r.id],
      );
      expect(Number(n!['n'])).toBe(primeira.lancados.length);
    });

    it('P10-resto-corr: o lançamento estornado (excluido_em) libera a chave do evento e a conta lança de novo', async () => {
      const r = await receber('980006', true);
      const primeira = await lancar(r.id);
      expect(primeira.lancados.length).toBeGreaterThan(0);
      const sql = `SELECT lc.id, lc.chave_evento_conta, lc.excluido_em FROM lancamento_coparticipacao lc
          JOIN guia_conta_recebida g ON g.id = lc.guia_conta_recebida_id
         WHERE g.lote_conta_recebida_id = ? ORDER BY lc.id`;
      const antes = await ler(sql, [r.id]);
      // O estorno do lançamento (exclusão lógica): a chave gerada fica nula e a UNIQUE não o conta mais.
      await escrever(
        `UPDATE lancamento_coparticipacao SET excluido_em = NOW(3), versao = versao + 1
          WHERE id IN (${antes.map(() => '?').join(',')})`,
        antes.map((x) => Number(x['id'])),
      );
      const estornados = await ler(sql, [r.id]);
      expect(estornados.every((x) => x['chave_evento_conta'] === null)).toBe(true);
      const segunda = await lancar(r.id);
      expect(segunda.jaLancados).toBe(0);
      expect(segunda.lancados.length).toBe(primeira.lancados.length);
      const depois = await ler(sql, [r.id]);
      const vivos = depois.filter((x) => x['excluido_em'] === null);
      expect(vivos).toHaveLength(primeira.lancados.length);
      expect(vivos.map((x) => String(x['chave_evento_conta'])).sort()).toEqual(
        antes.map((x) => String(x['chave_evento_conta'])).sort(),
      );
      // Relançada, a conta volta a ser idempotente.
      expect((await lancar(r.id)).lancados).toEqual([]);
    });

    it('a conta de outro estabelecimento é inexistente para a sessão', async () => {
      const r = await receber('980004', true);
      expect(await lancar(r.id, m.outroEst).catch((e: unknown) => codigoDe(e))).toMatch(
        /inexistente|nao-encontrad/,
      );
    });

    it('o consumo do limite da guia passa pela porta do limite e é idempotente pela guia', async () => {
      const r = await receber('980005', true);
      const x = await lancar(r.id);
      const limites = new PortaLimitesUtilizacaoPropria(nucleo, CLIENTE);
      const [c] = consumosDaConta(x.guias, x.itens);
      expect(c).toMatchObject({ beneficiario: m.beneficiario, quantidade: 1, valor: 200 });
      const t = trilhaTela(m, 'beneficiario_plano', 'operadora.limite-utilizacao.consumir');
      const um = await limites.consumir(contexto(m), c!, t);
      expect(um.permitido).toBe(true);
      const dois = await limites.consumir(contexto(m), c!, t);
      expect(dois.permitido).toBe(true);
    });
  },
);
