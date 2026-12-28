// O mapa de permissões sem o banco do cliente (gestão em memória, dev/ci): os módulos e as ações vêm do catálogo de
// permissões do produto, a mesma origem com que o criar cliente semeia modulo_sistema e acao_sistema.
import { CATALOGO_COMPLETO } from '../../autorizacao/catalogo.js';
import type { NoMapaTela } from './legado-acesso.js';

const moduloDe = (codigo: string): string => codigo.split('.')[0] ?? codigo;
const nomes = (): string[] => [...new Set(CATALOGO_COMPLETO.map((p) => moduloDe(p.codigo)))].sort();

export function modulosDoCatalogo(): { id: number; nome: string; sistema: string; opcoes: number }[] {
  const n = new Map<string, number>();
  for (const p of CATALOGO_COMPLETO) n.set(moduloDe(p.codigo), (n.get(moduloDe(p.codigo)) ?? 0) + 1);
  return nomes().map((nome, i) => ({ id: i + 1, nome, sistema: 'SGH', opcoes: n.get(nome) ?? 0 }));
}

export function mapaDoCatalogo(modulo: number): NoMapaTela[] {
  const nome = nomes()[modulo - 1];
  return CATALOGO_COMPLETO.map((p, i) => ({ p, opcao: i + 1 }))
    .filter(({ p }) => moduloDe(p.codigo) === nome)
    .map(({ p, opcao }) => ({
      opcao,
      pai: null,
      nivel: 1,
      titulo: p.descricao || p.codigo,
      permissao: p.codigo,
      exclusao: null,
    }));
}
