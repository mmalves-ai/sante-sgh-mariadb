// A sessão do administrador da plataforma nas rotas do cliente (ADR 0002). Ponto único:
// - ResolvedorSessao: o usuário da sessão passa a ser a conta técnica do cliente (id e login), com a marca
//   `ator: 'plataforma'`; o login da pessoa segue em `plataforma`;
// - guarda e InterceptadorPlataforma: a requisição roda marcada, e a trilha leva o login real em dados.ator;
// - guarda: na escrita, a sessão não tem os atos de um profissional nem o que é da própria pessoa.
import { type CallHandler, type ExecutionContext, Injectable, type NestInterceptor } from '@nestjs/common';
import { exigePessoaDoHospital } from '@sgh/dominio-acesso';
import { executarComoPlataforma } from '@sgh/nucleo';
import { Observable } from 'rxjs';
import { CATALOGO_COMPLETO } from './catalogo.js';
import type { RequisicaoAutorizada } from './guarda.js';

let pessoais: ReadonlySet<string> | null = null;

/** Escrita que o administrador da plataforma não faz: ato de profissional ou da própria pessoa. */
export function atoDePessoaDoHospital(codigo: string): boolean {
  pessoais ??= new Set(
    CATALOGO_COMPLETO.filter((p) => exigePessoaDoHospital(p.codigo, p.categoria)).map((p) => p.codigo),
  );
  return pessoais.has(codigo);
}

@Injectable()
export class InterceptadorPlataforma implements NestInterceptor {
  intercept(contexto: ExecutionContext, proximo: CallHandler): Observable<unknown> {
    const login = contexto.switchToHttp().getRequest<RequisicaoAutorizada>().sgh?.plataforma;
    if (!login) return proximo.handle();
    return new Observable((sub) => executarComoPlataforma({ login }, () => proximo.handle().subscribe(sub)));
  }
}
