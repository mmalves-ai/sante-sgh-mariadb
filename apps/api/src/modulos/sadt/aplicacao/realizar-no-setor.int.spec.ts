// A realização do exame de imagem sem consumo padrão, no MariaDB real (cliente de teste; massa SINTÉTICA): antes dela o
// exame não chega à fila do laudo; depois chega, com quem e quando, recebido uma vez e sem mudar a situação. O exame de
// laboratório, a versão velha e a repetição são recusados sem gravar nada.
import { ErroOperacao, NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { PortaSadtPropria } from '../porta-propria.js';
import {
  CLIENTE,
  contexto,
  limparMassaSadt,
  type MassaSadt,
  montarMassaSadt,
  SEM_BANCO,
} from './copia.spec-util.js';
import { filaDeLaudos } from './laudo-leituras.js';
import { ServicoPedidoSadt } from './pedido-propria.js';

const CORR = { cliente: CLIENTE, correlacao: 't-realizar' };
const codigoDe = (e: unknown) => (e instanceof ErroOperacao ? String(e.problema['codigo'] ?? '') : String(e));

describe.skipIf(SEM_BANCO)('realização do exame de imagem no setor (MariaDB, cliente de teste)', () => {
  let nucleo: NucleoProprio;
  let servico: ServicoPedidoSadt;
  let m: MassaSadt | null = null;
  const naFila = async () =>
    (await nucleo.lerSomente(CORR, (l) => filaDeLaudos(l, m!.base.est, m!.setorImagem))).some(
      (x) => x.item === m!.itemImagem,
    );

  beforeAll(async () => {
    nucleo = new NucleoProprio();
    m = await montarMassaSadt(nucleo, 'RLZ');
    servico = new ServicoPedidoSadt(nucleo);
  }, 120_000);
  afterAll(async () => {
    if (m) {
      await nucleo.escrever(CORR, (e) =>
        e.executar('DELETE FROM item_exame_evento WHERE exame_item_id = ?', [m!.itemImagem]),
      );
      await limparMassaSadt(nucleo, m);
    }
    await nucleo?.encerrar();
  });

  it('setor sem tipo definido: o exame aparece em "Outros setores" e aceita a realização; a hemodinâmica não', async () => {
    const c = contexto(m!);
    const porta = new PortaSadtPropria(nucleo);
    const { hoje } = await porta.relogio(c);
    const tipo = (t: string) =>
      nucleo.escrever(CORR, (e) =>
        e.executar('UPDATE setor_diagnostico SET tipo = ? WHERE id = ?', [t, m!.setorImagem]),
      );
    const achar = async (setor: 'laboratorio' | 'imagem' | 'outros') =>
      (await porta.examesDoSetor(c, { setor, inicio: hoje, fim: hoje })).itens.find(
        (x) => x.id === m!.itemImagem,
      );
    expect(await achar('imagem')).toMatchObject({ setor: 'imagem', admiteRealizacao: true });
    expect(await achar('outros')).toBeUndefined();
    try {
      for (const t of ['outro', 'medicina_nuclear']) {
        await tipo(t);
        expect(await achar('outros')).toMatchObject({
          setor: 'outros',
          setorNome: 'SETOR I SINTETICO',
          admiteRealizacao: true,
        });
        expect(await achar('laboratorio')).toBeUndefined();
      }
      await tipo('hemodinamica');
      expect(await achar('outros')).toBeUndefined();
      expect(
        await servico
          .realizarNoSetor(c, { exames: [{ id: m!.itemImagem, versao: null }] })
          .then(() => 'gravou', codigoDe),
      ).toBe('realizacao-no-registro-proprio');
    } finally {
      await tipo('imagem');
    }
  }, 60_000);

  it('leva o exame à fila do laudo, uma vez só', async () => {
    const c = contexto(m!);
    const lerExame = () => new PortaSadtPropria(nucleo).exame(c, m!.itemImagem);
    const antes = await lerExame();
    expect(antes?.realizadoEm).toBeNull();
    expect(await naFila()).toBe(false);
    const tentar = (id: number, versao: string | null) =>
      servico.realizarNoSetor(c, { exames: [{ id, versao }] }).then(() => 'gravou', codigoDe);
    expect(await tentar(m!.itemImagem, '2000-01-01T00:00:00')).toBe('versao-divergente');
    expect(await tentar(m!.itemLab, null)).toBe('realizacao-no-laboratorio');
    expect(await naFila()).toBe(false);

    const r = await servico.realizarNoSetor(c, {
      exames: [{ id: m!.itemImagem, versao: antes?.versao ?? null }],
    });
    expect({ id: r.id, realizados: r.realizados, semBaixa: r.semBaixa }).toEqual({
      id: m!.itemImagem,
      realizados: 1,
      semBaixa: 0,
    });
    const depois = await lerExame();
    expect(depois?.realizadoEm).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/);
    expect(depois?.estado).toBe(antes?.estado);
    expect(await naFila()).toBe(true);
    const g = await nucleo.lerSomente(CORR, (l) =>
      l.uma(
        `SELECT ei.realizado_por_usuario_id AS usuario, (SELECT COUNT(*) FROM item_exame_evento ev
            WHERE ev.exame_item_id = ei.id AND ev.evento = 'recebido') AS recebido FROM exame_item ei WHERE ei.id = ?`,
        [m!.itemImagem],
      ),
    );
    expect([Number(g?.['usuario']), Number(g?.['recebido'])]).toEqual([m!.base.usuario, 1]);
    expect(await tentar(m!.itemImagem, null)).toBe('exame-ja-realizado');
  }, 60_000);
});
