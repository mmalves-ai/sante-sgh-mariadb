// Registro dos resolvedores do acesso restrito (C2-011): o registro real é consistente e o validador recusa tipo
// duplicado, rota duplicada entre fatias, SQL que não é só a leitura do paciente pelo id e rota sem paciente sem motivo.
import { describe, expect, it } from 'vitest';
import { RESOLVEDORES_DE_ROTA } from '../acesso-restrito.interceptor.js';
import {
  FATIAS_RESOLVEDORES,
  type FatiaResolvedores,
  RECURSOS_BASE,
  recursoConhecido,
  SEM_PACIENTE_DE_ROTA,
  sqlDeResolvedorValido,
  validarRegistro,
} from './index.js';

const vazia = (f: Partial<FatiaResolvedores> = {}): FatiaResolvedores => ({
  recursos: {},
  rotas: [],
  semPaciente: [],
  ...f,
});
const BASE = { recursos: RECURSOS_BASE, rotas: [] };

describe('registro dos resolvedores do acesso restrito', () => {
  it('o registro real é consistente, sem rota repetida (com as de base) e com as 7 fatias', () => {
    expect(Object.keys(FATIAS_RESOLVEDORES).sort()).toEqual(
      [
        'cirurgia',
        'enfermagem',
        'internacao',
        'pep-nutricao-farmacia',
        'sadt-a',
        'sadt-b',
        'servico-social',
      ].sort(),
    );
    expect(validarRegistro(FATIAS_RESOLVEDORES, BASE)).toEqual([]);
    const fontes = [...RESOLVEDORES_DE_ROTA, ...SEM_PACIENTE_DE_ROTA].map((r) => r.rota.source);
    expect(fontes.length).toBe(new Set(fontes).size);
    for (const r of RESOLVEDORES_DE_ROTA) expect(recursoConhecido(r.recurso)).toBe(true);
    expect(recursoConhecido('inexistente')).toBe(false);
  });

  it('tipo duplicado (entre fatias ou com a base) falha', () => {
    const sql = 'SELECT paciente_id FROM pedido_exame WHERE id = ?';
    const e = validarRegistro(
      {
        a: vazia({ recursos: { 'pedido-exame': sql } }),
        b: vazia({ recursos: { 'pedido-exame': sql, atendimento: sql } }),
      },
      BASE,
    );
    expect(e).toEqual([
      'b: tipo "pedido-exame" duplicado (já em a)',
      'b: tipo "atendimento" duplicado (já em base)',
    ]);
  });

  it('rota duplicada entre arquivos (resolvedor ou sem paciente) falha', () => {
    const sql = 'SELECT paciente_id FROM pedido_exame WHERE id = ?';
    const rota = /^\/api\/sadt\/pedidos\/:id(?:\/|$)/;
    const e = validarRegistro(
      {
        a: vazia({
          recursos: { 'pedido-exame': sql },
          rotas: [{ rota, param: 'id', recurso: 'pedido-exame' }],
        }),
        b: vazia({
          semPaciente: [{ rota: /^\/api\/sadt\/pedidos\/:id(?:\/|$)/, motivo: 'catálogo de exames' }],
        }),
      },
      BASE,
    );
    expect(e).toHaveLength(1);
    expect(e[0]).toMatch(/^b: rota .* duplicada \(já em a\)$/);
  });

  it('SQL que não é só SELECT paciente_id ... WHERE id = ? falha', () => {
    for (const ok of [
      'SELECT paciente_id FROM pedido_exame WHERE id = ?',
      'SELECT p.paciente_id FROM item_pedido i JOIN pedido_exame p ON p.id = i.pedido_id WHERE i.id = ?',
      'SELECT COALESCE(t.paciente_id, r.paciente_id) AS paciente_id FROM teste t LEFT JOIN requisicao r ON r.id = t.requisicao_id WHERE t.id = ?',
    ])
      expect(sqlDeResolvedorValido(ok)).toBe(true);
    for (const ruim of [
      'SELECT nome FROM paciente WHERE id = ?',
      'SELECT paciente_id FROM pedido_exame WHERE codigo = ?',
      'SELECT paciente_id FROM pedido_exame WHERE id = ? FOR UPDATE',
      'SELECT paciente_id FROM pedido_exame WHERE id = ?; DELETE FROM paciente WHERE id = ?',
      'SELECT paciente_id FROM a UNION SELECT paciente_id FROM b WHERE id = ?',
      'SELECT paciente_id FROM pedido_exame WHERE estabelecimento_id = ? AND id = ?',
      'UPDATE pedido_exame SET paciente_id = 1 WHERE id = ?',
      'SELECT paciente_id FROM pedido_exame -- WHERE id = ?',
      'SELECT COALESCE(t.paciente_id) AS paciente_id FROM teste t WHERE t.id = ?',
      'SELECT COALESCE(t.paciente_id, t.nome) AS paciente_id FROM teste t WHERE t.id = ?',
      'SELECT COALESCE(t.paciente_id, (SELECT 1)) AS paciente_id FROM teste t WHERE t.id = ?',
      'SELECT COALESCE(t.paciente_id, r.paciente_id) AS outro FROM teste t LEFT JOIN r ON r.id = t.r WHERE t.id = ?',
    ])
      expect(sqlDeResolvedorValido(ruim), ruim).toBe(false);
    expect(
      validarRegistro(
        { a: vazia({ recursos: { 'pedido-exame': 'SELECT * FROM pedido_exame WHERE id = ?' } }) },
        BASE,
      ),
    ).toEqual(['a: SQL do tipo "pedido-exame" não é SELECT paciente_id ... WHERE id = ?']);
  });

  it('rota sem paciente sem motivo falha; resolvedor com recurso sem SQL ou parâmetro fora da rota falha', () => {
    const e = validarRegistro(
      {
        a: vazia({
          semPaciente: [{ rota: /^\/api\/sadt\/catalogo\/:id(?:\/|$)/, motivo: ' ' }],
          rotas: [
            { rota: /^\/api\/sadt\/laudos\/:id(?:\/|$)/, param: 'id', recurso: 'laudo' },
            { rota: /^\/api\/sadt\/itens\/:id(?:\/|$)/, param: 'item', recurso: 'atendimento' },
          ],
        }),
      },
      BASE,
    );
    expect(e).toEqual([
      expect.stringMatching(/^a: recurso "laudo" sem SQL no registro$/),
      expect.stringMatching(/^a: parâmetro "item" fora da rota/),
      expect.stringMatching(/^a: rota sem paciente .* sem motivo$/),
    ]);
  });
});
