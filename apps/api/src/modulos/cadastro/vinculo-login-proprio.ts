// A ligação da conta com o profissional de saúde no banco próprio: é por ela que a pessoa assina, evolui e prescreve.
// Uma regra e uma gravação só, usadas pela ficha do usuário (administração) e pela aba "Login do sistema" do
// profissional (cadastro). Fica em usuario_vinculo_profissional (por estabelecimento) e em usuario_profissional (o
// profissional da conta no cliente), as duas lidas pelo prontuário e pelo centro cirúrgico. Um login, um profissional;
// um profissional, um login no estabelecimento. A conta e o profissional têm de ser a mesma pessoa (cadastro ou CPF); sem
// dado para conferir, só com a confirmação expressa de quem liga, que fica na trilha.
// Encerrar fecha a vigência ontem; o que começou hoje é anulado por exclusão lógica. Nada é apagado.
import {
  esquemaVincularLoginProfissional,
  MENSAGEM_PESSOA_NAO_CONFERIDA,
  mensagemOutroLoginNoProfissional,
  RECUSA_OUTRO_LOGIN_NO_PROFISSIONAL,
  RECUSA_PESSOA_NAO_CONFERIDA,
} from '@sgh/contratos';
import { definirOperacao, type Leitor, recusa, type TxOperacao } from '@sgh/nucleo';

export const TABELAS_VINCULO_PROFISSIONAL = ['usuario_vinculo_profissional', 'usuario_profissional'] as const;
type Tabela = (typeof TABELAS_VINCULO_PROFISSIONAL)[number];

const VIGENTE = `v.excluido_em IS NULL AND (v.vigencia_fim IS NULL OR v.vigencia_fim >= CURRENT_DATE)`;

/**
 * As ligações em vigor da conta com um profissional, neste estabelecimento (um parâmetro: o estabelecimento). A conta que
 * só tem a ligação do cliente (`geral`; caso da base importada) também conta: o prontuário assina por ela.
 */
export const LIGACOES_DA_CONTA = `(
  SELECT v.id, v.usuario_id, v.profissional_id, v.vigencia_inicio, 0 AS geral FROM usuario_vinculo_profissional v
   WHERE v.estabelecimento_id = ? AND v.profissional_id IS NOT NULL AND ${VIGENTE}
  UNION ALL
  SELECT g.id, g.usuario_id, g.profissional_id, g.vigencia_inicio, 1 FROM usuario_profissional g
   WHERE g.excluido_em IS NULL AND (g.vigencia_fim IS NULL OR g.vigencia_fim >= CURRENT_DATE)
     AND NOT EXISTS (SELECT 1 FROM usuario_vinculo_profissional v
                      WHERE v.usuario_id = g.usuario_id AND v.profissional_id IS NOT NULL AND ${VIGENTE}))`;
const dia = (d: Date): string =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const diaDe = (v: unknown): string => (v instanceof Date ? dia(v) : String(v).slice(0, 10));
const inteiro = (v: unknown): number | null => (v === null || v === undefined ? null : Number(v));

interface Linha {
  readonly id: number;
  readonly versao: number;
  readonly inicio: string;
  readonly profissional: number | null;
}

async function vigentes(
  tx: TxOperacao,
  tabela: Tabela,
  usuario: number,
  est: number | null,
): Promise<Linha[]> {
  const ls = await tx.consultarParaAtualizar(
    `SELECT v.id, v.versao, v.vigencia_inicio, v.profissional_id FROM ${tabela} v
      WHERE v.usuario_id = ? ${est === null ? '' : 'AND v.estabelecimento_id = ?'} AND ${VIGENTE} ORDER BY v.id`,
    est === null ? [usuario] : [usuario, est],
    { teto: 100 },
  );
  return ls.map((x) => ({
    id: Number(x['id']),
    versao: Number(x['versao']),
    inicio: diaDe(x['vigencia_inicio']),
    profissional: inteiro(x['profissional_id']),
  }));
}

