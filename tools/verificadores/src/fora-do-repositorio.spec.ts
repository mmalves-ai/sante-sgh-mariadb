import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { logsDoNpmDoRepositorio, mudancas, pastasVigiadas } from './fora-do-repositorio.ts';

describe('prova de escrita fora do repositório (POL-4)', () => {
  it('vigia os caches globais de npm, pnpm, Nx e Node', () => {
    const p = pastasVigiadas('/home/x', 1000);
    expect(p).toContain('/home/x/.npm/_cacache');
    expect(p).toContain('/home/x/.local/share/pnpm/store');
    expect(p).toContain('/tmp/.nx');
    expect(p).toContain('/home/x/.docker');
    expect(p).toContain('/run/user/1000/pnpm-store-operation-locks-1000');
  });

  it('acusa pasta com data nova ou que passou a existir', () => {
    expect(mudancas({ a: 1, b: null, c: 3 }, { a: 1, b: 5, c: 4 })).toEqual(['b', 'c']);
    expect(mudancas({ a: 1 }, { a: 1 })).toEqual([]);
  });

  it('log do npm com cwd no repositório (ou subpasta) é rastro; outra árvore com prefixo parecido não', () => {
    const base = resolve(import.meta.dirname, '../../../.tmp');
    mkdirSync(base, { recursive: true });
    const pasta = mkdtempSync(join(base, 'npm-logs-'));
    try {
      writeFileSync(join(pasta, 'a-debug-0.log'), '13 verbose cwd /w/new-sgh/apps/web\n');
      writeFileSync(join(pasta, 'b-debug-0.log'), '13 verbose cwd /w/new-sgh\n');
      writeFileSync(join(pasta, 'c-debug-0.log'), '13 verbose cwd /w/new-sgh-wt/M03\n');
      writeFileSync(join(pasta, 'd.txt'), '13 verbose cwd /w/new-sgh\n');
      expect(logsDoNpmDoRepositorio('/w/new-sgh', pasta).sort()).toEqual(['a-debug-0.log', 'b-debug-0.log']);
      expect(logsDoNpmDoRepositorio('/w/new-sgh', join(pasta, 'nao-existe'))).toEqual([]);
    } finally {
      rmSync(pasta, { recursive: true, force: true });
    }
  });
});

describe('logsNovosDoNpm (decisão 71)', () => {
  it('separa os logs novos deste repositório dos de outro projeto e ignora os antigos', async () => {
    const { mkdtempSync, writeFileSync, utimesSync } = await import('node:fs');
    const { tmpdir } = await import('node:os');
    const { join: j } = await import('node:path');
    const { logsNovosDoNpm } = await import('./fora-do-repositorio.ts');
    const pasta = mkdtempSync(j(tmpdir(), 'logs-npm-'));
    writeFileSync(j(pasta, 'a.log'), '13 verbose cwd /repo/apps/web\n');
    writeFileSync(j(pasta, 'b.log'), '13 verbose cwd /outro/projeto\n');
    writeFileSync(j(pasta, 'c.log'), 'sem cwd\n');
    writeFileSync(j(pasta, 'velho.log'), '13 verbose cwd /repo\n');
    utimesSync(j(pasta, 'velho.log'), new Date(1000), new Date(1000));
    const r = logsNovosDoNpm('/repo', 5000, pasta);
    expect(r.deste.sort()).toEqual(['a.log', 'c.log']);
    expect(r.alheios).toEqual(['b.log']);
  });
});

describe('cacheDoNodeNoRepositorio (decisão 73)', () => {
  it('aceita só NODE_COMPILE_CACHE dentro do repositório; /tmp e prefixo parecido não', async () => {
    const { cacheDoNodeNoRepositorio, pastasVigiadas: pv } = await import('./fora-do-repositorio.ts');
    expect(
      cacheDoNodeNoRepositorio('/w/repo', { NODE_COMPILE_CACHE: '/w/repo/.nx/node-compile-cache' }),
    ).toBe(true);
    expect(cacheDoNodeNoRepositorio('/w/repo', { NODE_COMPILE_CACHE: '/tmp/node-compile-cache' })).toBe(
      false,
    );
    expect(cacheDoNodeNoRepositorio('/w/repo', { NODE_COMPILE_CACHE: '/w/repo-wt/x' })).toBe(false);
    expect(cacheDoNodeNoRepositorio('/w/repo', {})).toBe(false);
    expect(pv('/home/x', 1000)).not.toContain('/tmp/node-compile-cache');
  });
});
