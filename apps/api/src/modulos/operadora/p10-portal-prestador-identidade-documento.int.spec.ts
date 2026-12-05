// P10 (08-SGO linha 113, F7): contrato de efeito contra o MariaDB real (cliente f22_o2, massa sintética), escrito e
// ainda não rodado (janela pesada):
//   - a identidade da conta do portal na porta própria do atendimento: criar (convidada, resumo do código, funções em
//     conta_portal_prestador_funcao), achar pelo resumo, ativar (uso único: o resumo sai, a senha e o segredo entram),
//     tentativas erradas até o bloqueio (o banco decide o contador), acerto recusado enquanto bloqueada, alterar as
//     funções (nada apagado) e reemitir (credencial zerada);
//   - a porta do documento exigido: guardar na porta de arquivos, registrar, a fila da operadora, o conteúdo conferido,
//     aceitar e recusar com motivo (quem e quando), decidido não volta, outro estabelecimento não vê.
// SGH_NUCLEO_SEM_BANCO=1 pula.
import { createHash } from 'node:crypto';
import { NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { desligarMapaEstabelecimentos, ligarMapaEstabelecimentos } from '../cadastro/contexto-nucleo.js';
import { PortaAtendimentoOperadoraPropria } from './atendimento-porta-propria.js';
import {
  CLIENTE,
  contexto,
  type MassaOperadora,
  prepararMassa,
  SEM_BANCO,
  trilhaTela,
} from './infra/massa-operadora.spec-util.js';
import { PortaPortalPrestadorPedidosPropria } from './portal-prestador-pedidos-propria.js';

const LOGIN = 'p10.portal@exemplo.test';
const sha = (t: string | Uint8Array) => createHash('sha256').update(t).digest('hex');
const daqui = (min: number) => new Date(Date.now() + min * 60_000).toISOString();

describe.skipIf(SEM_BANCO)(
  'P10: identidade do portal do prestador e análise do documento (MariaDB, f22_o2)',
  () => {
    let nucleo: NucleoProprio;
    let atendimento: PortaAtendimentoOperadoraPropria;
    let pedidos: PortaPortalPrestadorPedidosPropria;
    let m: MassaOperadora;
    const ler = (sql: string, p: unknown[] = []) =>
      nucleo.lerSomente({ cliente: CLIENTE, correlacao: 'tp10' }, (l) => l.consultar(sql, p));
    const limpar = () =>
      nucleo.escrever({ cliente: CLIENTE, correlacao: 'tp10' }, async (e) => {
        await e.executar(
          `DELETE cf FROM conta_portal_prestador_funcao cf
           JOIN conta_portal_prestador cp ON cp.id = cf.conta_portal_prestador_id WHERE cp.login = ?`,
          [LOGIN],
        );
        await e.executar('DELETE FROM conta_portal_prestador WHERE login = ?', [LOGIN]);
        // O documento enviado aponta para a regra: sai antes dela.
        await e.executar(
          "DELETE FROM arquivo_enviado_prestador WHERE estabelecimento_id IN (?, ?) AND nome_arquivo LIKE 'p10-%'",
          [m.est, m.outroEst],
        );
        await e.executar(
          "DELETE FROM regra_arquivo_prestador WHERE descricao_documento = 'P10 alvará sintético'",
        );
      });

    beforeAll(async () => {
      nucleo = new NucleoProprio();
      expect((await nucleo.cliente(CLIENTE)).banco).toBe(`cliente_${CLIENTE}`);
      m = await prepararMassa(nucleo);
      // A guarda do documento resolve o estabelecimento pelo mapa da API, como em produção.
      desligarMapaEstabelecimentos();
      await ligarMapaEstabelecimentos(CLIENTE, nucleo);
      await limpar();
      atendimento = new PortaAtendimentoOperadoraPropria(
        nucleo,
        CLIENTE,
        { elegibilidade: async () => null, vias: async () => [] },
        { prestador: async () => null },
      );
      pedidos = new PortaPortalPrestadorPedidosPropria(nucleo, CLIENTE);
    }, 120_000);
    afterAll(async () => {
      if (m) await limpar();
      desligarMapaEstabelecimentos();
      await nucleo?.encerrar();
    });

    const T = (ev: string) => trilhaTela(m, 'conta_portal_prestador', ev);

    it('cria, ativa uma vez só, bloqueia pelas tentativas, altera as funções e reemite', async () => {
      const codigo = 'P10-CODIGO-SINTETICO';
      const criada = await atendimento.gravar(contexto(m), T('operadora.portal.acesso-criado'), (g) =>
        g.criarAcesso({
          operadora: m.operadora,
          prestador: m.prestador,
          login: LOGIN,
          nome: 'Responsável sintético P10',
          funcoes: '1,3',
          tipoAtendimento: null,
          ativacaoResumo: sha(codigo),
          ativacaoValidade: daqui(60),
          usuario: 'p10',
        }),
      );
      const repetida = await atendimento
        .gravar(contexto(m), T('operadora.portal.acesso-criado'), (g) =>
          g.criarAcesso({
            operadora: m.operadora,
            prestador: m.prestador,
            login: LOGIN,
            nome: 'x',
            funcoes: '1',
            tipoAtendimento: null,
            ativacaoResumo: sha('outro'),
            ativacaoValidade: daqui(60),
            usuario: 'p10',
          }),
        )
        .catch((x: unknown) => x);
      expect(String((repetida as { codigo?: string }).codigo ?? repetida)).toContain('login-em-uso');
      // NULL = todos os tipos de atendimento (sem sentinela 0).
      const [tipo] = await nucleo.lerSomente({ cliente: CLIENTE, correlacao: 't-p10-tipo' }, (l) =>
        l.consultar(
          'SELECT tipo_atendimento_portal AS t, credencial_pendente AS p FROM conta_portal_prestador WHERE id = ?',
          [criada.id],
        ),
      );
      expect(tipo).toMatchObject({ t: null });
      expect(Number(tipo!['p'])).toBe(0);

      // Prestador do cadastro de outro estabelecimento: como se não existisse.
      const moverPrestador = (est: number) =>
        nucleo.escrever({ cliente: CLIENTE, correlacao: 't-p10-prest' }, (e) =>
          e.executar('UPDATE prestador_rede SET estabelecimento_id = ? WHERE id = ?', [est, m.prestador]),
        );
      await moverPrestador(m.outroEst);
      try {
        const deOutro = await atendimento
          .gravar(contexto(m), T('operadora.portal.acesso-criado'), (g) =>
            g.criarAcesso({
              operadora: m.operadora,
              prestador: m.prestador,
              login: 'p10-outro-est@exemplo.invalid',
              nome: 'Responsável de outro estabelecimento',
              funcoes: '1',
              tipoAtendimento: null,
              ativacaoResumo: sha('outro-est'),
              ativacaoValidade: daqui(60),
              usuario: 'p10',
            }),
          )
          .catch((x: unknown) => x);
        expect(deOutro).toBeInstanceOf(Error);
        expect(String((deOutro as { codigo?: string }).codigo ?? deOutro)).not.toContain('login-em-uso');
      } finally {
        await moverPrestador(m.est);
      }

      const pelaAtivacao = await atendimento.acessoParaEntrada(contexto(m), { ativacaoResumo: sha(codigo) });
      expect(pelaAtivacao).toMatchObject({
        id: criada.id,
        situacao: 'pendente',
        funcoes: '1,3',
        senhaResumo: null,
      });

      await atendimento.gravar(contexto(m), T('operadora.portal.ativado'), (g) =>
        g.ativarAcesso({
          id: criada.id,
          ativacaoResumo: sha(codigo),
          senhaResumo: 'resumo-sintetico',
          segundoFator: 'envelope-sintetico',
          usuario: 'p10',
        }),
      );
      const [linha] = await ler(
        'SELECT situacao, ativacao_resumo, resumo_senha, segundo_fator_ativo FROM conta_portal_prestador WHERE id = ?',
        [criada.id],
      );
      expect(linha).toMatchObject({
        situacao: 'ativa',
        ativacao_resumo: null,
        resumo_senha: 'resumo-sintetico',
      });
      const deNovo = await atendimento
        .gravar(contexto(m), T('operadora.portal.ativado'), (g) =>
          g.ativarAcesso({
            id: criada.id,
            ativacaoResumo: sha(codigo),
            senhaResumo: 'x',
            segundoFator: 'y',
            usuario: 'p10',
          }),
        )
        .catch((x: unknown) => x);
      expect(String((deNovo as { codigo?: string }).codigo ?? deNovo)).toContain('ativacao-invalida');

      const agora = new Date().toISOString();
      const bloqueioAte = daqui(15);
      for (let i = 0; i < 3; i++)
        expect(
          await atendimento.gravar(contexto(m), T('operadora.portal.entrada'), (g) =>
            g.tentativaPortal({ id: criada.id, acertou: false, agora, limite: 3, bloqueioAte }),
          ),
        ).toEqual({ id: criada.id, alteradas: 1 });
      const bloqueada = await atendimento.acessoParaEntrada(contexto(m), { login: LOGIN });
      expect(bloqueada?.bloqueadoAte).not.toBeNull();
      expect(bloqueada?.tentativas).toBe(0);
      expect(
        await atendimento.gravar(contexto(m), T('operadora.portal.entrada'), (g) =>
          g.tentativaPortal({ id: criada.id, acertou: true, agora, limite: 3, bloqueioAte }),
        ),
      ).toEqual({ id: criada.id, alteradas: 0 });

      const v = bloqueada?.versao ?? 0;
      const alterada = await atendimento.gravar(contexto(m), T('operadora.portal.acesso-alterado'), (g) =>
        g.alterarAcesso({ id: criada.id, versao: v, usuario: 'p10', funcoes: '1,7', tipoAtendimento: null }),
      );
      const funcoes = await ler(
        `SELECT fp.codigo, cf.excluido_em FROM conta_portal_prestador_funcao cf
         JOIN funcao_portal_prestador fp ON fp.id = cf.funcao_portal_prestador_id
        WHERE cf.conta_portal_prestador_id = ? ORDER BY fp.ordem`,
        [criada.id],
      );
      expect(funcoes.map((f) => [f['codigo'], f['excluido_em'] === null])).toEqual([
        ['solicitar', true],
        ['consultar', false],
        ['protocolo', true],
      ]);

      await atendimento.gravar(contexto(m), T('operadora.portal.acesso-reemitido'), (g) =>
        g.reemitirAcesso({
          id: criada.id,
          versao: alterada.versao,
          usuario: 'p10',
          ativacaoResumo: sha('novo-codigo'),
          ativacaoValidade: daqui(60),
        }),
      );
      const reemitida = await atendimento.acessoParaEntrada(contexto(m), {
        ativacaoResumo: sha('novo-codigo'),
      });
      expect(reemitida).toMatchObject({
        situacao: 'pendente',
        senhaResumo: null,
        segundoFator: null,
        bloqueadoAte: null,
      });
    });

    it('documento: guarda, registra, entra na fila, abre conferido, aceita; recusa exige motivo; decidido não volta', async () => {
      const conteudo = new TextEncoder().encode(`p10 documento sintético ${Date.now()}`);
      const nome = 'p10-alvara.pdf';
      const g = await pedidos.guardarDocumento(contexto(m), { conteudo, nome });
      const regra = (
        await pedidos.incluirRegra(
          contexto(m),
          {
            operadora: m.operadora,
            tipoPrestador: null,
            natureza: null,
            descricao: 'P10 alvará sintético',
            obrigatorio: true,
            extensoes: 'pdf',
            tamanhoMaximoKb: 1024,
          },
          trilhaTela(m, 'regra_arquivo_prestador', 'operadora.portal.regra-arquivo'),
        )
      ).id;
      const doc = await pedidos.registrarDocumento(
        contexto(m),
        {
          prestador: m.prestador,
          contaPortal: null as unknown as number,
          regra: Number(regra),
          arquivo: g.id,
          nome,
          sha256: sha(conteudo),
        },
        trilhaTela(m, 'arquivo_enviado_prestador', 'operadora.portal.documento-enviado'),
      );
      const fila = await pedidos.documentosDaFila(contexto(m), 'recebido');
      expect(fila.find((d) => d.id === doc.id)).toMatchObject({
        situacao: 'recebido',
        prestador: m.prestador,
      });
      expect(await pedidos.documentosDaFila(contexto(m, m.outroEst), null)).not.toContainEqual(
        expect.objectContaining({ id: doc.id }),
      );
      expect(
        (await pedidos.conteudoDoDocumento(contexto(m), doc.id))?.conteudo.equals(Buffer.from(conteudo)),
      ).toBe(true);
      expect(await pedidos.conteudoDoDocumento(contexto(m, m.outroEst), doc.id)).toBeNull();

      const T2 = trilhaTela(m, 'arquivo_enviado_prestador', 'operadora.portal.documento-analisado');
      const semMotivo = await pedidos
        .analisarDocumento(
          contexto(m),
          { id: doc.id, versao: 1, acao: 'recusar', motivo: ' ', analista: m.usuario },
          T2,
        )
        .catch((x: unknown) => x);
      expect(JSON.stringify(semMotivo)).toContain('recusa-sem-motivo');
      const aceito = await pedidos.analisarDocumento(
        contexto(m),
        { id: doc.id, versao: 1, acao: 'aceitar', motivo: null, analista: m.usuario },
        T2,
      );
      expect(aceito.situacao).toBe('aceito');
      const [linha] = await ler(
        'SELECT situacao, analisado_por, analisado_em IS NOT NULL AS analisado FROM arquivo_enviado_prestador WHERE id = ?',
        [doc.id],
      );
      expect(linha).toMatchObject({ situacao: 'aceito', analisado_por: m.usuario });
      const deNovo = await pedidos
        .analisarDocumento(
          contexto(m),
          { id: doc.id, versao: aceito.versao, acao: 'recusar', motivo: 'Vencido', analista: m.usuario },
          T2,
        )
        .catch((x: unknown) => x);
      expect(JSON.stringify(deNovo)).toContain('documento-ja-analisado');
      const trilhas = await ler(
        "SELECT id FROM trilha_auditoria WHERE entidade = 'arquivo_enviado_prestador' AND entidade_id = ?",
        [doc.id],
      );
      expect(trilhas.length).toBeGreaterThanOrEqual(2);
    });
  },
);
