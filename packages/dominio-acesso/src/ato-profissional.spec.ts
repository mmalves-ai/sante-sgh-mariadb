import { describe, expect, it } from 'vitest';
import { exigePessoaDoHospital } from './ato-profissional.js';

describe('o que o administrador da plataforma não registra', () => {
  it('ato clínico e o que é da própria pessoa', () => {
    for (const p of ['pep.evolucao.criar', 'pep.prescricao.assinar', 'enfermagem.administracao.checar'])
      expect(exigePessoaDoHospital(p, 'clinica'), p).toBe(true);
    expect(exigePessoaDoHospital('documento.certificado.vincular', 'administrativa')).toBe(true);
  });
  it('leitura por POST, cadastro clínico e o que não é clínico ficam com ele', () => {
    expect(exigePessoaDoHospital('pep.prontuario.lerRede', 'clinica')).toBe(false);
    expect(exigePessoaDoHospital('sadt.catalogo.editar', 'clinica')).toBe(false);
    expect(exigePessoaDoHospital('financeiro.parametro.editar', 'financeira')).toBe(false);
    expect(exigePessoaDoHospital('organizacao.local.editar', undefined)).toBe(false);
  });
});
