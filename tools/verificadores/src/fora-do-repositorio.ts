// Prova da POL-4 no verificar:tudo: as pastas globais onde npm, pnpm, Nx e Node gravariam por padrão
// não podem mudar durante a execução. Compara a data de modificação (mtime) antes e depois.
// Uma pasta só muda de data quando se cria ou apaga algo direto nela; outra sessão da VM pode mexer
// nelas ao mesmo tempo, e aí basta repetir o verificar:tudo sozinho para confirmar.
// Revisão do M09: (1) as subpastas de /tmp/node-compile-cache também entram (o Node grava dentro da pasta da
// versão, e só ela muda de data); (2) rastro persistente: um log do npm em ~/.npm/_logs com `cwd` neste
// repositório prova execução fora do wrapper ./pnpm mesmo antes do verificar:tudo (o npm guarda os 10 últimos).
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

export function pastasVigiadas(casa: string = homedir(), uid: number = process.getuid?.() ?? 0): string[] {
  return [
    join(casa, '.npm'),
    join(casa, '.npm/_logs'),
    join(casa, '.npm/_npx'),
    join(casa, '.npm/_cacache'),
    join(casa, '.cache'),
    join(casa, '.config'),
    join(casa, '.local/share/pnpm'),
    join(casa, '.local/share/pnpm/store'),
    join(casa, '.nx'),
    join(casa, '.docker'),
    '/tmp/.nx',
    `/run/user/${uid}/pnpm-store-operation-locks-${uid}`,
  ];
}

/** As pastas vigiadas mais as subpastas diretas das que recebem gravação por dentro (cache de compilação). */
export function pastasVigiadasComSubpastas(casa: string = homedir(), uid?: number): string[] {
  const base = pastasVigiadas(casa, uid);
  const sub: string[] = [];
  // Decisão 73 (dono, 28/11/2026): /tmp/node-compile-cache saiu da vigia por data. É compartilhada com os outros
  // projetos da VM e não diz de quem é a gravação. A prova passa a ser direta: cacheDoNodeNoRepositorio.
  for (const p of [] as string[]) {
    try {
      for (const d of readdirSync(p, { withFileTypes: true })) if (d.isDirectory()) sub.push(join(p, d.name));
    } catch {
      // não existe
    }
  }
  return [...base, ...sub];
}

/** Logs do npm em `pasta` cujo `cwd` é este repositório (ou uma pasta dele): execução fora do wrapper. */
export function logsDoNpmDoRepositorio(
  raiz: string,
  pasta: string = join(homedir(), '.npm/_logs'),
): string[] {
  let arquivos: string[];
  try {
    arquivos = readdirSync(pasta).filter((f) => f.endsWith('.log'));
  } catch {
    return [];
  }
  const raizEsc = raiz.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const cwd = new RegExp(`\\bverbose cwd ${raizEsc}(?:/|$)`, 'm');
  return arquivos.filter((f) => {
    try {
      return cwd.test(readFileSync(join(pasta, f), 'utf8'));
    } catch {
      return false;
    }
  });
}

/**
 * Logs do npm criados em `pasta` desde `desdeMs`, separados pelo `cwd`: deste repositório ou de outro projeto da VM.
 * Decisão 71 (dono, 28/11/2026): a data de ~/.npm/_logs muda quando QUALQUER projeto da máquina roda o npm; a
 * mudança só conta como violação da POL-4 quando algum log novo é deste repositório (ou sem cwd legível).
 */
export function logsNovosDoNpm(
  raiz: string,
  desdeMs: number,
  pasta: string = join(homedir(), '.npm/_logs'),
): { deste: string[]; alheios: string[] } {
  const deste: string[] = [];
  const alheios: string[] = [];
  let arquivos: string[];
  try {
    arquivos = readdirSync(pasta).filter((f) => f.endsWith('.log'));
  } catch {
    return { deste, alheios };
  }
  const raizEsc = raiz.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const doRepo = new RegExp(`\\bverbose cwd ${raizEsc}(?:/|$)`, 'm');
  const temCwd = /\bverbose cwd \S/m;
  for (const f of arquivos) {
    try {
      const c = join(pasta, f);
      if (statSync(c).mtimeMs < desdeMs) continue;
      const texto = readFileSync(c, 'utf8');
      (temCwd.test(texto) && !doRepo.test(texto) ? alheios : deste).push(f);
    } catch {
      deste.push(f);
    }
  }
  return { deste, alheios };
}

/** Decisão 73: o cache de compilação do Node deste processo (e dos filhos) aponta para dentro do repositório. */
export function cacheDoNodeNoRepositorio(raiz: string, env: NodeJS.ProcessEnv = process.env): boolean {
  const c = env['NODE_COMPILE_CACHE']?.trim();
  return !!c && (c === raiz || c.startsWith(raiz.endsWith('/') ? raiz : `${raiz}/`));
}

export type Retrato = Record<string, number | null>;

export function retratar(pastas: string[]): Retrato {
  const r: Retrato = {};
  for (const p of pastas) {
    try {
      r[p] = statSync(p).mtimeMs;
    } catch {
      r[p] = null; // não existe
    }
  }
  return r;
}

/** Pastas cuja data mudou (ou que passaram a existir / deixaram de existir) entre os dois retratos. */
export function mudancas(antes: Retrato, depois: Retrato): string[] {
  return Object.keys(antes).filter((p) => antes[p] !== depois[p]);
}
