// Quem dá um perfil a alguém (criar a conta, trocar o perfil, conceder o perfil, aplicar os acessos de um modelo) não
// entrega poder sobre os acessos dos outros que não tem. A regra é a do domínio (gestaoForaDoAlcance); aqui ficam a
// leitura das ações do perfil e a recusa, comuns às telas de Usuários e de Perfis e permissões.
import { gestaoForaDoAlcance } from '@sgh/dominio-acesso';
import type { Leitor } from '@sgh/nucleo';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import { ErroProblema } from '../../problema.filter.js';
import { autorDaPlataforma } from '../administracao/operacoes-perfil-acesso-propria.js';

/** As ações que o perfil concede no estabelecimento (o de administração concede todas, sem ação marcada). */
export async function lerAcoesDoPerfil(l: Leitor, est: number, codigo: string): Promise<string[]> {
  const p = await l.uma(
    `SELECT id, (administrador OR acesso_amplo) AS tudo FROM perfil_acesso WHERE codigo = ? AND excluido_em IS NULL
        AND (estabelecimento_id IS NULL OR estabelecimento_id = ?) ORDER BY estabelecimento_id IS NULL, id LIMIT 1`,
    [codigo, est],
  );
  if (!p) return [];
  const acoes = Number(p['tudo'])
    ? await l.consultar('SELECT codigo FROM acao_sistema WHERE permissionavel AND ativo', [], {
        teto: 100_000,
      })
    : await l.consultar(
        `SELECT DISTINCT a.codigo FROM perfil_acao pa JOIN acao_sistema a ON a.id = pa.acao_sistema_id
          WHERE pa.perfil_acesso_id = ? AND pa.permitido AND pa.excluido_em IS NULL AND a.ativo`,
        [Number(p['id'])],
        { teto: 100_000 },
      );
  return acoes.map((x) => String(x['codigo']));
}

/** O perfil tem ação de gestão de acessos que o autor não tem. Sem a leitura (memória), a regra não se aplica. */
export async function perfilForaDoAlcance(
  req: RequisicaoAutorizada,
  acoes: (() => Promise<readonly string[]>) | null,
): Promise<boolean> {
  if (!acoes || autorDaPlataforma()) return false;
  const doAutor = new Set(req.sgh?.sessao?.permissoes ?? []);
  return gestaoForaDoAlcance(await acoes(), doAutor, false).length > 0;
}

export async function exigirPerfilNoAlcance(
  req: RequisicaoAutorizada,
  acoes: (() => Promise<readonly string[]>) | null,
): Promise<void> {
  if (!(await perfilForaDoAlcance(req, acoes))) return;
  throw new ErroProblema(
    'recusa-de-negocio',
    409,
    'Operação recusada',
    'Este perfil gere os acessos de outras pessoas e tem ações que você não tem: peça a quem as tem para fazer a troca.',
    { codigo: 'acao-que-nao-tem' },
  );
}
