// Unidade e contrato da porta das pendências de cadastro da migração (decisão 77): o SQL lê só a tabela do banco do
// cliente (nunca o controle da carga), com a conferência "ainda inválido?"; a porta em memória (some quando corrigido
// ou marcada "não se aplica", paginação e contagem por regra), validada pelo contrato.
import { esquemaConsultaPendenciasCadastro, esquemaPaginaPendenciasCadastro } from '@sgh/contratos';
import type { Leitor } from '@sgh/nucleo';
import { describe, expect, it } from 'vitest';
import {
  ErroPendenciaMemoria,
  lerPendenciaParaTratar,
  listarPendenciasCadastro,
  type PortaPendenciasCadastro,
  PortaPendenciasCadastroMemoria,
  trechoPendencias,
} from './porta.js';

const linha = (id: number, nome: string, aindaInvalido = true) => ({
  id: 100 + id,
  regra: 'cns_invalido' as const,
  gravidade: 'baixa' as const,
  pacienteId: id,
  prontuario: String(1000 + id),
  nome,
  apontadaEm: '2026-11-28T10:00:00.000Z',
  aindaInvalido,
});

describe('pendências de cadastro da migração', () => {
  it('SQL: só a tabela do banco do cliente, entidade paciente, aberta e ainda inválida no cadastro', () => {
    const s = trechoPendencias('cns_invalido');
    expect(s).toContain('FROM pendencia_cadastro_migracao p');
    expect(s).not.toContain('conector_');
    expect(s).toContain("p.entidade = 'paciente'");
    expect(s).toContain("p.situacao = 'aberta'");
    expect(s).toContain("pf.cns NOT REGEXP '^[0-9]{15}$'");
    expect(trechoPendencias('cpf_invalido')).toContain('pf.cpf');
  });

  it('leitura: id da pendência, gravidade e paciente pelo contrato; contagem por regra', async () => {
    const sqls: string[] = [];
    const l = {
      cliente: 'x',
      uma: async (sql: string) => (sqls.push(sql), { n: 1 }),
      consultar: async (sql: string) => (
        sqls.push(sql),
        [{ pendencia_id: 7, gravidade: 'alta', apontada: null, id: 3, numero_prontuario: 55, nome: 'Ana' }]
      ),
    } as unknown as Leitor;
    const r = await listarPendenciasCadastro(l, esquemaConsultaPendenciasCadastro.parse({}));
    expect(esquemaPaginaPendenciasCadastro.parse(r)).toMatchObject({
      total: 1,
      porRegra: { cns_invalido: 1, cpf_invalido: 1 },
      itens: [{ id: 7, gravidade: 'alta', pacienteId: 3, prontuario: '55', nome: 'Ana' }],
    });
    expect(sqls.every((s) => !s.includes('conector_'))).toBe(true);
  });

  it('a pendência a tratar é travada (FOR UPDATE) e some quando não existe', async () => {
    let sql = '';
    const l = { uma: async (s: string) => ((sql = s), null) };
    expect(await lerPendenciaParaTratar(l, 9)).toBeNull();
    expect(sql).toContain('FOR UPDATE');
  });

  it('memória: o corrigido sai, ordem por nome, paginação e contagem por regra', async () => {
    const p = new PortaPendenciasCadastroMemoria([
      linha(1, 'Carla'),
      linha(2, 'Ana'),
      linha(3, 'Bruno', false),
      { ...linha(4, 'Davi'), regra: 'cpf_invalido' },
    ]);
    const r = await p.listar(esquemaConsultaPendenciasCadastro.parse({ tamanho: '1', pagina: '2' }));
    expect(esquemaPaginaPendenciasCadastro.parse(r)).toMatchObject({
      total: 2,
      porRegra: { cns_invalido: 2, cpf_invalido: 1 },
      itens: [{ id: 101, pacienteId: 1, nome: 'Carla' }],
    });
    expect(r.itens[0]).not.toHaveProperty('aindaInvalido');
    expect(esquemaConsultaPendenciasCadastro.safeParse({ regra: 'nome_ausente' }).success).toBe(false);
  });

  it('memória: "não se aplica" tira da lista; recusa a inexistente, a já tratada e o motivo vazio', async () => {
    const p: PortaPendenciasCadastro = new PortaPendenciasCadastroMemoria([
      linha(1, 'Carla'),
      linha(2, 'Ana'),
    ]);
    const ctx = { usuario: 1, estabelecimento: 1, correlacao: 't' };
    await expect(p.naoSeAplica(101, ' ', ctx)).rejects.toMatchObject({ codigo: 'motivo-obrigatorio' });
    await p.naoSeAplica(101, 'Paciente sem CNS', ctx);
    const r = await p.listar(esquemaConsultaPendenciasCadastro.parse({}));
    expect(r.itens.map((x) => x.id)).toEqual([102]);
    await expect(p.naoSeAplica(101, 'De novo', ctx)).rejects.toMatchObject({ status: 409 });
    await expect(p.naoSeAplica(999, 'Nenhuma', ctx)).rejects.toBeInstanceOf(ErroPendenciaMemoria);
  });
});
