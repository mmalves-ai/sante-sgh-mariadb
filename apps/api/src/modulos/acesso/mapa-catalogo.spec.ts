// Grupos e mapa de permissões com a gestão em memória (dev/ci, sem o banco do cliente): as telas mostram os grupos da
// memória e o catálogo do produto. Fora da memória, sem o núcleo, a leitura segue falhando fechada (503).
import { ServiceUnavailableException } from '@nestjs/common';
import { describe, expect, it } from 'vitest';
import { CATALOGO_COMPLETO } from '../../autorizacao/catalogo.js';
import { ConsultaAcessoController } from './consulta.controller.js';
import type { FonteGestao } from './gestao-fonte.js';

const req = { sgh: { sessao: { rede: 'r', estabelecimentoAtivo: 'aa' } } } as never;
const gestao = (destino: 'memoria' | 'banco') =>
  ({
    destino,
    grupos: async () => [
      { nome: 'SAME', ativo: true, opcoes: [1, 2] },
      { nome: 'MEDICOS', ativo: false, opcoes: [] },
    ],
    versoesDescricaoGrupo: async () => [],
  }) as unknown as FonteGestao;

describe('consulta do acesso sem o banco do cliente', () => {
  it('em memória: todos os grupos da gestão, com a situação e a contagem de ações', async () => {
    const c = new ConsultaAcessoController(null, gestao('memoria'));
    const { grupos } = await c.grupos(req);
    expect(grupos.map((g) => [g.grupo, g.ativo, g.opcoesLegado])).toEqual([
      ['SAME', true, 2],
      ['MEDICOS', false, 0],
    ]);
  });

  it('em memória: o mapa é o catálogo de permissões do produto, por módulo', async () => {
    const c = new ConsultaAcessoController(null, gestao('memoria'));
    const { modulos } = await c.mapa(req);
    expect(modulos.reduce((n, m) => n + m.opcoes, 0)).toBe(CATALOGO_COMPLETO.length);
    const pep = modulos.find((m) => m.nome === 'pep')!;
    const { nos } = await c.mapa(req, String(pep.id));
    expect(nos).toHaveLength(pep.opcoes);
    expect(nos.map((n) => n.permissao)).toContain('pep.modulo.acessar');
    await expect(c.mapa(req, '0')).rejects.toMatchObject({ status: 400 });
  });

  it('sem o núcleo e fora da memória: 503', async () => {
    const c = new ConsultaAcessoController(null, gestao('banco'));
    await expect(c.grupos(req)).rejects.toBeInstanceOf(ServiceUnavailableException);
    await expect(c.mapa(req)).rejects.toBeInstanceOf(ServiceUnavailableException);
  });
});
