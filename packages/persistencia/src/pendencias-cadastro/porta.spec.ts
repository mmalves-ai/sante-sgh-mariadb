// Unidade e contrato da porta das pendências de cadastro da migração: nome da base de controle, o SQL com a conferência
// "ainda inválido?" e a porta em memória (some quando corrigido, paginação e contagem por regra), validada pelo contrato.
import { esquemaConsultaPendenciasCadastro, esquemaPaginaPendenciasCadastro } from '@sgh/contratos';
import type { Leitor } from '@sgh/nucleo';
import { describe, expect, it } from 'vitest';
import {
  baseControleDoCliente,
  listarPendenciasCadastro,
  PortaPendenciasCadastroMemoria,
  trechoPendencias,
} from './porta.js';

const linha = (id: number, nome: string, aindaInvalido = true) => ({
  regra: 'cns_invalido' as const,
  gravidade: 'baixa' as const,
  pacienteId: id,
  prontuario: String(1000 + id),
  nome,
  apontadaEm: '2026-11-28T10:00:00.000Z',
  aindaInvalido,
});

describe('pendências de cadastro da migração', () => {
  it('base de controle só com código seguro', () => {
    expect(baseControleDoCliente('prontocardio')).toBe('conector_ctl_prontocardio');
    expect(() => baseControleDoCliente('x`; DROP')).toThrow();
  });

  it('SQL: de-para pela chave original, entidade paciente, só aberta e ainda inválida no cadastro', () => {
    const s = trechoPendencias('conector_ctl_x', 'cns_invalido');
    expect(s).toContain('`conector_ctl_x`.conector_origem');
    expect(s).toContain("o.entidade_destino = 'paciente'");
    expect(s).toContain("p.situacao = 'aberta'");
    expect(s).toContain("pf.cns NOT REGEXP '^[0-9]{15}$'");
    expect(trechoPendencias('conector_ctl_x', 'cpf_invalido')).toContain('pf.cpf');
  });

  it('sem base de controle: página vazia pelo contrato', async () => {
    const l = { cliente: 'novo', consultar: async () => [], uma: async () => null } as unknown as Leitor;
    const r = await listarPendenciasCadastro(l, esquemaConsultaPendenciasCadastro.parse({}));
    expect(esquemaPaginaPendenciasCadastro.parse(r).total).toBe(0);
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
      itens: [{ pacienteId: 1, nome: 'Carla' }],
    });
    expect(r.itens[0]).not.toHaveProperty('aindaInvalido');
    expect(esquemaConsultaPendenciasCadastro.safeParse({ regra: 'nome_ausente' }).success).toBe(false);
  });
});
