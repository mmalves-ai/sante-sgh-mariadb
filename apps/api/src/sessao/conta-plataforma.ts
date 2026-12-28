// A conta técnica do administrador da plataforma no banco do cliente (ADR 0002: ele pode tudo). As gravações dele
// assinam por ela (usuario.id); a pessoa real vai na trilha (dados.ator, pelo núcleo). Uma por cliente: tipo_conta
// 'servico', inativa, sem senha, sem perfil e sem vínculo com estabelecimento, nos moldes da conta de serviço da
// migração (decisão 219). Criada na primeira requisição da plataforma; o login único do banco (uq_usuario_login)
// garante uma só, mesmo com duas sessões ao mesmo tempo.
import {
  type Escritor,
  executarComoPlataforma,
  gravarTrilha,
  type Leitor,
  LOGIN_CONTA_PLATAFORMA,
  NOME_CONTA_PLATAFORMA,
} from '@sgh/nucleo';

export interface NucleoContaPlataforma {
  lerSomente<T>(
    contexto: { readonly cliente: string; readonly correlacao: string },
    fn: (l: Leitor) => Promise<T>,
  ): Promise<T>;
  escrever<T>(
    contexto: { readonly cliente: string; readonly correlacao: string },
    fn: (e: Escritor) => Promise<T>,
  ): Promise<T>;
}

/** Releitura do id: a carga de um cliente pode recriar a tabela de usuários com a API no ar. */
const VALIDADE_MS = 60_000;
const CORRELACAO = 'conta-plataforma';
const OBSERVACAO =
  'Conta técnica do sistema: assina as gravações do administrador da plataforma. Não entra no sistema; quem gravou está na trilha.';
const SQL_CONTA =
  'SELECT id, tipo_conta, situacao, excluido_em FROM usuario WHERE login = ? ORDER BY id LIMIT 1';

export class ContaPlataforma {
  private lida: { id: number; ate: number } | null = null;
  private emCurso: Promise<number | null> | null = null;

  constructor(
    private readonly nucleo: NucleoContaPlataforma,
    private readonly cliente: string,
    private readonly aviso: (mensagem: string, campos: Record<string, unknown>) => void = () => undefined,
    private readonly agora: () => number = Date.now,
    /** Só os testes trocam (a conta de verdade do cliente fica em paz). */
    private readonly loginConta: string = LOGIN_CONTA_PLATAFORMA,
  ) {}

  /** O usuario.id da conta técnica (criada se faltar). null: não deu para garantir; a gravação segue recusada. */
  id(login: string): Promise<number | null> {
    if (this.lida && this.agora() < this.lida.ate) return Promise.resolve(this.lida.id);
    this.emCurso ??= this.garantir(login)
      .then((id) => {
        this.lida = id === null ? null : { id, ate: this.agora() + VALIDADE_MS };
        return id;
      })
      .catch(() => {
        this.aviso('conta técnica do administrador da plataforma indisponível', {});
        return null;
      })
      .finally(() => {
        this.emCurso = null;
      });
    return this.emCurso;
  }

  private async garantir(login: string): Promise<number | null> {
    const contexto = { cliente: this.cliente, correlacao: CORRELACAO };
    const ler = () => this.nucleo.lerSomente(contexto, (l) => l.uma(SQL_CONTA, [this.loginConta]));
    let conta = await ler();
    if (!conta) {
      await executarComoPlataforma({ login }, () => this.nucleo.escrever(contexto, (e) => this.criar(e)));
      conta = await ler();
    }
    // Só a conta técnica serve: uma conta comum com este login (criada por fora) nunca assina pela plataforma.
    if (
      !conta ||
      conta['tipo_conta'] !== 'servico' ||
      conta['situacao'] !== 'inativo' ||
      conta['excluido_em'] !== null
    ) {
      this.aviso('o login reservado à plataforma está com outra conta neste cliente', {});
      return null;
    }
    return Number(conta['id']);
  }

  private async criar(e: Escritor): Promise<void> {
    const agora = new Date();
    // A outra sessão pode ter criado agora: o login único transforma a segunda inclusão em nada.
    const criadas = await e.executar(
      `INSERT IGNORE INTO usuario (login, nome, dispensa_cpf, tipo_conta, situacao, observacao, origem, criado_em)
       VALUES (?, ?, TRUE, 'servico', 'inativo', ?, 'sistema', ?)`,
      [this.loginConta, NOME_CONTA_PLATAFORMA, OBSERVACAO, agora],
    );
    if (criadas !== 1) return;
    const c = await e.uma('SELECT id FROM usuario WHERE login = ?', [this.loginConta]);
    await gravarTrilha(e, {
      estabelecimento: null,
      usuario: null,
      acao: 'inclusao',
      entidade: 'usuario',
      entidadeId: Number(c?.['id']),
      dadosDepois: { operacao: 'acesso.conta_plataforma.criar' },
      correlacao: CORRELACAO,
      ocorridoEm: agora,
    });
  }
}
