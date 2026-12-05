// P10 (08-SGO linha 113, F7): o pedido público de credenciamento contra o MariaDB real (cliente f22_o2, massa
// sintética), ESCRITO E AINDA NÃO RODADO (janela pesada):
//   - o catálogo do pedido (tipos de prestador do portal, conselhos, UF e especialidades ativos) vem da base;
//   - o pedido válido entra em pedido_web_prestador como 'credenciamento', situação 'recebido', sem prestador nem conta
//     (não cria acesso), com as especialidades em `detalhes` e a trilha na mesma transação;
//   - o domínio recusa o que está fora do catálogo (promessa rejeitada, nada gravado);
//   - o limitador: o pedido n+1 da mesma origem na hora é recusado com 429, e o n+1 do mesmo documento no dia, de outra
//     origem, também (mesma resposta, exista ou não o documento); a recusa não grava nada.
// SGH_NUCLEO_SEM_BANCO=1 pula.
import { cpfSintetico } from '@sgh/dominio-operadora';
import { NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { ErroProblema } from '../../problema.filter.js';
import { desligarMapaEstabelecimentos, ligarMapaEstabelecimentos } from '../cadastro/contexto-nucleo.js';
import type { ServicoSituacaoOperadora } from './aplicacao/situacao.js';
import type { PortaAtendimentoOperadora } from './atendimento-porta.js';
import type { PortaAutorizacaoOperadora } from './autorizacao-porta.js';
import {
  CLIENTE,
  contexto,
  type MassaOperadora,
  prepararMassa,
  SEM_BANCO,
} from './infra/massa-operadora.spec-util.js';
import { PortaPortalPrestadorPedidosPropria } from './portal-prestador-pedidos-propria.js';
import {
  PEDIDOS_CREDENCIAMENTO_POR_DOCUMENTO_DIA,
  PEDIDOS_CREDENCIAMENTO_POR_HORA,
  ServicoPortalPrestador,
} from './portal-prestador-servico.js';

const EMAIL = 'p10b.credenciamento@exemplo.test';
const EVENTO = 'operadora.portal.pedido-enviado';

describe.skipIf(SEM_BANCO)(
  'P10: pedido público de credenciamento com limite de taxa (MariaDB, f22_o2)',
  () => {
    let nucleo: NucleoProprio;
    let porta: PortaPortalPrestadorPedidosPropria;
    let m: MassaOperadora;
    let hospital: string;
    let agora = Date.parse('2026-12-05T10:00:00Z');
    const servico = () =>
      new ServicoPortalPrestador(
        {} as PortaAtendimentoOperadora,
        {} as PortaAutorizacaoOperadora,
        { exigir: async () => undefined } as unknown as ServicoSituacaoOperadora,
        'rede-teste',
        null,
        'Produto',
        () => new Date(agora),
      );
    const ler = (sql: string, p: unknown[] = []) =>
      nucleo.lerSomente({ cliente: CLIENTE, correlacao: 'tp10b' }, (l) => l.consultar(sql, p));
    const meus = () =>
      ler(
        `SELECT id, tipo_pedido, situacao, prestador_rede_id, conta_portal_prestador_id, cpf,
              JSON_LENGTH(detalhes, '$.especialidades') AS n_esp
         FROM pedido_web_prestador WHERE email = ? AND estabelecimento_id = ? ORDER BY id`,
        [EMAIL, m.est],
      );
    // Ordem das FKs: a trilha não aponta por FK; o pedido não tem filhos.
    const limpar = () =>
      nucleo.escrever({ cliente: CLIENTE, correlacao: 'tp10b' }, async (e) => {
        await e.executar(
          'DELETE FROM pedido_web_prestador WHERE email = ? AND estabelecimento_id IN (?, ?)',
          [EMAIL, m.est, m.outroEst],
        );
      });

    beforeAll(async () => {
      nucleo = new NucleoProprio();
      expect((await nucleo.cliente(CLIENTE)).banco).toBe(`cliente_${CLIENTE}`);
      m = await prepararMassa(nucleo);
      // O contexto do portal resolve o estabelecimento pelo mapa da API, como em produção.
      desligarMapaEstabelecimentos();
      await ligarMapaEstabelecimentos(CLIENTE, nucleo);
      hospital = contexto(m).hospital;
      await limpar();
      porta = new PortaPortalPrestadorPedidosPropria(nucleo, CLIENTE);
    }, 120_000);
    afterAll(async () => {
      if (m) await limpar();
      desligarMapaEstabelecimentos();
      await nucleo?.encerrar();
    });

    /** Um pedido de pessoa física montado do catálogo real (o primeiro tipo físico, conselho com UF e especialidade dele). */
    const pedidoValido = async (cpf: string) => {
      const a = await porta.apoioCredenciamento(contexto(m));
      const tipo = a.tiposPrestador.find((x) => x.natureza === 'fisica' || x.natureza === 'qualquer');
      const esp = a.especialidades.find(
        (x) => x.conselho !== null && a.conselhos.some((c) => c.id === x.conselho),
      );
      expect(tipo, 'massa sem tipo de prestador de pessoa física no portal').toBeDefined();
      expect(esp, 'massa sem especialidade com conselho').toBeDefined();
      return {
        pessoa: 'fisica' as const,
        nome: 'Pessoa sintética P10b',
        nomeFantasia: null,
        cpf,
        cnpj: null,
        conselho: { classe: esp!.conselho, numero: '123456', uf: a.ufs[0]!.id },
        cnes: null,
        banco: { banco: null, agencia: null, conta: null },
        telefone: null,
        email: EMAIL,
        cep: null,
        detalhes: null,
        tipoPrestador: tipo!.id,
        especialidades: [esp!.id],
      };
    };
    const pedir = (s: ServicoPortalPrestador, ip: string, e: Awaited<ReturnType<typeof pedidoValido>>) =>
      s.pedidoPublico(hospital, ip, e.cpf, EVENTO, (c, trilha) =>
        porta.registrarCredenciamento(c, e, (x) => trilha(String(x.id), 'pedido_web_prestador')),
      );
    const status = async (p: Promise<unknown>) => {
      try {
        await p;
        return 200;
      } catch (x) {
        return x instanceof ErroProblema ? x.getStatus() : -1;
      }
    };

    it('catálogo da base e pedido válido: credenciamento recebido, sem prestador nem conta, com a trilha', async () => {
      const a = await porta.apoioCredenciamento(contexto(m));
      expect(a.ufs.length).toBeGreaterThan(0);
      expect(a.conselhos.length).toBeGreaterThan(0);
      const r = await pedir(servico(), '10.0.0.1', await pedidoValido(cpfSintetico('100200300')));
      expect(r.numero).toBe(`PW${String(r.id).padStart(8, '0')}`);
      const [linha] = await meus();
      expect(linha).toMatchObject({
        tipo_pedido: 'credenciamento',
        situacao: 'recebido',
        prestador_rede_id: null,
        conta_portal_prestador_id: null,
        n_esp: 1,
      });
      const trilha = await ler('SELECT id FROM trilha_auditoria WHERE entidade = ? AND entidade_id = ?', [
        'pedido_web_prestador',
        r.id,
      ]);
      expect(trilha.length).toBeGreaterThan(0);
      await limpar();
    });

    it('o domínio recusa o que está fora do catálogo (promessa rejeitada, nada gravado)', async () => {
      const e = { ...(await pedidoValido(cpfSintetico('100200301'))), especialidades: [987_654_321] };
      await expect(pedir(servico(), '10.0.0.2', e)).rejects.toThrow();
      expect(await meus()).toHaveLength(0);
    });

    it(`limitador por origem: o pedido ${PEDIDOS_CREDENCIAMENTO_POR_HORA + 1} na hora é 429 e não grava`, async () => {
      const s = servico();
      for (let i = 0; i < PEDIDOS_CREDENCIAMENTO_POR_HORA; i++)
        expect(
          await status(pedir(s, '10.0.0.3', await pedidoValido(cpfSintetico(String(200300400 + i))))),
        ).toBe(200);
      expect(await status(pedir(s, '10.0.0.3', await pedidoValido(cpfSintetico('200300499'))))).toBe(429);
      expect(await meus()).toHaveLength(PEDIDOS_CREDENCIAMENTO_POR_HORA);
      agora += 3_600_000;
      expect(await status(pedir(s, '10.0.0.3', await pedidoValido(cpfSintetico('200300498'))))).toBe(200);
      await limpar();
    });

    it(`limitador por documento: o pedido ${PEDIDOS_CREDENCIAMENTO_POR_DOCUMENTO_DIA + 1} do mesmo CPF no dia, de outras origens, é 429`, async () => {
      const s = servico();
      const cpf = cpfSintetico('300400500');
      for (let i = 0; i < PEDIDOS_CREDENCIAMENTO_POR_DOCUMENTO_DIA; i++)
        expect(await status(pedir(s, `10.0.1.${i}`, await pedidoValido(cpf)))).toBe(200);
      const recusa = await pedir(s, '10.0.1.99', await pedidoValido(cpf)).catch((x: unknown) => x);
      expect(recusa).toBeInstanceOf(ErroProblema);
      expect((recusa as ErroProblema).getStatus()).toBe(429);
      // A mesma resposta do limite por origem: nada diz se o documento existe na rede.
      expect(JSON.stringify((recusa as ErroProblema).getResponse())).not.toMatch(/existe|cadastrad/i);
      expect(await meus()).toHaveLength(PEDIDOS_CREDENCIAMENTO_POR_DOCUMENTO_DIA);
      await limpar();
    });
  },
);
