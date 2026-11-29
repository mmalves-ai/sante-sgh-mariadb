// Cliente do caráter do atendimento da conta (decisão 72): URL, corpo, cabeçalhos, contrato e a recusa como erro.
import { describe, expect, it } from 'vitest';
import { informarCaraterAtendimento, lerCaraterAtendimento } from './api-carater-atendimento.js';

const json = (corpo: unknown, status = 200) =>
  new Response(JSON.stringify(corpo), {
    status,
    headers: { 'content-type': status >= 400 ? 'application/problem+json' : 'application/json' },
  });

describe('api do caráter do atendimento', () => {
  it('lê o caráter (vazio) e as opções pelo contrato', async () => {
    let url = '';
    const r = await lerCaraterAtendimento(10, async (u) => {
      url = String(u);
      return json({
        contaId: 10,
        atendimentoId: 100,
        carater: null,
        opcoes: [{ codigo: '1', descricao: 'Eletivo' }],
      });
    });
    expect(url).toBe('/api/faturamento/contas/10/carater-atendimento');
    expect(r.carater).toBeNull();
    expect(r.opcoes[0]?.codigo).toBe('1');
  });

  it('informa: POST com o código, csrf e chave de idempotência', async () => {
    let pedido: RequestInit | undefined;
    const r = await informarCaraterAtendimento(10, '2', async (_u, i) => {
      pedido = i;
      return json({ contaId: 10, atendimentoId: 100, codigo: '2' });
    });
    expect(pedido?.method).toBe('POST');
    expect(JSON.parse(String(pedido?.body))).toEqual({ codigo: '2' });
    const h = pedido?.headers as Record<string, string>;
    expect(h['idempotency-key']).toMatch(/^web-/);
    expect(h).toHaveProperty('x-csrf');
    expect(r).toEqual({ contaId: 10, atendimentoId: 100, codigo: '2' });
  });

  it('recusa da API vira erro', async () => {
    await expect(
      informarCaraterAtendimento(10, '1', async () =>
        json({ type: 'about:blank', title: 'Recusado', status: 409, detail: 'Já tem caráter.' }, 409),
      ),
    ).rejects.toBeTruthy();
  });
});
