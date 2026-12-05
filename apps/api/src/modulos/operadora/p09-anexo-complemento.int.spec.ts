// P09 (08-SGO L103): integração da resposta ao complemento pelo portal com anexos, na porta própria da autorização,
// contra o MariaDB real (cliente f22_o2) e a porta de arquivos do ambiente (ARQUIVOS_RAIZ). Massa sintética "P09".
// Contrato de efeito: o pedido volta a em_analise, o histórico ganha o evento complemento_resposta com os nomes dos
// anexos, cada anexo vira uma linha em anexo_complemento_autorizacao ligada ao evento (ordem, tipo e tamanho conferidos
// pelo conteúdo, SHA-256, arquivo na porta com a guarda legal) e a operadora lê a lista e o conteúdo; recusas: tipo fora
// de PDF/PNG/JPEG (nada gravado, nenhum arquivo novo), pedido de outro prestador, outro estabelecimento não vê o anexo.
// Escrito, não rodado (trabalho leve de 05/12). SGH_NUCLEO_SEM_BANCO=1 pula este arquivo.
import { createHash } from 'node:crypto';
import { NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { desligarMapaEstabelecimentos, ligarMapaEstabelecimentos } from '../cadastro/contexto-nucleo.js';
import { PortaAutorizacaoOperadoraPropria } from './autorizacao-porta-propria.js';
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

const LOGIN = 'p09.complemento@exemplo.test';
const PDF = new Uint8Array(Buffer.from(`%PDF-1.4\nP09 laudo sintetico ${Date.now()}\n`));
const PNG = new Uint8Array([
  0x89,
  0x50,
  0x4e,
  0x47,
  0x0d,
  0x0a,
  0x1a,
  0x0a,
  0x50,
  0x30,
  0x39,
  Date.now() % 251,
]);
const sha = (b: Uint8Array) => createHash('sha256').update(b).digest('hex');

describe.skipIf(SEM_BANCO)('P09: anexos da resposta ao complemento pelo portal (MariaDB, f22_o2)', () => {
  let nucleo: NucleoProprio;
  let porta: PortaAutorizacaoOperadoraPropria;
  let m: MassaOperadora;
  let conta = 0;
  const ler = (sql: string, p: unknown[] = []) =>
    nucleo.lerSomente({ cliente: CLIENTE, correlacao: 'tp09' }, (l) => l.consultar(sql, p));
  const T = (ev: string) => trilhaTela(m, 'pedido_autorizacao_plano', ev);
  // Na ordem das FKs: o anexo aponta para o histórico, o pedido e a conta do portal; sai antes deles.
  const limpar = () =>
    nucleo.escrever({ cliente: CLIENTE, correlacao: 'tp09' }, async (e) => {
      await e.executar('DELETE FROM anexo_complemento_autorizacao WHERE estabelecimento_id IN (?, ?)', [
        m.est,
        m.outroEst,
      ]);
      await e.executar('DELETE FROM conta_portal_prestador WHERE login = ?', [LOGIN]);
    });

  beforeAll(async () => {
    nucleo = new NucleoProprio();
    expect((await nucleo.cliente(CLIENTE)).banco).toBe(`cliente_${CLIENTE}`);
    m = await prepararMassa(nucleo);
    // A guarda do anexo resolve o estabelecimento pelo mapa da API, como em produção.
    desligarMapaEstabelecimentos();
    await ligarMapaEstabelecimentos(CLIENTE, nucleo);
    await limpar();
    await limparNegocio(nucleo, m);
    conta = await nucleo.escrever({ cliente: CLIENTE, correlacao: 'tp09' }, async (e) => {
      await e.executar(
        `INSERT INTO conta_portal_prestador (operadora_saude_id, prestador_rede_id, login, situacao, credencial_pendente, criado_em)
         VALUES (?, ?, ?, 'convidada', TRUE, NOW(3))`,
        [m.operadora, m.prestador, LOGIN],
      );
      const [r] = await e.consultar('SELECT id FROM conta_portal_prestador WHERE login = ?', [LOGIN]);
      return Number(r?.['id']);
    });
    porta = new PortaAutorizacaoOperadoraPropria(
      nucleo,
      CLIENTE,
      { elegibilidade: async () => null },
      { prestador: async () => null, prestadores: async () => ({ itens: [], proxima: null }) },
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

  const pedidoPendente = async (protocolo: string) => {
    const r = await porta.gravar(contexto(m), T('operadora.autorizacao.registrada'), (g) =>
      g.registrar({
        operadora: m.operadora,
        beneficiario: m.beneficiario,
        carteirinha: 'P09000001',
        prestador: m.prestador,
        executante: null,
        guiaPrincipal: null,
        tipoGuia: m.tipoGuia,
        carater: 'E',
        altaComplexidade: false,
        origem: m.origemGuia,
        protocolo,
        solicitadaEm: new Date().toISOString(),
        prazoTipo: 'padrao',
        prazoEm: new Date(Date.now() + 5 * 86_400_000).toISOString(),
        cid: 'Z00',
        indicacaoClinica: 'Indicação clínica sintética',
        profissional: { nome: 'MEDICO SINTETICO', conselho: 'CRM', numero: '902090', uf: 'SP' },
        internacao: null,
        itens: [],
        usuario: 'p09.teste',
      }),
    );
    await porta.gravar(contexto(m), T('operadora.autorizacao.complemento-pedido'), (g) =>
      g.pedirComplemento({ id: r.id, versao: r.versao, usuario: 'p09.teste', pedido: 'Envie o laudo' }),
    );
    return r.id;
  };
  const responder = (
    id: number,
    versao: number,
    anexos: { nome: string; bytes: Uint8Array }[],
    prestador = m.prestador,
  ) =>
    porta.gravar(contexto(m), T('operadora.portal.complemento-respondido'), (g) =>
      g.responderComplementoPortal({
        id,
        versao,
        usuario: 'portal-prestador',
        prestador,
        acesso: conta,
        resposta: 'Segue o laudo pedido',
        anexos,
      }),
    );

  it('grava a resposta com dois anexos ligados ao evento; a operadora lista e abre o conteúdo conferido', async () => {
    const id = await pedidoPendente('P09-A1');
    const r = await responder(id, 2, [
      { nome: 'laudo.pdf', bytes: PDF },
      { nome: 'exame.png', bytes: PNG },
    ]);
    expect(r).toMatchObject({ id, versao: 3 });
    expect(r.anexos).toHaveLength(2);
    const [p] = await ler('SELECT situacao FROM pedido_autorizacao_plano WHERE id = ?', [id]);
    expect(p).toMatchObject({ situacao: 'em_analise' });
    const [h] = await ler('SELECT evento, texto FROM pedido_autorizacao_plano_historico WHERE id = ?', [
      r.evento,
    ]);
    expect(h).toMatchObject({
      evento: 'complemento_resposta',
      texto: 'Segue o laudo pedido [anexos: laudo.pdf, exame.png]',
    });
    const linhas = await ler(
      `SELECT pedido_autorizacao_plano_historico_id AS evento, prestador_rede_id, conta_portal_prestador_id, ordem,
              tipo_mime, tamanho_bytes, hash_sha256, arquivo_id, estabelecimento_id
         FROM anexo_complemento_autorizacao WHERE pedido_autorizacao_plano_id = ? ORDER BY ordem`,
      [id],
    );
    expect(
      linhas.map((x) => [
        Number(x['evento']),
        Number(x['ordem']),
        x['tipo_mime'],
        Number(x['tamanho_bytes']),
      ]),
    ).toEqual([
      [r.evento, 1, 'application/pdf', PDF.length],
      [r.evento, 2, 'image/png', PNG.length],
    ]);
    expect(linhas[0]).toMatchObject({ hash_sha256: sha(PDF), estabelecimento_id: m.est });
    const [arq] = await ler('SELECT retencao_ate FROM arquivo WHERE id = ?', [linhas[0]?.['arquivo_id']]);
    expect(arq?.['retencao_ate']).not.toBeNull();

    const lista = await porta.anexosDoComplemento(contexto(m), id);
    expect(lista.map((x) => [x.evento, x.ordem, x.nome, x.tipo, x.por])).toEqual([
      [r.evento, 1, 'laudo.pdf', 'application/pdf', LOGIN],
      [r.evento, 2, 'exame.png', 'image/png', LOGIN],
    ]);
    const aberto = await porta.anexoDoComplemento(contexto(m), lista[0]!.id);
    expect(aberto).toMatchObject({
      autorizacao: id,
      nome: 'laudo.pdf',
      tipo: 'application/pdf',
      sha256: sha(PDF),
    });
    expect(Buffer.compare(aberto!.bytes, Buffer.from(PDF))).toBe(0);
    // Do prestador: só o dele; outro prestador não abre.
    expect(await porta.anexoDoComplemento(contexto(m), lista[0]!.id, m.prestador)).not.toBeNull();
    expect(await porta.anexoDoComplemento(contexto(m), lista[0]!.id, m.prestador + 999_999)).toBeNull();
    // Outro estabelecimento não vê nem abre.
    expect(await porta.anexosDoComplemento(contexto(m, m.outroEst), id)).toEqual([]);
    expect(await porta.anexoDoComplemento(contexto(m, m.outroEst), lista[0]!.id)).toBeNull();
  });

  it('recusa tipo fora de PDF/PNG/JPEG e pedido de outro prestador sem gravar nada', async () => {
    const id = await pedidoPendente('P09-A2');
    const antes = await ler('SELECT COUNT(*) AS n FROM arquivo');
    const tipo = await responder(id, 2, [{ nome: 'x.exe', bytes: new Uint8Array([0x4d, 0x5a, 1, 2]) }]).catch(
      (e: unknown) => codigoDe(e),
    );
    expect(tipo).toBe('anexo-tipo');
    const outro = await responder(id, 2, [{ nome: 'laudo.pdf', bytes: PDF }], m.prestador + 999_999).catch(
      (e: unknown) => codigoDe(e),
    );
    expect(outro).toBe('autorizacao-inexistente');
    const [p] = await ler('SELECT situacao, versao FROM pedido_autorizacao_plano WHERE id = ?', [id]);
    expect(p).toMatchObject({ situacao: 'pendente', versao: 2 });
    expect(
      await ler('SELECT id FROM anexo_complemento_autorizacao WHERE pedido_autorizacao_plano_id = ?', [id]),
    ).toEqual([]);
    expect(await ler('SELECT COUNT(*) AS n FROM arquivo')).toEqual(antes);
  });
});
