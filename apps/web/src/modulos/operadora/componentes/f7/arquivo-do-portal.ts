// P10 (08-SGO L113): o arquivo que o prestador envia pelo portal é conteúdo de fora. Só PDF, PNG e JPEG abrem numa aba
// do navegador; qualquer outro tipo (XML, HTML, SVG, texto...) sai como download (`application/octet-stream` + atributo
// `download`), para que um XHTML com script nunca rode na origem do SGH.
const TIPOS_QUE_ABREM = new Set(['application/pdf', 'image/png', 'image/jpeg']);

/** O tipo normalizado que pode abrir numa aba, ou null quando o arquivo deve sair como download. */
export function tipoQueAbreNoNavegador(tipoMime: string | null | undefined): string | null {
  const t = (tipoMime ?? '').split(';')[0]?.trim().toLowerCase() ?? '';
  return TIPOS_QUE_ABREM.has(t) ? t : null;
}

/** Nome de arquivo seguro para o atributo `download`: sem caminho, sem controle nem caractere reservado, até 120. */
export function nomeSeguroDoArquivo(nome: string | null | undefined): string {
  const base = (nome ?? '').split(/[\\/]/).pop() ?? '';
  const semControle = Array.from(base, (c) =>
    c.charCodeAt(0) < 32 || c.charCodeAt(0) === 127 ? '_' : c,
  ).join('');
  const limpo = semControle
    .replace(/[<>:"|?*]/g, '_')
    .replace(/^[.\s]+/, '')
    .trim()
    .slice(0, 120);
  return limpo || 'documento';
}
