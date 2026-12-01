// C2-045 (07-FIN linha 90): o aviso do prestador Pix (webhook da API Pix padronizada do Banco Central). O prestador
// chama POST {url cadastrada}/pix sem sessão de usuário; quem recebe é a rota pública
// POST /api/financeiro/pix/webhook/pix. A autenticação tem duas camadas, ambas em falha fechada:
// 1. TLS mútuo na borda: o Caddy confere o certificado do prestador (cadeia do Banco Central) e só então repassa o
//    pedido com o cabeçalho CABECALHO_CERTIFICADO_BORDA (que ele apaga quando vem do lado de fora). Em produção, sem
//    esse cabeçalho, o aviso é recusado.
// 2. O segredo do aviso, na credencial `segredo-aviso` da entrada `pix` da central de integrações (decisão 53),
//    comparado em tempo constante. A API Pix não deixa o prestador mandar cabeçalho próprio, então o segredo vai na
//    URL cadastrada (`?segredo=`) ou no cabeçalho CABECALHO_SEGREDO, quando o prestador permitir.
// Sem sessão, o contexto de gravação vem dos parâmetros da mesma entrada: o estabelecimento que recebe
// (`estabelecimento-aviso`) e a conta de integração que assina a baixa (`usuario-aviso`). Nada é presumido: faltando
// qualquer um, o aviso é recusado e a central registra a falha (a tela mostra "real com falha").
// Fora de produção, o modo é sempre o simulador e o cofre não é lido: o segredo é o do ambiente
// (PIX_AVISO_SEGREDO_SIMULADO); sem ele, a rota não existe (404).
import { createHash, timingSafeEqual } from 'node:crypto';
import type { ModoDaIntegracao } from '../integracao/externas/servico.js';

export const CABECALHO_SEGREDO = 'x-aviso-pix-segredo';
export const CABECALHO_CERTIFICADO_BORDA = 'x-aviso-pix-certificado';
export const CREDENCIAL_SEGREDO_AVISO = 'segredo-aviso';
export const PARAMETRO_ESTABELECIMENTO_AVISO = 'estabelecimento-aviso';
export const PARAMETRO_USUARIO_AVISO = 'usuario-aviso';

export interface PedidoAvisoPix {
  readonly ambiente: string;
  /** O segredo que chegou (cabeçalho ou `?segredo=`); nulo quando ausente. */
  readonly segredoRecebido: string | null;
  /** O que a borda pôs depois de conferir o certificado do prestador; nulo quando ausente. */
  readonly certificadoBorda: string | null;
  /** O segredo do ambiente, só fora de produção. */
  readonly segredoSimulado: string | null;
}

export type AvisoPixAutorizado =
  | { readonly ok: true; readonly estabelecimento: number; readonly usuario: number }
  | {
      readonly ok: false;
      readonly status: 401 | 404 | 503;
      readonly codigo: string;
      readonly motivo: string;
      /** A falha é de configuração do cliente: vai para a central (sem segredo nem dado de pessoa). */
      readonly registrar: boolean;
    };

const recusa = (
  status: 401 | 404 | 503,
  codigo: string,
  motivo: string,
  registrar = false,
): AvisoPixAutorizado => ({ ok: false, status, codigo, motivo, registrar });

/** Comparação em tempo constante (o resumo iguala o tamanho; nada vaza pelo tempo). */
export function segredoConfere(esperado: string, recebido: string): boolean {
  const a = createHash('sha256').update(esperado, 'utf8').digest();
  const b = createHash('sha256').update(recebido, 'utf8').digest();
  return timingSafeEqual(a, b) && esperado.length > 0;
}

function idPositivo(v: string | undefined): number | null {
  const t = (v ?? '').trim();
  if (!/^[1-9]\d{0,9}$/.test(t)) return null;
  const n = Number(t);
  return Number.isSafeInteger(n) ? n : null;
}

/**
 * Decide se o aviso entra e com qual contexto. Recebe o modo da central (o helper único modoDaIntegracao); a ordem é
 * borda, segredo e só depois a configuração do contexto, para que quem não se autentica não descubra nada dela.
 */
export async function autorizarAvisoPix(
  p: PedidoAvisoPix,
  consultar: () => Promise<ModoDaIntegracao>,
): Promise<AvisoPixAutorizado> {
  const recebido = (p.segredoRecebido ?? '').trim();
  const producao = p.ambiente === 'producao';
  let m: ModoDaIntegracao;
  if (producao) {
    if (!(p.certificadoBorda ?? '').trim())
      return recusa(401, 'aviso-sem-certificado', 'O certificado do prestador não foi conferido na borda.');
    m = await consultar();
    if (m.modo !== 'real') return recusa(404, 'aviso-desligado', 'O aviso Pix não está ligado.');
    const esperado = (await m.credencial(CREDENCIAL_SEGREDO_AVISO)) ?? '';
    if (!esperado) return recusa(503, 'aviso-sem-segredo', 'O segredo do aviso Pix não está no cofre.', true);
    if (!recebido || !segredoConfere(esperado, recebido))
      return recusa(401, 'aviso-segredo', 'O segredo do aviso não confere.');
  } else {
    const esperado = (p.segredoSimulado ?? '').trim();
    if (!esperado) return recusa(404, 'aviso-desligado', 'O aviso Pix não está ligado neste ambiente.');
    if (!recebido || !segredoConfere(esperado, recebido))
      return recusa(401, 'aviso-segredo', 'O segredo do aviso não confere.');
    m = await consultar();
  }
  const estabelecimento = idPositivo(m.parametros[PARAMETRO_ESTABELECIMENTO_AVISO]);
  const usuario = idPositivo(m.parametros[PARAMETRO_USUARIO_AVISO]);
  if (estabelecimento === null || usuario === null)
    return recusa(
      503,
      'aviso-sem-contexto',
      'Faltam o estabelecimento e a conta de integração do aviso Pix na central de integrações.',
      producao,
    );
  return { ok: true, estabelecimento, usuario };
}

/**
 * A chave de idempotência do aviso: o resumo do corpo. O prestador reenvia o mesmo aviso até receber 200; o reenvio
 * cai na mesma chave e o executor devolve o resultado gravado (além da idempotência própria pelo fim a fim).
 */
export function chaveIdempotenciaDoAviso(notificacao: unknown): string {
  return `pix-aviso:${createHash('sha256')
    .update(JSON.stringify(notificacao ?? null), 'utf8')
    .digest('hex')
    .slice(0, 64)}`;
}