async function fechar(tx: TxOperacao, tabela: Tabela, linhas: readonly Linha[]): Promise<void> {
  const agora = new Date();
  const hoje = dia(agora);
  const ontem = dia(new Date(agora.getFullYear(), agora.getMonth(), agora.getDate() - 1));
  for (const l of linhas)
    await tx.alterar(
      tabela,
      l.id,
      l.versao,
      l.inicio >= hoje ? { excluido_em: agora, excluido_por: tx.contexto.usuario } : { vigencia_fim: ontem },
    );
}

/** O login ligado hoje ao profissional no estabelecimento, ou null. Com mais de um (base importada), `preferir` vem antes. */
export async function loginDoProfissional(
  l: Leitor,
  profissional: number,
  est: number,
  preferir = '',
): Promise<{ usuario: number; login: string } | null> {
  const x = await l.uma(
    `SELECT u.id, u.login FROM ${LIGACOES_DA_CONTA} v JOIN usuario u ON u.id = v.usuario_id AND u.excluido_em IS NULL
      WHERE v.profissional_id = ? ORDER BY u.login = ? DESC, v.geral, v.id DESC LIMIT 1`,
    [est, profissional, preferir],
  );
  return x ? { usuario: Number(x['id']), login: String(x['login']) } : null;
}

