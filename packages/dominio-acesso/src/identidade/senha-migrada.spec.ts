import { createHash } from 'node:crypto';
import { describe, expect, it } from 'vitest';
import { cifrarSenha } from '../cifra-plataforma.js';
import {
  ALGORITMO_SENHA_MIGRADA,
  bytesCp1252,
  conferirSenhaMigrada,
  FORMULAS_SENHA_MIGRADA,
  formulasSenhaMigrada,
  hexDaOrigem,
  recusarSenhaMigrada,
  resumoDaOrigem,
} from './senha-migrada.js';

// Parâmetros baixos só para o teste andar rápido (conferirSenha aceita m >= 8192).
const LEVE = { memoria: 8_192, passes: 1, paralelismo: 1 };
const sha1 = (b: Buffer) => createHash('sha1').update(b).digest('hex');
const SAL = 'Ab12Cd34Ef56Gh78Ij90';

describe('senha migrada (resumo da origem embrulhado em argon2id)', () => {
  it('o algoritmo cabe na coluna e tem o nome que a migração aceita', () => {
    expect(ALGORITMO_SENHA_MIGRADA).toBe('sha1_argon2id');
    expect(ALGORITMO_SENHA_MIGRADA.length).toBeLessThanOrEqual(20);
  });

  it('CP1252: ASCII e Latin-1 diretos, a faixa 0x80-0x9F pela tabela, fora do CP1252 é null', () => {
    expect([...(bytesCp1252('aé€') ?? [])]).toEqual([0x61, 0xe9, 0x80]);
    expect(bytesCp1252('日本')).toBeNull();
    expect(bytesCp1252('😀')).toBeNull();
  });

  it('cada fórmula calcula o SHA-1 dos bytes certos, em hex minúsculo', () => {
    const s = Buffer.from('Senha1', 'latin1');
    const sal = Buffer.from(SAL, 'latin1');
    expect(resumoDaOrigem('Senha1', SAL, 'sha1-sal-senha')).toBe(sha1(Buffer.concat([sal, s])));
    expect(resumoDaOrigem('Senha1', SAL, 'sha1-senha-sal')).toBe(sha1(Buffer.concat([s, sal])));
    expect(resumoDaOrigem('Senha1', SAL, 'sha1-senha')).toBe(sha1(s));
    expect(resumoDaOrigem('Senha1', SAL, 'sha1-sal-senha-maiuscula')).toBe(
      sha1(Buffer.concat([sal, Buffer.from('SENHA1', 'latin1')])),
    );
    expect(resumoDaOrigem('Senha1', null, 'sha1-senha-maiuscula')).toBe(
      sha1(Buffer.from('SENHA1', 'latin1')),
    );
    expect(resumoDaOrigem('ação', SAL, 'sha1-senha')).toBe(sha1(Buffer.from([0x61, 0xe7, 0xe3, 0x6f])));
    expect(resumoDaOrigem('日本', SAL, 'sha1-senha')).toBeNull();
  });

  it('hex da origem: 40 hex, caixa ignorada, espaços cortados; o resto é null', () => {
    expect(hexDaOrigem(` ${'AB'.repeat(20)} `)).toBe('ab'.repeat(20));
    expect(hexDaOrigem('ab'.repeat(19))).toBeNull();
    expect(hexDaOrigem('zz'.repeat(20))).toBeNull();
    expect(hexDaOrigem(null)).toBeNull();
  });

  it('confere pela fórmula da origem e devolve só o nome dela; senha errada não casa', async () => {
    for (const f of FORMULAS_SENHA_MIGRADA) {
      const hex = resumoDaOrigem('Correta#1', SAL, f) as string;
      const embrulho = await cifrarSenha(hex, LEVE);
      expect(embrulho.startsWith('$argon2id$')).toBe(true);
      expect(embrulho).not.toContain(hex);
      expect(await conferirSenhaMigrada('Correta#1', SAL, embrulho, FORMULAS_SENHA_MIGRADA)).toBe(f);
      expect(await conferirSenhaMigrada('Errada#1', SAL, embrulho, FORMULAS_SENHA_MIGRADA)).toBeNull();
    }
  });

  it('o hex guardado em maiúsculas pela origem confere depois de normalizado', async () => {
    const hex = resumoDaOrigem('Correta#1', SAL, 'sha1-sal-senha') as string;
    const embrulho = await cifrarSenha(hexDaOrigem(hex.toUpperCase()) as string, LEVE);
    expect(await conferirSenhaMigrada('Correta#1', SAL, embrulho, ['sha1-sal-senha'])).toBe('sha1-sal-senha');
  });

  it('fórmula fixada: só ela vale (a variação de caixa da fórmula maiúscula deixa de entrar)', async () => {
    const hex = resumoDaOrigem('SENHA', SAL, 'sha1-sal-senha') as string;
    const embrulho = await cifrarSenha(hex, LEVE);
    expect(await conferirSenhaMigrada('senha', SAL, embrulho, FORMULAS_SENHA_MIGRADA)).toBe(
      'sha1-sal-senha-maiuscula',
    );
    expect(await conferirSenhaMigrada('senha', SAL, embrulho, ['sha1-sal-senha'])).toBeNull();
    expect(await conferirSenhaMigrada('SENHA', SAL, embrulho, ['sha1-sal-senha'])).toBe('sha1-sal-senha');
  });

  it('sem embrulho, ou fora do formato, nunca casa', async () => {
    expect(await conferirSenhaMigrada('x', SAL, null, FORMULAS_SENHA_MIGRADA)).toBeNull();
    expect(await conferirSenhaMigrada('x', SAL, 'a'.repeat(40), FORMULAS_SENHA_MIGRADA)).toBeNull();
    expect(await conferirSenhaMigrada('x', SAL, '$argon2id$qualquer', [])).toBeNull();
  });

  it('vetor cruzado: o embrulho gravado pelo conector (argon2-cffi, p=1) confere aqui (dados sintéticos)', async () => {
    // Gerado por conector/sante_conector/senha_migrada.embrulhar sobre o SHA-1 sintético abaixo.
    const embrulho =
      '$argon2id$v=19$m=65536,t=3,p=1$ycLlSZIczPdb20PStNOW9g$IkH8wssi1WrScYR+C2c8oKgk4n3E9LrLI7jsgTmX50w';
    const sal = 'SALSINTETICO0000001';
    expect(resumoDaOrigem('Vetor#Sintetico1', sal, 'sha1-sal-senha')).toBe(
      'eeabb00b2a2e714b847cc262fdcceb5c573e8e65',
    );
    expect(await conferirSenhaMigrada('Vetor#Sintetico1', sal, embrulho, ['sha1-sal-senha'])).toBe(
      'sha1-sal-senha',
    );
    expect(await conferirSenhaMigrada('vetor#sintetico1', sal, embrulho, ['sha1-sal-senha'])).toBeNull();
  });

  it('a fórmula do ambiente: vazia dá todas, válida dá só ela, fora da lista é erro', () => {
    expect(formulasSenhaMigrada({})).toEqual(FORMULAS_SENHA_MIGRADA);
    expect(formulasSenhaMigrada({ FORMULA_SENHA_MIGRADA: ' sha1-senha-sal ' })).toEqual(['sha1-senha-sal']);
    expect(() => formulasSenhaMigrada({ FORMULA_SENHA_MIGRADA: 'md5' })).toThrow(/fora da lista/);
  });

  it('a recusa da conta impedida custa as mesmas fórmulas e nunca casa', async () => {
    expect(await recusarSenhaMigrada('0'.repeat(40), null, ['sha1-senha'])).toBeNull();
    expect(await recusarSenhaMigrada('Qualquer#1', SAL, FORMULAS_SENHA_MIGRADA)).toBeNull();
  });
});
