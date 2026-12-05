// P10 P07 (07-FIN, contabilização automática dos módulos): o gerador de privilégios confere as tabelas gravadas pela
// gravação comum da contabilidade (`@sgh/persistencia-contabil`: publicação do fato, fato do repasse e contabilização).
// O módulo que declara a lista `TABELAS_*` exportada pelo pacote roda a porta na transação: o papel dele precisa de
// tudo o que o SQL da porta grava e lê. O teste lê o código e o alcance versionado, sem banco.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import {
  type AlcanceModulo,
  caminhoAlcance,
  constantesDosPacotes,
  lerModelo,
  portasCompartilhadas,
  RAIZ,
} from './privilegios.js';

const PACOTE = 'packages/persistencia-contabil/src/';

const modelo = lerModelo(RAIZ);
const portas = portasCompartilhadas(RAIZ, modelo, constantesDosPacotes(RAIZ));
const portasContabeis = portas.filter((p) => p.arquivo.startsWith(PACOTE));
const alcances = (
  JSON.parse(readFileSync(resolve(RAIZ, caminhoAlcance()), 'utf8')) as { alcances: AlcanceModulo[] }
).alcances;

describe('privilégios da gravação comum da contabilidade (P10 P07)', () => {
  it('o gerador enxerga as portas do @sgh/persistencia-contabil e as tabelas que elas gravam', () => {
    const arquivos = new Set(portasContabeis.map((p) => p.arquivo));
    expect(arquivos).toContain(`${PACOTE}publicacao-fato.ts`);
    expect(arquivos).toContain(`${PACOTE}gravacao.ts`);
    const gravadas = new Set(portasContabeis.flatMap((p) => p.gravadas));
    for (const t of [
      'fato_contabil',
      'evento_contabil',
      'lancamento_contabil',
      'partida_contabil',
      'periodo_contabil',
    ])
      expect(gravadas, t).toContain(t);
    // O SQL da porta entra no uso: a contabilização altera o fato e o lançamento.
    const gravacao = portasContabeis.find((p) => p.arquivo === `${PACOTE}gravacao.ts`)!;
    expect(gravacao.uso['fato_contabil']).toEqual(expect.arrayContaining(['SELECT', 'UPDATE']));
  });

  it('todo módulo que roda uma porta contábil tem no papel o que o SQL dela grava e lê', () => {
    const faltas: string[] = [];
    let modulosConferidos = 0;
    for (const a of alcances) {
      for (const porta of portasContabeis) {
        if (!porta.gravadas.every((t) => a.objetos[t]?.includes('INSERT'))) continue;
        modulosConferidos++;
        for (const [t, acoes] of Object.entries(porta.uso))
          for (const x of acoes)
            if (!a.objetos[t]?.includes(x)) faltas.push(`${a.modulo}: ${x} em ${t} (${porta.arquivo})`);
      }
    }
    expect(faltas).toEqual([]);
    expect(modulosConferidos).toBeGreaterThan(0);
  });

  it('os módulos da API que publicam ou contabilizam pelo pacote têm o papel de gravação do fato', () => {
    const papel = (m: string) => alcances.find((a) => a.modulo === m)?.objetos ?? {};
    // Publicação do fato (contabil) e fato do repasse (repasse): fato e evento contábil.
    for (const m of ['contabil', 'repasse']) {
      expect(papel(m)['fato_contabil'], m).toEqual(expect.arrayContaining(['SELECT', 'INSERT']));
      expect(papel(m)['evento_contabil'], m).toEqual(expect.arrayContaining(['SELECT', 'INSERT']));
    }
    // Contabilização (contabil e operadora): fato, lançamento, partida, período e numeração.
    for (const m of ['contabil', 'operadora']) {
      expect(papel(m)['fato_contabil'], m).toEqual(expect.arrayContaining(['INSERT', 'UPDATE']));
      expect(papel(m)['lancamento_contabil'], m).toEqual(expect.arrayContaining(['INSERT', 'UPDATE']));
      for (const t of ['partida_contabil', 'periodo_contabil', 'sequencia_negocio'])
        expect(papel(m)[t], `${m} ${t}`).toEqual(expect.arrayContaining(['INSERT']));
    }
  });
});