/** Liga a conta ao profissional neste estabelecimento, com todas as conferências. Devolve o id do vínculo. */
export async function ligarContaAoProfissional(
  tx: TxOperacao,
  p: {
    readonly login: string;
    readonly profissional: number;
    readonly est: number;
    /** Quem liga confirmou que a conta e o profissional são a mesma pessoa (só vale quando falta dado para conferir). */
    readonly pessoaConferida?: boolean | undefined;
  },
): Promise<{ usuario: number; vinculo: number; conferidaPeloCadastro: boolean }> {
  const [u] = await tx.consultarParaAtualizar(
    `SELECT id, COALESCE(cpf, (SELECT pf.cpf FROM pessoa_fisica pf WHERE pf.id = usuario.pessoa_fisica_id)) AS cpf,
            pessoa_fisica_id, situacao, tipo_conta FROM usuario WHERE login = ? AND excluido_em IS NULL`,
    [p.login],
    { teto: 1 },
  );
  if (!u)
    throw recusa('usuario-inexistente', 'Não há conta com este login neste cliente.', { campos: ['login'] });
  const usuario = Number(u['id']);
  if (u['tipo_conta'] !== 'pessoa')
    throw recusa('conta-de-servico', 'Esta conta não é de uma pessoa: não assina como profissional.', {
      campos: ['login'],
    });
  if (['bloqueado', 'inativo'].includes(String(u['situacao'])))
    throw recusa('conta-sem-acesso', 'A conta está bloqueada ou inativa: resolva a situação dela antes.', {
      campos: ['login'],
    });
  if (
    !(await tx.uma(
      `SELECT v.id FROM usuario_estabelecimento v WHERE v.usuario_id = ? AND v.estabelecimento_id = ? AND ${VIGENTE}`,
      [usuario, p.est],
    ))
  )
    throw recusa('conta-fora-do-estabelecimento', 'A conta não tem acesso a este estabelecimento.', {
      campos: ['login'],
    });
  // Travado para dois pedidos ao mesmo tempo não ligarem duas contas ao mesmo profissional.
  const [prof] = await tx.consultarParaAtualizar(
    `SELECT pr.id, pr.situacao, pr.pessoa_fisica_id, pf.cpf FROM profissional pr JOIN pessoa_fisica pf ON pf.id = pr.pessoa_fisica_id
      WHERE pr.id = ? AND pr.excluido_em IS NULL`,
    [p.profissional],
    { teto: 1 },
  );
  if (!prof) throw recusa('profissional-inexistente', 'Profissional não encontrado.');
  if (prof['situacao'] === 'inativo')
    throw recusa('profissional-inativo', 'O profissional está inativo: reative o cadastro dele antes.');
  const pessoaDaConta = inteiro(u['pessoa_fisica_id']);
  const doisCpfs = Boolean(u['cpf'] && prof['cpf']);
  const mesmaPessoa =
    (pessoaDaConta !== null && pessoaDaConta === Number(prof['pessoa_fisica_id'])) ||
    (doisCpfs && u['cpf'] === prof['cpf']);
  if (!mesmaPessoa && (doisCpfs || pessoaDaConta !== null))
    throw recusa(
      'pessoas-diferentes',
      'A conta e o profissional são de pessoas diferentes. Confira o nome e o CPF nos dois cadastros.',
      { campos: ['login'] },
    );
  const daConta = await vigentes(tx, 'usuario_vinculo_profissional', usuario, p.est);
  if (daConta.some((v) => v.profissional === p.profissional))
    throw recusa('sem-alteracao', 'Esta conta já está ligada a este profissional.');
  if (daConta.some((v) => v.profissional !== null))
    throw recusa(
      'login-de-outro-profissional',
      'Esta conta já está ligada a outro profissional. Encerre a ligação atual antes (um login, um profissional).',
      { campos: ['login'] },
    );
  // Um login, um profissional: vale também a ligação de outro estabelecimento e a que só existe no cliente.
  const noCliente = await vigentes(tx, 'usuario_profissional', usuario, null);
  const emOutros = (await vigentes(tx, 'usuario_vinculo_profissional', usuario, null)).filter(
    (v) => v.profissional !== null,
  );
  if ((emOutros.length > 0 ? emOutros : noCliente).some((v) => v.profissional !== p.profissional))
    throw recusa(
      'login-de-outro-profissional',
      emOutros.length > 0
        ? 'Esta conta já está ligada a outro profissional em outro estabelecimento. Encerre aquela ligação antes (um login, um profissional).'
        : 'Esta conta já está ligada a outro profissional. Encerre a ligação atual antes (um login, um profissional).',
      { campos: ['login'] },
    );
  const outro = await loginDoProfissional(tx, p.profissional, p.est);
  if (outro && outro.usuario !== usuario)
    throw recusa(RECUSA_OUTRO_LOGIN_NO_PROFISSIONAL, mensagemOutroLoginNoProfissional(outro.login), {
      campos: ['login'],
    });
  if (!mesmaPessoa && p.pessoaConferida !== true)
    throw recusa(RECUSA_PESSOA_NAO_CONFERIDA, MENSAGEM_PESSOA_NAO_CONFERIDA, { campos: ['pessoaConferida'] });
  const hoje = dia(new Date());
  // A ligação da conta como colaborador sem registro (se houver) dá lugar à do profissional.
  await fechar(tx, 'usuario_vinculo_profissional', daConta);
  // A chave única cobre as linhas anuladas: ligar de novo no mesmo dia reabre a mesma linha; o anterior vai à trilha.
  const [mesmoDia] = await tx.consultarParaAtualizar(
    `SELECT id, versao FROM usuario_vinculo_profissional WHERE usuario_id = ? AND estabelecimento_id = ? AND vigencia_inicio = ?`,
    [usuario, p.est, hoje],
    { teto: 1 },
  );
  let vinculo: number;
  if (mesmoDia) {
    vinculo = Number(mesmoDia['id']);
    await tx.alterar('usuario_vinculo_profissional', vinculo, Number(mesmoDia['versao']), {
      profissional_id: p.profissional,
      colaborador_id: null,
      vigencia_fim: null,
      excluido_em: null,
      excluido_por: null,
    });
  } else
    vinculo = await tx.incluir('usuario_vinculo_profissional', {
      usuario_id: usuario,
      estabelecimento_id: p.est,
      profissional_id: p.profissional,
      vigencia_inicio: hoje,
    });
  if (!noCliente.some((v) => v.profissional === p.profissional)) {
    await fechar(tx, 'usuario_profissional', noCliente);
    await tx.incluir('usuario_profissional', {
      usuario_id: usuario,
      profissional_id: p.profissional,
      vigencia_inicio: hoje,
    });
  }
  return { usuario, vinculo, conferidaPeloCadastro: mesmaPessoa };
}

