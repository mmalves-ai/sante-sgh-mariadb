// Cliente das pendências de cadastro da migração: a URL e o corpo da marcação "não se aplica", a validação pelo
// contrato e o erro da API (problem details) devolvido como erro.
import { describe, expect, it } from 'vitest';
import { lerPendenciasMigracao, marcarNaoSeAplica } from './api-pendencias-migracao.js';

const json = (corpo: unknown, status = 200) =>
  new Response(JSON.stringify(corpo), {
    status,
    headers: { 'content-type': status >= 400 ? 'application/problem+json' : 'application/json' },
  });

describe('api das pendências da migração', () => {
  it('lista pela regra e página e valida pelo contrato', async () => {
    let url = '';
    const r = await lerPendenciasMigracao('cpf_invalido', 2, 10, async (u) => {
      url = String(u);
      return json({
        regra: 'cpf_invalido',
        pagina: 2,
        tamanho: 10,
        total: 11,
        porRegra: { cns_invalido: 0, cpf_invalido: 11 },
        itens: [
          {
            id: 9,
            regra: 'cpf_invalido',
            gravidade: 'media',
            pacienteId: 3,
            prontuario: null,
            nome: 'A',
            apontadaEm: null,
          },
        ],
      });
    });
    expect(url).toBe('/api/cadastros/pendencias-migracao?regra=cpf_invalido&pagina=2&tamanho=10');
    expect(r.itens[0]?.id).toBe(9);
  });

  it('"não se aplica": POST com o motivo, csrf e chave de idempotência', async () => {
    let pedido: RequestInit | undefined;
    let url = '';
    const r = await marcarNaoSeAplica(9, 'Paciente sem CNS', async (u, i) => {
      url = String(u);
      pedido = i;
      return json({ id: 9, situacao: 'nao_se_aplica' });
    });
    expect(url).toBe('/api/cadastros/pendencias-migracao/9/nao-se-aplica');
    expect(pedido?.method).toBe('POST');
    expect(JSON.parse(String(pedido?.body))).toEqual({ motivo: 'Paciente sem CNS' });
    const h = pedido?.headers as Record<string, string>;
    expect(h['idempotency-key']).toMatch(/^web-/);
    expect(h).toHaveProperty('x-csrf');
    expect(r).toEqual({ id: 9, situacao: 'nao_se_aplica' });
  });

  it('recusa da API vira erro', async () => {
    await expect(
      marcarNaoSeAplica(9, 'x', async () =>
        json(
          { type: 'about:blank', title: 'Recusado', status: 409, detail: 'A pendência já foi tratada.' },
          409,
        ),
      ),
    ).rejects.toBeTruthy();
  });
});
