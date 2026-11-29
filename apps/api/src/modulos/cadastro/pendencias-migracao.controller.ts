// Pendências de cadastro da migração (Cadastros > Pacientes > Pendências da migração):
//   GET /api/cadastros/pendencias-migracao?regra=cns_invalido&pagina=1&tamanho=50
// As pendências que a carga apontou e que o hospital corrige na ficha do paciente (CNS e CPF inválidos). A leitura é
// da porta do @sgh/persistencia (sem SQL aqui), paginada no servidor, e a pendência sai da lista quando o cadastro já
// está correto. Permissão própria do cadastro (cadastro.pendenciaMigracao.ler), não do administrador da plataforma.
// A trilha leva só a regra, a página e a quantidade; a resposta não traz documento (LGPD).
import { Controller, Get, Inject, Query, Req } from '@nestjs/common';
import { esquemaConsultaPendenciasCadastro, type PaginaPendenciasCadastro } from '@sgh/contratos';
import type { Leitor } from '@sgh/nucleo';
import { listarPendenciasCadastro, type PortaPendenciasCadastro } from '@sgh/persistencia';
import { Auditar, Permissao } from '../../autorizacao/decoradores.js';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import { ErroProblema } from '../../problema.filter.js';
import { problemaDoCadastro } from './comum.js';

export const PENDENCIAS_MIGRACAO = Symbol('PENDENCIAS_MIGRACAO');

/** O que a porta própria usa do NucleoProprio (os testes trocam). */
export interface NucleoPendencias {
  lerSomente<T>(
    contexto: { readonly cliente: string; readonly correlacao: string },
    fn: (l: Leitor) => Promise<T>,
  ): Promise<T>;
}

/** Porta sobre o banco do cliente: a leitura somente leitura com a consulta do @sgh/persistencia. */
export class PendenciasMigracaoPropria implements PortaPendenciasCadastro {
  constructor(
    private readonly nucleo: NucleoPendencias,
    private readonly cliente: string,
  ) {}

  listar(c: Parameters<PortaPendenciasCadastro['listar']>[0]): Promise<PaginaPendenciasCadastro> {
    return this.nucleo.lerSomente({ cliente: this.cliente, correlacao: 'pendencias-migracao' }, (l) =>
      listarPendenciasCadastro(l, c),
    );
  }
}

@Controller('cadastros')
export class PendenciasMigracaoController {
  constructor(@Inject(PENDENCIAS_MIGRACAO) private readonly p: PortaPendenciasCadastro | null) {}

  @Get('pendencias-migracao')
  @Permissao('cadastro.pendenciaMigracao.ler')
  @Auditar('cadastro.pendenciaMigracao.listada')
  async listar(
    @Query() q: Record<string, string>,
    @Req() req: RequisicaoAutorizada,
  ): Promise<PaginaPendenciasCadastro> {
    if (!this.p)
      throw new ErroProblema(
        'indisponivel',
        503,
        'Indisponível',
        'As pendências da migração só existem sobre o banco do cliente.',
      );
    const c = esquemaConsultaPendenciasCadastro.safeParse(q);
    if (!c.success)
      throw new ErroProblema('entrada-invalida', 400, 'Dados inválidos', 'Confira a regra e a página.');
    try {
      const r = await this.p.listar(c.data);
      req.sghAlvo = {
        tabelaAlvo: 'paciente',
        chaveNaturalAlvo: `pendencias:${r.regra};p:${r.pagina};n:${r.itens.length}`,
      };
      return r;
    } catch (e) {
      throw problemaDoCadastro(e);
    }
  }
}
