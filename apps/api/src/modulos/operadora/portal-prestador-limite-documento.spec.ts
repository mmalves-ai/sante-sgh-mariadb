// P10: o limite de pedidos de credenciamento por documento vale também para pedidos simultâneos (a marca do documento é
// reservada antes da gravação) e é devolvido quando o domínio recusa o pedido ou quando o pedido já estava gravado.
import { describe, expect, it } from 'vitest';
import { ErroProblema } from '../../problema.filter.js';
import {
  PEDIDOS_CREDENCIAMENTO_POR_DOCUMENTO_DIA,
  ServicoPortalPrestador,
} from './portal-prestador-servico.js';

type Args = ConstructorParameters<typeof ServicoPortalPrestador>;

function servico(): ServicoPortalPrestador {
  const situacoes = { exigir: async () => undefined } as unknown as Args[2];
  return new ServicoPortalPrestador(
    {} as Args[0],
    {} as Args[1],
    situacoes,
    'rede-teste',
    null,
    'produto-teste',
  );
}

const DOC = '12.345.678/0001-90';
const espera = () => new Promise<void>((r) => setTimeout(r, 5));

describe('ServicoPortalPrestador.pedidoPublico: limite por documento', () => {
  it('pedidos simultâneos do mesmo documento: só o teto passa', async () => {
    const s = servico();
    const n = PEDIDOS_CREDENCIAMENTO_POR_DOCUMENTO_DIA + 4;
    const r = await Promise.allSettled(
      Array.from({ length: n }, (_, i) =>
        s.pedidoPublico('1', `10.0.0.${i + 1}`, DOC, 'pedido', async () => {
          await espera();
          return i;
        }),
      ),
    );
    expect(r.filter((x) => x.status === 'fulfilled')).toHaveLength(PEDIDOS_CREDENCIAMENTO_POR_DOCUMENTO_DIA);
    const recusados = r.filter((x): x is PromiseRejectedResult => x.status === 'rejected');
    expect(recusados).toHaveLength(n - PEDIDOS_CREDENCIAMENTO_POR_DOCUMENTO_DIA);
    for (const x of recusados) expect((x.reason as ErroProblema).getStatus()).toBe(429);
  });

  it('pedido recusado pelo domínio não ocupa lugar no limite', async () => {
    const s = servico();
    for (let i = 0; i < PEDIDOS_CREDENCIAMENTO_POR_DOCUMENTO_DIA + 2; i++)
      await expect(
        s.pedidoPublico('1', `10.0.1.${i + 1}`, DOC, 'pedido', async () => {
          await espera();
          throw new Error('recusado pelo domínio');
        }),
      ).rejects.toThrow('recusado pelo domínio');
    const ok = await Promise.all(
      Array.from({ length: PEDIDOS_CREDENCIAMENTO_POR_DOCUMENTO_DIA }, (_, i) =>
        s.pedidoPublico('1', `10.0.2.${i + 1}`, DOC, 'pedido', async () => i),
      ),
    );
    expect(ok).toHaveLength(PEDIDOS_CREDENCIAMENTO_POR_DOCUMENTO_DIA);
  });

  it('pedido repetido (já gravado) não ocupa lugar no limite', async () => {
    const s = servico();
    for (let i = 0; i < PEDIDOS_CREDENCIAMENTO_POR_DOCUMENTO_DIA + 2; i++)
      await s.pedidoPublico('1', `10.0.3.${i + 1}`, DOC, 'pedido', async () => 'repetido', {
        novo: () => false,
      });
    const ok = await Promise.all(
      Array.from({ length: PEDIDOS_CREDENCIAMENTO_POR_DOCUMENTO_DIA }, (_, i) =>
        s.pedidoPublico('1', `10.0.4.${i + 1}`, DOC, 'pedido', async () => i),
      ),
    );
    expect(ok).toHaveLength(PEDIDOS_CREDENCIAMENTO_POR_DOCUMENTO_DIA);
    await expect(s.pedidoPublico('1', '10.0.5.1', DOC, 'pedido', async () => 0)).rejects.toBeInstanceOf(
      ErroProblema,
    );
  });
});
