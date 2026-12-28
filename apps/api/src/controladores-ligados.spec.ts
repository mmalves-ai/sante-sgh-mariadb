// Todo controlador precisa estar ligado a um módulo de produção: fora dele, a rota responde 404 e só o teste a conhece
// (foi o caso do acesso de emergência ao prontuário e da sonda da implantação).
import { globSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

/** O texto sem comentários nem importações: sobra onde a classe é declarada ou usada. */
const codigo = (t: string): string =>
  t
    .replace(/\/\*[\s\S]*?\*\//g, '')
    .replace(/(^|\s)\/\/.*/g, '$1')
    .replace(/^import[\s\S]*?from [^;]+;/gm, '');

/** Classes com @Controller que nenhum arquivo de produção usa além da própria declaração. */
export function semModulo(fontes: readonly string[]): { total: number; soltos: string[] } {
  const textos = fontes.map(codigo);
  const nomes = textos.flatMap((t) =>
    [...t.matchAll(/@Controller\([^)]*\)[\s\S]{0,300}?\bclass (\w+)/g)].map((m) => m[1]!),
  );
  const usados = new Set<string>();
  for (const t of textos)
    for (const m of t.matchAll(/(\bclass\s+|\btypeof\s+)?\b(\w+Controller)\b/g)) if (!m[1]) usados.add(m[2]!);
  return { total: nomes.length, soltos: nomes.filter((n) => !usados.has(n)) };
}

describe('controladores ligados', () => {
  it('nenhum controlador fica fora dos módulos', () => {
    const arquivos = globSync('**/*.ts', { cwd: import.meta.dirname }).filter(
      (a) => !/\.spec\.ts$|spec-util/.test(a),
    );
    const r = semModulo(arquivos.map((a) => readFileSync(resolve(import.meta.dirname, a), 'utf8')));
    expect(r.total).toBeGreaterThan(400);
    expect(r.soltos).toEqual([]);
  });

  it('a conferência acha o controlador solto (comentário e importação não contam como uso)', () => {
    const c = "@Controller('x')\nexport class SoltoController {}\n// SoltoController\n";
    expect(semModulo([c, "import { SoltoController } from './x.js';\n"]).soltos).toEqual(['SoltoController']);
    expect(semModulo([c, 'const controllers = [SoltoController];']).soltos).toEqual([]);
  });
});
