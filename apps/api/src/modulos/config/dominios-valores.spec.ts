// Rótulos das tabelas auxiliares: a coluna sem comentário vira palavra com acento, e o comentário que só lista os valores
// gravados não vira rótulo.
import { describe, expect, it } from 'vitest';
import { type ColunaMeta, declararDominio } from './dominios-catalogo.js';
import { rotuloDoValor } from './dominios-valores.js';

describe('rótulos das tabelas auxiliares', () => {
  it('palavras com acento e siglas', () => {
    const r = {
      criticidade_area: 'Criticidade da área',
      exige_inspecao: 'Exige inspeção',
      exige_mascara_n95: 'Exige máscara N95',
      compoe_base_iss: 'Compõe base ISS',
      grupo_balanco_hidrico: 'Grupo balanço hídrico',
      municipio_ibge: 'Município IBGE',
    };
    for (const [coluna, rotulo] of Object.entries(r)) expect(rotuloDoValor(coluna)).toBe(rotulo);
  });

  it('comentário com a lista dos valores gravados não é o rótulo', () => {
    const col = (coluna: string, comentario: string): ColunaMeta => ({
      coluna,
      comentario,
      tipo: 'varchar',
      tipoColuna: 'varchar(30)',
      nulo: false,
      temPadrao: false,
      tamanho: 30,
      escala: null,
      gerada: false,
      referencia: null,
    });
    const d = declararDominio('exemplo_dominio', 'CAD', 'Exemplos', [
      col('codigo', ''),
      col('descricao', ''),
      col('ativo', ''),
      col('versao', ''),
      col('estado_fisico', 'solido, semissolido, liquido ou gasoso'),
      col('tipo_nota', 'Nota de entrada ou de saída'),
    ])!;
    expect(d.campos.find((c) => c.campo === 'estadoFisico')!.rotulo).toBe('Estado físico');
    expect(d.campos.find((c) => c.campo === 'tipoNota')!.rotulo).toBe('Nota de entrada ou de saída');
  });
});
