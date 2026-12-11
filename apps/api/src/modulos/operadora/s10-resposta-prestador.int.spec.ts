// S10-Q3: integração da resposta do prestador a uma interação do protocolo de atendimento, pelo portal, na porta própria
// do atendimento, contra o MariaDB real (cliente f22_o2) e a porta de arquivos do ambiente (ARQUIVOS_RAIZ). Massa
// sintética "S10Q3". Contrato de efeito: a versão do protocolo sobe sem mudar a situação; o andamento
// `resposta_prestador` entra com o texto e o nome do anexo; a resposta vira uma linha em resposta_prestador_interacao
// ligada à interação e ao andamento (anexo: nome, tipo e tamanho conferidos pelo conteúdo, SHA-256 e o arquivo na porta
// com a guarda legal); a operadora lista e abre o conteúdo; a interação segue pedindo resposta só até a resposta (o
// serviço exclui o andamento gerado). Recusas sem gravar nada: anexo fora de PDF/PNG/JPEG, texto curto, protocolo de
// outro prestador, interação que não é `interacao`, protocolo encerrado. Escrito, não rodado. SGH_NUCLEO_SEM_BANCO=1
// pula este arquivo.
import { createHash } from 'node:crypto';
import { NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { desligarMapaEstabelecimentos, ligarMapaEstabelecimentos } from '../cadastro/contexto-nucleo.js';
import { PortaAtendimentoOperadoraPropria } from './atendimento-porta-propria.js';
import {
  CLIENTE,
  codigoDe,
  contexto,
  limparNegocio,
  type MassaOperadora,
  prepararMassa,
  SEM_BANCO,
  trilhaTela,
} from './infra/massa-operadora.spec-util.js';

const LOGIN = 's10q3.portal@exemplo.test';
const PDF = new Uint8Array(Buffer.from(`%PDF-1.4\nS10Q3 resposta sintetica ${Date.now()}\n`));
const sha = (b: Uint8Array) => createHash('sha256').update(b).digest('hex');

describe.skipIf(SEM_BANCO)('S10-Q3: resposta do prestador à interação do protocolo (MariaDB, f22_o2)', () => {
  let nucleo: NucleoProprio;
  let porta: PortaAtendimentoOperadoraPropria;
  let m: MassaOperadora;
  let conta = 0;
  let n = 0;
  const ler = (sql: string, p: unknown[] = []) =>
    nucleo.lerSomente({ cliente: CLIENTE, correlacao: 'ts10q3' }, (l) => l.consultar(sql, p));
  const T = (ev: string) => trilhaTela(m, 'protocolo_beneficiario', ev);
  const limpar = () =>
    nucleo.escrever({ cliente: CLIENTE, correlacao: 'ts10q3' }, async (e) => {
      await e.executar('DELETE FROM resposta_prestador_interacao WHERE estabelecimento_id IN (?, ?)', [
        m.est,
        m.outroEst,
      ]);
      await e.executar('DELETE FROM conta_portal_prestador WHERE login = ?', [LOGIN]);
    });

  beforeAll(async () => {
    nucleo = new NucleoProprio();
    expect((await nucleo.cliente(CLIENTE)).banco).toBe(`cliente_${CLIENTE}`);
    m = await prepararMassa(nucleo);
    desligarMapaEstabelecimentos();
    await ligarMapaEstabelecimentos(CLIENTE, nucleo);
    await limpar();
    await limparNegocio(nucleo, m);
    conta = await nucleo.escrever({ cliente: CLIENTE, correlacao: 'ts10q3' }, (e) =>
      e.inserir(
        // Conta ativa com credencial (ck_conta_portal_prestador_credencial): resumo e segredo sintéticos.
        `INSERT INTO conta_portal_prestador (operadora_saude_id, prestador_rede_id, login, situacao, resumo_senha,
           segredo_segundo_fator_cifrado, ativada_em, criado_em, versao)
         VALUES (?, ?, ?, 'ativa', 'resumo-sintetico-s10q3', 'segredo-sintetico-s10q3', NOW(3), NOW(3), 1)`,
        [m.operadora, m.prestador, LOGIN],
      ),
    );
    porta = new PortaAtendimentoOperadoraPropria(
      nucleo,
      CLIENTE,
      { elegibilidade: async () => null, vias: async () => [] },
      { prestador: async () => null },
    );
  }, 120_000);
  afterAll(async () => {
    if (m) {
      await limpar();
      await limparNegocio(nucleo, m);
    }
    desligarMapaEstabelecimentos();
    await nucleo?.encerrar();
  });

  /** Um protocolo do prestador com uma interação da operadora; devolve o id, a versão e o andamento da interação. */
  const protocoloComInteracao = async (prestador = m.prestador) => {
    const id = await nucleo.escrever({ cliente: CLIENTE, correlacao: 'ts10q3' }, (e) =>
      e.inserir(
        `INSERT INTO protocolo_beneficiario (estabelecimento_id, numero_protocolo, origem_protocolo_id, beneficiario_plano_id,
           prestador_rede_id, motivo_contato_beneficiario_id, aberto_em, prazo_em, detalhe, criado_em, versao)
         VALUES (?, ?, ?, ?, ?, ?, NOW(3), NOW(3) + INTERVAL 5 DAY, 'Relato sintético', NOW(3), 1)`,
        [m.est, `S10Q3-${++n}-${Date.now()}`, m.origemProtocolo, m.beneficiario, prestador, m.motivoContato],
      ),
    );
    const { versao } = await porta.gravar(contexto(m), T('interacao'), (g) =>
      g.interagir({
        id,
        versao: 1,
        situacao: 'aberto',
        texto: 'Envie o laudo do exame',
        usuario: 'x',
      } as never),
    );
    const [a] = await ler(
      "SELECT id FROM protocolo_beneficiario_andamento WHERE protocolo_beneficiario_id = ? AND acao = 'interacao'",
      [id],
    );
    return { id, versao, interacao: Number(a!['id']) };
  };
  const entrada = (
    p: { id: number; versao: number; interacao: number },
    anexo: Uint8Array | null,
    texto = 'Laudo anexo',
  ) => ({
    id: p.id,
    versao: p.versao,
    usuario: 'portal',
    prestador: m.prestador,
    acesso: conta,
    interacao: p.interacao,
    texto,
    anexo: anexo ? { nome: 'laudo.pdf', bytes: anexo } : null,
  });

  it('grava a resposta com o anexo ligado à interação; a operadora lista e abre o conteúdo conferido', async () => {
    const p = await protocoloComInteracao();
    const r = await porta.gravar(contexto(m), T('resposta'), (g) =>
      g.responderInteracaoPrestador(entrada(p, PDF)),
    );
    expect(r.versao).toBe(p.versao + 1);
    const [prot] = await ler('SELECT situacao FROM protocolo_beneficiario WHERE id = ?', [p.id]);
    expect(prot!['situacao']).toBe('aberto');
    const [and] = await ler(
      'SELECT tipo, acao, mensagem FROM protocolo_beneficiario_andamento WHERE id = ?',
      [r.evento],
    );
    expect(and).toMatchObject({ tipo: 'mensagem', acao: 'resposta_prestador' });
    expect(String(and!['mensagem'])).toContain('[anexo: laudo.pdf]');
    const [linha] = await ler('SELECT * FROM resposta_prestador_interacao WHERE id = ?', [r.resposta]);
    expect(linha).toMatchObject({
      tipo_mime: 'application/pdf',
      hash_sha256: sha(PDF),
      nome_arquivo: 'laudo.pdf',
    });
    expect(Number(linha!['interacao_andamento_id'])).toBe(p.interacao);
    expect(Number(linha!['tamanho_bytes'])).toBe(PDF.length);
    const [arq] = await ler('SELECT retencao_ate FROM arquivo WHERE id = ?', [linha!['arquivo_id']]);
    expect(arq!['retencao_ate']).not.toBeNull();
    const lista = await porta.respostasPrestador(contexto(m), p.id);
    expect(lista).toEqual([
      expect.objectContaining({
        id: r.resposta,
        interacao: p.interacao,
        evento: r.evento,
        prestador: m.prestador,
        acesso: conta,
        texto: 'Laudo anexo',
        anexo: { nome: 'laudo.pdf', tipo: 'application/pdf', tamanho: PDF.length, sha256: sha(PDF) },
        por: LOGIN,
      }),
    ]);
    const anexo = await porta.anexoDaResposta(contexto(m), r.resposta, m.prestador);
    expect(anexo).toMatchObject({ protocolo: p.id, nome: 'laudo.pdf', sha256: sha(PDF) });
    expect(Buffer.compare(anexo!.bytes, Buffer.from(PDF))).toBe(0);
    expect(await porta.anexoDaResposta(contexto(m, m.outroEst), r.resposta)).toBeNull();
    expect(await porta.anexoDaResposta(contexto(m), r.resposta, m.prestador + 999_999)).toBeNull();
    // Responder à própria resposta não é interação: recusa.
    const dupla = await porta
      .gravar(contexto(m), T('resposta'), (g) =>
        g.responderInteracaoPrestador(entrada({ id: p.id, versao: r.versao, interacao: r.evento }, null)),
      )
      .catch((e: unknown) => codigoDe(e));
    expect(dupla).toBe('interacao-inexistente');
  });

  it('sem anexo grava só o texto; recusas não gravam nada nem deixam arquivo', async () => {
    const p = await protocoloComInteracao();
    const r = await porta.gravar(contexto(m), T('resposta'), (g) =>
      g.responderInteracaoPrestador(entrada(p, null, 'Sem laudo ainda')),
    );
    const [linha] = await ler(
      'SELECT arquivo_id, nome_arquivo FROM resposta_prestador_interacao WHERE id = ?',
      [r.resposta],
    );
    expect(linha).toMatchObject({ arquivo_id: null, nome_arquivo: null });
    const arquivosAntes = Number((await ler('SELECT COUNT(*) AS n FROM arquivo'))[0]!['n']);
    const respostasAntes = Number(
      (
        await ler(
          'SELECT COUNT(*) AS n FROM resposta_prestador_interacao WHERE protocolo_beneficiario_id = ?',
          [p.id],
        )
      )[0]!['n'],
    );
    const tenta = (e: ReturnType<typeof entrada>) =>
      porta
        .gravar(contexto(m), T('resposta'), (g) => g.responderInteracaoPrestador(e))
        .catch((x: unknown) => codigoDe(x));
    const v = r.versao;
    expect(await tenta({ ...entrada({ ...p, versao: v }, new Uint8Array([1, 2, 3])) })).toBe('anexo-tipo');
    expect(await tenta(entrada({ ...p, versao: v }, null, 'ok'))).toBe('texto-curto');
    expect(await tenta({ ...entrada({ ...p, versao: v }, PDF), prestador: m.prestador + 999_999 })).toBe(
      'protocolo-de-outro-prestador',
    );
    await nucleo.escrever({ cliente: CLIENTE, correlacao: 'ts10q3' }, (e) =>
      e.executar(
        "UPDATE protocolo_beneficiario SET situacao = 'cancelado', encerrado_em = NOW(3) WHERE id = ?",
        [p.id],
      ),
    );
    expect(await tenta(entrada({ ...p, versao: v }, PDF))).toBe('protocolo-fechado');
    expect(Number((await ler('SELECT COUNT(*) AS n FROM arquivo'))[0]!['n'])).toBe(arquivosAntes);
    expect(
      Number(
        (
          await ler(
            'SELECT COUNT(*) AS n FROM resposta_prestador_interacao WHERE protocolo_beneficiario_id = ?',
            [p.id],
          )
        )[0]!['n'],
      ),
    ).toBe(respostasAntes);
  });
});
