// Anexo da cópia do prontuário no balcão (03-PEP L131): a procuração e a autorização do paciente vão direto pela porta de
// armazenamento do núcleo (ADR 0004: disco local sob ARQUIVOS_RAIZ, metadado na tabela `arquivo` com trilha), sem passar
// pela digitalização certificada. O id do registro `arquivo` volta à tela e entra no pedido, na decisão ou na entrega
// (`procuracaoArquivo`/`autorizacaoArquivo`), que o conferem no banco. O conteúdo é conferido pela assinatura do formato
// (PDF, JPEG ou PNG) e pelo tamanho; o arquivo é imutável e fica com a guarda do prontuário (20 anos, Lei 13.787/2018,
// art. 6; em dev/ci, sem guarda). Nunca vai a log. Sem núcleo (sessão sintética), 503: o pedido aponta para a tabela
// `arquivo` do banco do cliente, e um anexo em memória não teria registro para conferir.
import { createHash } from 'node:crypto';
import { z } from 'zod';
import { ErroProblema } from '../../problema.filter.js';
import { ambienteCurto, type ArquivosDoModulo, dataDaqui } from '../arquivos-locais.js';

/** O documento anexado: a procuração do procurador ou a autorização do paciente para outra pessoa. */
export const DOCUMENTOS_ANEXO_COPIA = ['procuracao', 'autorizacao'] as const;
export type DocumentoAnexoCopia = (typeof DOCUMENTOS_ANEXO_COPIA)[number];
/** Formatos aceitos (foto do documento ou PDF do escâner). */
export const TIPOS_ANEXO_COPIA = ['application/pdf', 'image/jpeg', 'image/png'] as const;
/** Teto do arquivo (cabe no corpo JSON da API em base64). */
export const TAMANHO_MAXIMO_ANEXO_COPIA = 700_000;
/** Guarda do prontuário (Lei 13.787/2018, art. 6). */
export const ANOS_GUARDA_ANEXO_COPIA = 20;

const ASSINATURA: Readonly<Record<(typeof TIPOS_ANEXO_COPIA)[number], readonly number[]>> = {
  'application/pdf': [0x25, 0x50, 0x44, 0x46],
  'image/jpeg': [0xff, 0xd8, 0xff],
  'image/png': [0x89, 0x50, 0x4e, 0x47],
};
const EXTENSAO: Readonly<Record<(typeof TIPOS_ANEXO_COPIA)[number], string>> = {
  'application/pdf': 'pdf',
  'image/jpeg': 'jpg',
  'image/png': 'png',
};

export const esquemaAnexoCopia = z
  .object({
    documento: z.enum(DOCUMENTOS_ANEXO_COPIA),
    tipoMime: z.enum(TIPOS_ANEXO_COPIA),
    conteudo: z
      .string()
      .min(16)
      .max(Math.ceil((TAMANHO_MAXIMO_ANEXO_COPIA * 4) / 3) + 4)
      .regex(/^[A-Za-z0-9+/]+={0,2}$/),
  })
  .strict();

export interface AnexoCopiaConferido {
  readonly documento: DocumentoAnexoCopia;
  readonly tipoMime: (typeof TIPOS_ANEXO_COPIA)[number];
  readonly bytes: Uint8Array;
  readonly hash: string;
}

const invalido = (detalhe: string) =>
  new ErroProblema('entrada-invalida', 400, 'Anexo recusado', detalhe, { codigo: 'anexo-invalido' });

/** Confere a entrada: documento, formato declarado igual ao conteúdo e tamanho dentro do teto. */
export function conferirAnexoCopia(corpo: unknown): AnexoCopiaConferido {
  const r = esquemaAnexoCopia.safeParse(corpo);
  if (!r.success) throw invalido('Envie a procuração ou a autorização em PDF, JPEG ou PNG, com até 700 KB.');
  const bytes = new Uint8Array(Buffer.from(r.data.conteudo, 'base64'));
  if (bytes.length < 16 || bytes.length > TAMANHO_MAXIMO_ANEXO_COPIA)
    throw invalido('O arquivo está vazio ou passa de 700 KB.');
  if (!ASSINATURA[r.data.tipoMime].every((v, i) => bytes[i] === v))
    throw invalido('O conteúdo do arquivo não é do formato informado.');
  return {
    documento: r.data.documento,
    tipoMime: r.data.tipoMime,
    bytes,
    hash: createHash('sha256').update(bytes).digest('hex'),
  };
}

export interface AnexoCopiaGuardado {
  /** O id do registro `arquivo` (vai ao pedido como procuracaoArquivo ou autorizacaoArquivo). */
  readonly arquivo: number;
  readonly documento: DocumentoAnexoCopia;
  readonly tamanho: number;
  /** O mesmo conteúdo já estava guardado (a porta não cria segunda cópia). */
  readonly reaproveitado: boolean;
}

export const ARQUIVOS_COPIA_PRONTUARIO = Symbol('ARQUIVOS_COPIA_PRONTUARIO');

/** Guarda o anexo conferido pela porta de arquivos do estabelecimento da sessão. */
export async function guardarAnexoCopia(
  arquivos: ArquivosDoModulo,
  hospital: string,
  a: AnexoCopiaConferido,
  env: NodeJS.ProcessEnv = process.env,
): Promise<AnexoCopiaGuardado> {
  const curto = ambienteCurto(env);
  const g = await arquivos.guardar(hospital, {
    conteudo: a.bytes,
    nomeOriginal: `copia-prontuario-${a.documento}-${a.hash.slice(0, 16)}.${EXTENSAO[a.tipoMime]}`,
    tipoMime: a.tipoMime,
    finalidade: `copia_prontuario_${a.documento}`,
    entidade: 'solicitacao_copia_prontuario',
    retencaoAte: curto ? null : dataDaqui(ANOS_GUARDA_ANEXO_COPIA),
    imutavel: !curto,
  });
  return { arquivo: g.id, documento: a.documento, tamanho: a.bytes.length, reaproveitado: g.reaproveitado };
}
