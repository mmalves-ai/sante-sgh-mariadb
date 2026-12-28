// O serviço da identidade (segundo fator do aplicativo e credencial forte) é do módulo acesso, montado DEPOIS da sessão: a
// sessão recebe este gancho, que o módulo liga (no padrão dos GanchosComoTardios).
// Defeito corrigido: o gancho existia no ServicoSessao, mas ninguém o ligava; a conta ativava o segundo fator em
// Preferências e a entrada seguinte não pedia o código, nem valia a política por perfil.
// Sem ligação, o segundo fator FALHA FECHADO (a entrada responde indisponível) quando `exigeLigacao`; a sessão sintética
// de dev/ci com só parte dos módulos segue como sem segundo fator.
import type { Alcance2fa } from '@sgh/dominio-acesso';
import type {
  AtorIdentidadeSessao,
  Desfecho2faSessao,
  DesfechoIdentidade,
  GanchoIdentidade,
  OrigemCredencialSessao,
} from './servico-sessao.js';

export class IdentidadeTardia implements GanchoIdentidade {
  private servico: GanchoIdentidade | null = null;

  constructor(private readonly exigeLigacao: boolean) {}

  /** O módulo acesso liga o seu serviço (uma vez por aplicação; a última ligação vale). */
  ligar(servico: GanchoIdentidade): void {
    this.servico = servico;
  }

  async autenticar(estabelecimento: string, login: string, senha: string): Promise<DesfechoIdentidade> {
    return this.servico ? this.servico.autenticar(estabelecimento, login, senha) : { tipo: 'legado' };
  }

  async regravar(
    a: AtorIdentidadeSessao,
    senha: string,
    origem?: OrigemCredencialSessao,
    autor?: AtorIdentidadeSessao,
  ): Promise<boolean> {
    return this.servico ? this.servico.regravar(a, senha, origem, autor) : false;
  }

  async segundoFatorNoLogin(
    estabelecimento: string,
    conta: { readonly login: string; readonly id: number },
    alcance: Alcance2fa,
    codigo: string | undefined,
  ): Promise<Desfecho2faSessao> {
    if (this.servico) return this.servico.segundoFatorNoLogin(estabelecimento, conta, alcance, codigo);
    if (this.exigeLigacao) throw new Error('O serviço do segundo fator ainda não foi ligado à entrada.');
    return {
      tipo: 'entrar',
      info: { cadastrado: false, disponivel: false, exigencia: 'opcional', prazoAdesaoAte: null },
    };
  }
}
