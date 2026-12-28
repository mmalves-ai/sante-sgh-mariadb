// O prefixo global é /api (app.ts): um controlador declarado com 'api/...' atende em /api/api/... e a tela recebe 404.
import { globSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

describe('prefixo dos controladores', () => {
  it('nenhum controlador repete o prefixo global', () => {
    const arquivos = globSync('**/*.controller.ts', { cwd: import.meta.dirname });
    expect(arquivos.length).toBeGreaterThan(100);
    const repetem = arquivos.filter((a) =>
      /@Controller\(\s*(?:\{[^}]*path:\s*)?['"`]\/?api(?:\/|['"`])/.test(
        readFileSync(resolve(import.meta.dirname, a), 'utf8'),
      ),
    );
    expect(repetem).toEqual([]);
  });
});
