import { describe, expect, it } from 'vitest';
import {
  type ApoioCredenciamento,
  type CredenciamentoPublicoEntrada,
  naturezaDoTipoPrestador,
  problemasDoCredenciamentoPublico,
} from './credenciamento-publico.js';
import { cnpjSintetico, cpfSintetico } from './sinteticos.js';

const apoio: ApoioCredenciamento = {
  tiposPrestador: [
    { id: 1, descricao: 'Médico', natureza: 'fisica' },
    { id: 2, descricao: 'Clínica', natureza: 'juridica' },
    { id: 3, descricao: 'Laboratório', natureza: 'qualquer' },
  ],
  conselhos: [
    { id: 10, sigla: 'CRM', descricao: 'Medicina', porUf: true },
    { id: 11, sigla: 'CRO', descricao: 'Odontologia', porUf: true },
  ],
  ufs: [{ id: 35, sigla: 'SP' }],
  especialidades: [
    { id: 100, descricao: 'Cardiologia', conselho: 10 },
    { id: 101, descricao: 'Endodontia', conselho: 11 },
    { id: 102, descricao: 'Sem conselho', conselho: null },
  ],
};
const fisica = (x: Partial<CredenciamentoPublicoEntrada> = {}): CredenciamentoPublicoEntrada => ({
  pessoa: 'fisica',
  nome: 'Pessoa sintética',
  cpf: cpfSintetico('123456789'),
  cnpj: null,
  conselho: { classe: 10, numero: '12345', uf: 35 },
  cnes: null,
  banco: { banco: null, agencia: null, conta: null },
  email: 'pessoa@exemplo.test',
  cep: null,
  detalhes: null,
  tipoPrestador: 1,
  especialidades: [100],
  ...x,
});
const codigos = (x: CredenciamentoPublicoEntrada) =>
  problemasDoCredenciamentoPublico(x, apoio).map((p) => p.codigo);

describe('problemasDoCredenciamentoPublico (P10)', () => {
  it('pessoa física completa passa', () => {
    expect(codigos(fisica())).toEqual([]);
  });
  it('pessoa jurídica com CNES, sem especialidade, passa', () => {
    expect(
      codigos(
        fisica({
          pessoa: 'juridica',
          cpf: null,
          cnpj: cnpjSintetico('112223330001'),
          conselho: { classe: null, numero: null, uf: null },
          cnes: '1234567',
          tipoPrestador: 2,
          especialidades: [],
        }),
      ),
    ).toEqual([]);
  });
  it('CPF com dígito errado, e-mail inválido e sem e-mail', () => {
    expect(codigos(fisica({ cpf: '12345678900' }))).toContain('cpf-invalido');
    expect(codigos(fisica({ email: 'sem-arroba' }))).toContain('email-invalido');
    expect(codigos(fisica({ email: null }))).toContain('email-obrigatorio');
  });
  it('CNPJ com dígito errado', () => {
    expect(
      codigos(
        fisica({ pessoa: 'juridica', cpf: null, cnpj: '11222333000100', cnes: '1234567', tipoPrestador: 2 }),
      ),
    ).toContain('cnpj-invalido');
  });
  it('tipo de prestador: obrigatório, do catálogo e da mesma natureza', () => {
    expect(codigos(fisica({ tipoPrestador: null }))).toContain('tipo-prestador-obrigatorio');
    expect(codigos(fisica({ tipoPrestador: 99 }))).toContain('tipo-prestador-invalido');
    expect(codigos(fisica({ tipoPrestador: 2 }))).toContain('tipo-prestador-de-outra-natureza');
    expect(codigos(fisica({ tipoPrestador: 3 }))).toEqual([]);
  });
  it('conselho: obrigatório à pessoa física, do catálogo, UF do catálogo e número sem símbolo estranho', () => {
    expect(codigos(fisica({ conselho: { classe: null, numero: null, uf: null } }))).toContain(
      'conselho-obrigatorio',
    );
    expect(codigos(fisica({ conselho: { classe: 99, numero: '1', uf: 35 } }))).toContain('conselho-invalido');
    expect(codigos(fisica({ conselho: { classe: 10, numero: '1', uf: 99 } }))).toContain('uf-invalida');
    expect(codigos(fisica({ conselho: { classe: 10, numero: '1 <x>', uf: 35 } }))).toContain(
      'numero-conselho-invalido',
    );
  });
  it('especialidade: obrigatória à pessoa física, do catálogo, sem repetição, até 5 e do mesmo conselho', () => {
    expect(codigos(fisica({ especialidades: [] }))).toContain('especialidade-obrigatoria');
    expect(codigos(fisica({ especialidades: [999] }))).toContain('especialidade-invalida');
    expect(codigos(fisica({ especialidades: [100, 100] }))).toContain('especialidade-repetida');
    expect(codigos(fisica({ especialidades: [100, 102, 1, 2, 3, 4] }))).toContain('especialidades-demais');
    expect(codigos(fisica({ especialidades: [101] }))).toContain('especialidade-de-outro-conselho');
    expect(codigos(fisica({ especialidades: [100, 102] }))).toEqual([]);
  });
});

describe('natureza do tipo de prestador gravada no banco (CHECK de tipo_prestador_rede)', () => {
  it('traduz os três valores reais para o vocabulário do pedido', () => {
    expect(naturezaDoTipoPrestador('pessoa_fisica')).toBe('fisica');
    expect(naturezaDoTipoPrestador('pessoa_juridica')).toBe('juridica');
    expect(naturezaDoTipoPrestador('qualquer')).toBe('qualquer');
  });
  it('valor fora da CHECK é erro, nunca presumido', () => {
    expect(() => naturezaDoTipoPrestador('fisica')).toThrow();
    expect(() => naturezaDoTipoPrestador('')).toThrow();
  });
  it('catálogo lido do banco e traduzido: aceita a natureza certa e recusa a outra', () => {
    const gravados = [
      { id: 1, descricao: 'Médico', natureza_pessoa: 'pessoa_fisica' },
      { id: 2, descricao: 'Clínica', natureza_pessoa: 'pessoa_juridica' },
      { id: 3, descricao: 'Laboratório', natureza_pessoa: 'qualquer' },
    ];
    const doBanco: ApoioCredenciamento = {
      ...apoio,
      tiposPrestador: gravados.map((x) => ({
        id: x.id,
        descricao: x.descricao,
        natureza: naturezaDoTipoPrestador(x.natureza_pessoa),
      })),
    };
    const codigos = (e: CredenciamentoPublicoEntrada) =>
      problemasDoCredenciamentoPublico(e, doBanco).map((p) => p.codigo);
    expect(codigos(fisica({ tipoPrestador: 1 }))).not.toContain('tipo-prestador-de-outra-natureza');
    expect(codigos(fisica({ tipoPrestador: 3 }))).not.toContain('tipo-prestador-de-outra-natureza');
    expect(codigos(fisica({ tipoPrestador: 2 }))).toContain('tipo-prestador-de-outra-natureza');
  });
});
