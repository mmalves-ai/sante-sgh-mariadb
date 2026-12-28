// Encerrar a ligação da conta com o profissional só fecha a vigência (nada é apagado). Por isso toda leitura de
// usuario_profissional tem de olhar a vigência: sem isso, a pessoa continua assinando como o profissional de quem saiu.
import { readdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const RAIZ = join(dirname(fileURLToPath(import.meta.url)), '..');

describe('leitores da ligação da conta com o profissional', () => {
  it('toda leitura de usuario_profissional confere a vigência', () => {
    const arquivos = readdirSync(RAIZ, { recursive: true, encoding: 'utf8' }).filter(
      (a) => a.endsWith('.ts') && !a.endsWith('.spec.ts'),
    );
    let leituras = 0;
    const semVigencia: string[] = [];
    for (const a of arquivos) {
      const linhas = readFileSync(join(RAIZ, a), 'utf8').split('\n');
      linhas.forEach((l, i) => {
        if (!/\b(FROM|JOIN) usuario_profissional\b/.test(l)) return;
        leituras += 1;
        // A condição vem até seis linhas abaixo; ou a consulta devolve a vigência (`up.`) e quem a usa confere.
        const abaixo = linhas.slice(i, i + 7).join('\n');
        const acima = linhas.slice(Math.max(0, i - 2), i).join('\n');
        if (!/vigencia_fim|usuario_vigente_id/.test(abaixo) && !/\bup\.vigencia_fim/.test(acima))
          semVigencia.push(`${a}:${i + 1}`);
      });
    }
    expect(leituras).toBeGreaterThan(20);
    expect(semVigencia).toEqual([]);
  });
});
