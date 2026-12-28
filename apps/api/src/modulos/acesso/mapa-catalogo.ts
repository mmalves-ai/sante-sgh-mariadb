// O mapa de permissões sem o banco do cliente (gestão em memória, dev/ci): as ações vêm do catálogo de permissões do
// produto, a mesma origem de acao_sistema, agrupadas pelo prefixo do código (moduloDaAcao). A leitura do banco
// (legado-acesso.ts) agrupa do mesmo jeito a ação carregada sem módulo.
import { CATALOGO_COMPLETO } from '../../autorizacao/catalogo.js';
import { moduloDaAcao as moduloDe, type NoMapaTela } from './legado-acesso.js';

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
