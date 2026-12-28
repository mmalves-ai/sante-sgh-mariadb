// Ficha do paciente contra o MariaDB real (massa sintética): cartão nacional, identidade, pai e estado civil gravam na
// inclusão e na alteração; brasileiro não aparece como estrangeiro; a naturalidade aceita o nome sem hífen.
// SGH_NUCLEO_SEM_BANCO=1 pula este arquivo.
import { NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import {
  CLIENTE_F22,
  contextoGravacao,
  contextoPorta,
  cpfSintetico,
  limparMassa,
  MARCA,
  type Massa,
  prepararMassa,
  SEM_BANCO,
} from './massa.spec-util.js';
import { pacienteDaLinha, PortaCadastroPropria } from './porta-propria.js';
import { montarFicha } from './servico.js';

/** Cartão nacional provisório válido (soma ponderada múltipla de 11) a partir de 13 dígitos. */
function cnsSintetico(base: string): string {
  for (let n = 0; n < 100; n++) {
    const d = `${base}${String(n).padStart(2, '0')}`;
    if ([...d].reduce((s, c, i) => s + Number(c) * (15 - i), 0) % 11 === 0) return d;
  }
  throw new Error('base sem dígito válido');
}

describe.skipIf(SEM_BANCO)('campos pessoais da ficha do paciente', () => {
  let nucleo: NucleoProprio;
  let m: Massa | null = null;
  let porta: PortaCadastroPropria;
  const perm = { editar: true, verDocumento: true, verSensivel: true } as never;

  beforeAll(async () => {
    nucleo = new NucleoProprio();
    m = await prepararMassa(nucleo);
    porta = new PortaCadastroPropria(nucleo, CLIENTE_F22);
  });
  afterAll(async () => {
    await limparMassa(nucleo, m).catch(() => undefined);
    await nucleo?.encerrar();
  });

  it.each([
    [{ nacionalidade_id: 1, nacionalidade_brasileira: 1 }, false],
    [{ nacionalidade_id: 3, nacionalidade_brasileira: 0 }, true],
    [{ nacionalidade_id: null, nacionalidade_brasileira: null }, false],
  ])('estrangeiro sai da marca do cadastro de nacionalidades: %j', (linha, esperado) => {
    expect(pacienteDaLinha(linha).estrangeiro).toBe(esperado);
  });

  it('grava, lê, altera e apaga', async () => {
    const cns = cnsSintetico('7009911407700');
    const r = await porta.cadastrar(
      contextoPorta(m!),
      {
        nome: `CAMPOS PESSOAIS ${MARCA}`,
        nascimento: '1980-02-29',
        sexo: 'F',
        cpf: cpfSintetico('990114078'),
        cns,
        identidade: 'MG-1.234',
        nomePai: 'JOSÉ SINTÉTICO',
        estadoCivil: 2,
        naturalidade: 'GUAJARA MIRIM',
        ufNaturalidade: 'RO',
        cep: '00000002',
        logradouro: 'RUA À MÃO',
        municipioEndereco: 1,
      } as never,
      contextoGravacao(m!),
    );
    const id = r.resultado.idPaciente;
    const ficha = async () => (await montarFicha(porta, contextoPorta(m!), id, perm, 'SINT'))!;
    const f = await ficha();
    expect(f.documentos).toMatchObject({ cns, identidade: 'MG-1.234' });
    expect(f.filiacao.pai).toBe('JOSÉ SINTÉTICO');
    expect(f.identificacao).toMatchObject({
      estadoCivil: { codigo: 2 },
      naturalidade: 'Guajará-Mirim',
      estrangeiro: false,
    });
    await porta.alterar(
      contextoPorta(m!),
      { idPaciente: id, versao: f.versao, alteracoes: { cns: null, nomePai: null, estadoCivil: 1 } } as never,
      contextoGravacao(m!),
    );
    const g = await ficha();
    expect(g.documentos.cns).toBeNull();
    expect(g.filiacao.pai).toBeNull();
    expect(g.identificacao.estadoCivil?.codigo).toBe(1);
  });
});
