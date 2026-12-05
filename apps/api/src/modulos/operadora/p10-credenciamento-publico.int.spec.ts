// P10 (08-SGO linha 113, F7): o pedido público de credenciamento contra o MariaDB real (cliente f22_o2, massa
// sintética), ESCRITO E AINDA NÃO RODADO (janela pesada):
//   - o catálogo do pedido (tipos de prestador do portal, conselhos, UF e especialidades ativos) vem da base;
//   - o pedido válido entra em pedido_web_prestador como 'credenciamento', situação 'recebido', sem prestador nem conta
//     (não cria acesso), com as especialidades em `detalhes` e a trilha na mesma transação;
//   - o domínio recusa o que está fora do catálogo (promessa rejeitada, nada gravado);
//   - o limitador: o pedido n+1 da mesma origem na hora é recusado com 429, e o n+1 do mesmo documento no dia, de outra
//     origem, também (mesma resposta, exista ou não o documento); a recusa não grava nada;
//   - (correção) a natureza gravada no tipo de prestador ('pessoa_fisica' na CHECK) chega ao domínio como 'fisica':
//     o tipo de pessoa física aceita o pedido de pessoa física e recusa o de pessoa jurídica;
//   - (correção) o limite por documento só conta pedido aceito: 3 pedidos inválidos de terceiros com o CPF de outro
//     não travam o pedido válido do dono do CPF;
//   - (correção) idempotência: a mesma chave devolve o mesmo pedido, sem gravar de novo nem contar no limite.
// SGH_NUCLEO_SEM_BANCO=1 pula.
import { cnpjSintetico, cpfSintetico } from '@sgh/dominio-operadora';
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
const TIPO_FISICA = 'P10CREDPF';
const ESPECIALIDADE = 'P10CREDESP';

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
    // Ordem das FKs: a trilha não aponta por FK; o pedido não tem filhos. O tipo de prestador sintético sai no fim.
    const limpar = () =>
      nucleo.escrever({ cliente: CLIENTE, correlacao: 'tp10b' }, async (e) => {
        await e.executar(
          'DELETE FROM pedido_web_prestador WHERE email = ? AND estabelecimento_id IN (?, ?)',
          [EMAIL, m.est, m.outroEst],
        );
      });
    const escrever = (sql: string, p: unknown[] = []) =>
      nucleo.escrever({ cliente: CLIENTE, correlacao: 'tp10b' }, (e) => e.executar(sql, p));
    let tipoFisica = 0;
    let especialidade = 0;

    beforeAll(async () => {
      nucleo = new NucleoProprio();
      expect((await nucleo.cliente(CLIENTE)).banco).toBe(`cliente_${CLIENTE}`);
      m = await prepararMassa(nucleo);
      // O contexto do portal resolve o estabelecimento pelo mapa da API, como em produção.
      desligarMapaEstabelecimentos();
      await ligarMapaEstabelecimentos(CLIENTE, nucleo);
      hospital = contexto(m).hospital;
      await limpar();
      // Um tipo de prestador só de pessoa física, gravado com o valor real da CHECK ('pessoa_fisica').
      await escrever('DELETE FROM tipo_prestador_rede WHERE codigo = ?', [TIPO_FISICA]);
      await escrever(
        `INSERT INTO tipo_prestador_rede (codigo, descricao, natureza_pessoa, exibe_portal, ativo, criado_em)
         VALUES (?, 'Tipo sintético P10 pessoa física', 'pessoa_fisica', TRUE, TRUE, NOW(3))`,
        [TIPO_FISICA],
      );
      const [t] = await ler('SELECT id FROM tipo_prestador_rede WHERE codigo = ?', [TIPO_FISICA]);
      tipoFisica = Number(t!['id']);
      // Uma especialidade sintética reconhecida pelo conselho ativo da massa (a base do cliente não garante uma com
      // conselho; o pedido de pessoa física exige a inscrição no conselho da especialidade).
      await escrever('DELETE FROM especialidade_medica WHERE codigo = ?', [ESPECIALIDADE]);
      const [c] = await ler('SELECT id FROM conselho_classe WHERE ativo = TRUE ORDER BY id LIMIT 1');
      expect(c, 'massa sem conselho de classe ativo').toBeDefined();
      await escrever(
        `INSERT INTO especialidade_medica (codigo, descricao, conselho_classe_id, ativo, criado_em)
         VALUES (?, 'Especialidade sintética P10', ?, TRUE, NOW(3))`,
        [ESPECIALIDADE, Number(c!['id'])],
      );
      const [s] = await ler('SELECT id FROM especialidade_medica WHERE codigo = ?', [ESPECIALIDADE]);
      especialidade = Number(s!['id']);
      porta = new PortaPortalPrestadorPedidosPropria(nucleo, CLIENTE);
    }, 120_000);
    afterAll(async () => {
      if (m) await limpar();
      if (m) await escrever('DELETE FROM tipo_prestador_rede WHERE codigo = ?', [TIPO_FISICA]);
      if (m) await escrever('DELETE FROM especialidade_medica WHERE codigo = ?', [ESPECIALIDADE]);
      desligarMapaEstabelecimentos();
      await nucleo?.encerrar();
    });

    /** Um pedido de pessoa física montado do catálogo real (o primeiro tipo físico, conselho com UF e especialidade dele). */
    const pedidoValido = async (cpf: string) => {
      const a = await porta.apoioCredenciamento(contexto(m));
      const tipo = a.tiposPrestador.find((x) => x.id === tipoFisica);
      const esp = a.especialidades.find(
        (x) => x.id === especialidade && x.conselho !== null && a.conselhos.some((c) => c.id === x.conselho),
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
    type Pedido = Omit<Awaited<ReturnType<typeof pedidoValido>>, 'pessoa' | 'cpf' | 'cnpj'> & {
      pessoa: 'fisica' | 'juridica';
      cpf: string | null;
      cnpj: string | null;
      chaveIdempotencia?: string | null;
    };
    // Como o controller: a chave volta o pedido já gravado antes dos limites; o documento conta só o pedido novo.
    const pedir = (s: ServicoPortalPrestador, ip: string, e: Pedido) =>
      s.pedidoPublico(
        hospital,
        ip,
        e.cpf ?? e.cnpj,
        EVENTO,
        (c, trilha) =>
          porta.registrarCredenciamento(c, e, (x) => trilha(String(x.id), 'pedido_web_prestador')),
        {
          novo: (x) => !x.repetido,
          ...(e.chaveIdempotencia
            ? {
                jaRecebido: async (c) => {
                  const ja = await porta.credenciamentoPorChave(c, e.chaveIdempotencia!);
                  return ja ? { ...ja, repetido: true } : null;
                },
              }
            : {}),
        },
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

    it('natureza real do banco: tipo de pessoa física aceita a pessoa física e recusa a jurídica', async () => {
      const a = await porta.apoioCredenciamento(contexto(m));
      expect(a.tiposPrestador.find((x) => x.id === tipoFisica)?.natureza).toBe('fisica');
      expect(await status(pedir(servico(), '10.0.2.1', await pedidoValido(cpfSintetico('400500600'))))).toBe(
        200,
      );
      const juridica: Pedido = {
        ...(await pedidoValido(cpfSintetico('400500601'))),
        pessoa: 'juridica',
        cpf: null,
        cnpj: cnpjSintetico('400500600001'),
        especialidades: [],
      };
      const recusa = await pedir(servico(), '10.0.2.2', juridica).catch((x: unknown) => x);
      expect(recusa).toBeInstanceOf(Error);
      expect((recusa as Error).message).toMatch(/tipo-prestador-de-outra-natureza/);
      expect(await meus()).toHaveLength(1);
      await limpar();
    });

    it('o limite por documento só conta pedido aceito: inválidos de terceiros não travam o dono do CPF', async () => {
      const s = servico();
      const cpf = cpfSintetico('500600700');
      for (let i = 0; i < PEDIDOS_CREDENCIAMENTO_POR_DOCUMENTO_DIA; i++) {
        const invalido = { ...(await pedidoValido(cpf)), especialidades: [987_654_321] };
        expect(await status(pedir(s, `10.0.3.${i}`, invalido))).not.toBe(200);
      }
      expect(await meus()).toHaveLength(0);
      expect(await status(pedir(s, '10.0.3.99', await pedidoValido(cpf)))).toBe(200);
      expect(await meus()).toHaveLength(1);
      await limpar();
    });

    it('idempotência: a mesma chave devolve o mesmo pedido, sem gravar de novo nem contar no limite', async () => {
      const s = servico();
      const e: Pedido = {
        ...(await pedidoValido(cpfSintetico('600700800'))),
        chaveIdempotencia: 'p10.cred.teste.idempotencia.0001',
      };
      const r1 = await pedir(s, '10.0.4.1', e);
      // Repetida muito além do limite por origem e por documento: sempre o mesmo pedido, nunca 429.
      for (let i = 0; i < PEDIDOS_CREDENCIAMENTO_POR_HORA + 2; i++) {
        const r = await pedir(s, '10.0.4.1', e);
        expect(r.id).toBe(r1.id);
        expect(r.numero).toBe(r1.numero);
        expect(r.repetido).toBe(true);
      }
      expect(await meus()).toHaveLength(1);
      // Corrida: duas tentativas simultâneas com chave nova gravam um pedido só (chave única no estabelecimento).
      const e2: Pedido = {
        ...(await pedidoValido(cpfSintetico('600700801'))),
        chaveIdempotencia: 'p10.cred.teste.corrida.0002',
      };
      const [a, b] = await Promise.all([pedir(s, '10.0.4.2', e2), pedir(s, '10.0.4.3', e2)]);
      expect(a.id).toBe(b.id);
      expect(await meus()).toHaveLength(2);
      await limpar();
    });
  },
);