/** Encerra a ligação da conta com o profissional neste estabelecimento (ou a do cliente, quando só ela existe). */
export async function desligarContaDoProfissional(
  tx: TxOperacao,
  p: { readonly usuario: number; readonly est: number },
): Promise<{ tabela: Tabela; vinculo: number; profissional: number }> {
  const comProfissional = async (est: number | null) =>
    (await vigentes(tx, 'usuario_vinculo_profissional', p.usuario, est)).filter(
      (v) => v.profissional !== null,
    );
  const daqui = await comProfissional(p.est);
  const noCliente = await vigentes(tx, 'usuario_profissional', p.usuario, null);
  const [geral] = noCliente;
  if (!daqui[0] && geral && (await comProfissional(null)).length === 0) {
    await fechar(tx, 'usuario_profissional', noCliente);
    return { tabela: 'usuario_profissional', vinculo: geral.id, profissional: Number(geral.profissional) };
  }
  const atual = daqui[0];
  if (!atual) throw recusa('sem-vinculo', 'Esta conta não está ligada a um profissional.');
  await fechar(tx, 'usuario_vinculo_profissional', daqui);
  if ((await comProfissional(null)).length === 0) await fechar(tx, 'usuario_profissional', noCliente);
  return {
    tabela: 'usuario_vinculo_profissional',
    vinculo: atual.id,
    profissional: Number(atual.profissional),
  };
}

/** Aba "Login do sistema" do profissional: liga, troca ou desliga o login (sempre com a justificativa). */
export function operacaoVincularLogin() {
  return definirOperacao({
    nome: 'cadastro.vincular_login_profissional',
    tabelas: [...TABELAS_VINCULO_PROFISSIONAL],
    entrada: esquemaVincularLoginProfissional,
    acao: 'alteracao',
    critica: true,
    async gravar(tx, e, ctx): Promise<Record<string, number>> {
      const est = Number(ctx.estabelecimento);
      const reg = await tx.uma(
        'SELECT principal FROM inscricao_conselho WHERE id = ? AND profissional_id = ? AND excluido_em IS NULL',
        [e.registro, e.profissional],
      );
      if (!reg) throw recusa('registro-inexistente', 'Registro não encontrado.');
      const ligado = await loginDoProfissional(tx, e.profissional, est, e.versao.trim().toUpperCase());
      // A ligação é do profissional; a tela a mostra no registro principal.
      const noRegistro = Number(reg['principal']) === 1 ? (ligado?.login ?? '') : '';
      if (noRegistro.toUpperCase() !== e.versao.trim().toUpperCase())
        throw recusa(
          'conflito-login',
          'O login deste registro mudou em outro terminal. Releia o cadastro e tente de novo.',
          { campos: ['login'] },
        );
      if (ligado && noRegistro === '')
        throw recusa(RECUSA_OUTRO_LOGIN_NO_PROFISSIONAL, mensagemOutroLoginNoProfissional(ligado.login), {
          campos: ['login'],
        });
      if ((e.login ?? '') === noRegistro.toUpperCase())
        throw recusa('sem-alteracao', 'O registro já está com este login.');
      if (!e.justificativa)
        throw recusa(
          'justificativa-obrigatoria',
          'Ligar, trocar ou desligar o login de um profissional exige a justificativa (fica no histórico).',
          { campos: ['justificativa'] },
        );
      const novo = e.login
        ? await tx.uma('SELECT id FROM usuario WHERE login = ? AND excluido_em IS NULL', [e.login])
        : null;
      if (ctx.usuario !== null && [ligado?.usuario, inteiro(novo?.['id'])].includes(ctx.usuario))
        throw recusa(
          'a-si-mesmo',
          'Ninguém liga, troca nem desliga o próprio login de profissional (segregação de funções). Peça a outra pessoa.',
          { campos: ['login'] },
        );
      if (ligado) await desligarContaDoProfissional(tx, { usuario: ligado.usuario, est });
      if (e.login)
        await ligarContaAoProfissional(tx, {
          login: e.login,
          profissional: e.profissional,
          est,
          pessoaConferida: e.pessoaConferida,
        });
      return { registro: e.registro, semRegistroAtivo: 0 };
    },
    alvo: (e) => ({ tabela: 'profissional', id: e.profissional }),
    trilha: (e) => ({
      motivo: e.justificativa ?? null,
      ...(e.pessoaConferida ? { dados: { pessoaConferidaPorQuemLigou: true } } : {}),
    }),
  });
}
