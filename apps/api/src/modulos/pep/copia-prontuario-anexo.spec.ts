// Anexo da cópia do prontuário (03-PEP L131): a procuração e a autorização vão direto pela porta de armazenamento.
import { describe, expect, it } from 'vitest';
import type { ArquivosDoModulo, EntradaArquivoModulo } from '../arquivos-locais.js';
import {
  ANOS_GUARDA_ANEXO_COPIA,
  conferirAnexoCopia,
  guardarAnexoCopia,
  TAMANHO_MAXIMO_ANEXO_COPIA,
} from './copia-prontuario-anexo.js';
import { CopiaProntuarioBalcaoController } from './copia-prontuario-balcao.controller.js';

const pdf = Buffer.concat([Buffer.from('%PDF-1.7\n'), Buffer.alloc(64, 0x20)]);
const png = Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), Buffer.alloc(32)]);
const b64 = (b: Buffer) => b.toString('base64');

function portaFalsa() {
  const entradas: { hospital: string; e: EntradaArquivoModulo }[] = [];
  const nao = () => Promise.reject(new Error('não usado'));
  const porta: ArquivosDoModulo = {
    async guardar(hospital, e) {
      entradas.push({ hospital, e });
      return { id: 41, hash: 'x', reaproveitado: false };
    },
    metadado: nao,
    ler: nao,
    excluir: nao,
    fixarRetencao: nao,
  };
  return { porta, entradas };
}

describe('conferirAnexoCopia', () => {
  it('aceita PDF e PNG com o formato conferido pelo conteúdo', () => {
    const a = conferirAnexoCopia({
      documento: 'procuracao',
      tipoMime: 'application/pdf',
      conteudo: b64(pdf),
    });
    expect(a.documento).toBe('procuracao');
    expect(a.bytes.length).toBe(pdf.length);
    expect(a.hash).toMatch(/^[0-9a-f]{64}$/);
    expect(
      conferirAnexoCopia({ documento: 'autorizacao', tipoMime: 'image/png', conteudo: b64(png) }).tipoMime,
    ).toBe('image/png');
  });

  it('recusa formato declarado diferente do conteúdo', () => {
    expect(() =>
      conferirAnexoCopia({ documento: 'autorizacao', tipoMime: 'image/jpeg', conteudo: b64(pdf) }),
    ).toThrow(expect.objectContaining({ detalhe: 'O conteúdo do arquivo não é do formato informado.' }));
  });

  it('recusa documento, formato ou campo fora da lista e conteúdo que não é base64', () => {
    for (const corpo of [
      { documento: 'outro', tipoMime: 'application/pdf', conteudo: b64(pdf) },
      { documento: 'procuracao', tipoMime: 'text/plain', conteudo: b64(pdf) },
      { documento: 'procuracao', tipoMime: 'application/pdf', conteudo: '***não é base64***' },
      { documento: 'procuracao', tipoMime: 'application/pdf', conteudo: b64(pdf), nome: 'x' },
      null,
    ])
      expect(() => conferirAnexoCopia(corpo)).toThrow('Anexo recusado');
  });

  it('recusa arquivo acima do teto', () => {
    const grande = Buffer.concat([pdf, Buffer.alloc(TAMANHO_MAXIMO_ANEXO_COPIA)]);
    expect(() =>
      conferirAnexoCopia({ documento: 'procuracao', tipoMime: 'application/pdf', conteudo: b64(grande) }),
    ).toThrow('Anexo recusado');
  });
});

describe('guardarAnexoCopia', () => {
  const a = conferirAnexoCopia({ documento: 'procuracao', tipoMime: 'application/pdf', conteudo: b64(pdf) });

  it('grava pela porta do estabelecimento, imutável e com a guarda do prontuário fora de dev', async () => {
    const { porta, entradas } = portaFalsa();
    const r = await guardarAnexoCopia(porta, 'H1', a, { AMBIENTE: 'producao' });
    expect(r).toEqual({ arquivo: 41, documento: 'procuracao', tamanho: pdf.length, reaproveitado: false });
    const e = entradas[0]!;
    expect(e.hospital).toBe('H1');
    expect(e.e.finalidade).toBe('copia_prontuario_procuracao');
    expect(e.e.entidade).toBe('solicitacao_copia_prontuario');
    expect(e.e.tipoMime).toBe('application/pdf');
    expect(e.e.nomeOriginal).toMatch(/^copia-prontuario-procuracao-[0-9a-f]{16}\.pdf$/);
    expect(e.e.imutavel).toBe(true);
    const ano = new Date().getUTCFullYear() + ANOS_GUARDA_ANEXO_COPIA;
    expect(e.e.retencaoAte?.slice(0, 4)).toBe(String(ano));
  });

  it('em dev, sem guarda legal nem imutabilidade (armazenamento descartável)', async () => {
    const { porta, entradas } = portaFalsa();
    await guardarAnexoCopia(porta, 'H1', a, { AMBIENTE: 'dev' });
    expect(entradas[0]!.e.retencaoAte).toBeNull();
    expect(entradas[0]!.e.imutavel).toBe(false);
  });
});

describe('POST /api/pep/copias-prontuario/anexo', () => {
  it('sem banco próprio ou sem porta de armazenamento: 503, nada gravado', async () => {
    const { porta, entradas } = portaFalsa();
    const req = {} as never;
    const corpo = { documento: 'procuracao', tipoMime: 'application/pdf', conteudo: b64(pdf) };
    await expect(new CopiaProntuarioBalcaoController(null, porta).anexo(req, corpo)).rejects.toMatchObject({
      status: 503,
    });
    await expect(
      new CopiaProntuarioBalcaoController({} as never, null).anexo(req, corpo),
    ).rejects.toMatchObject({
      status: 503,
    });
    expect(entradas).toHaveLength(0);
  });
});
