// C2-060: o cache de configuração separado por fonte. A causa do "ligada=false" do E2E da gestão da qualidade: o E2E
// sintético e o E2E com banco descartável usam o mesmo Valkey e os mesmos códigos de rede e estabelecimento; a liberação
// lida por um (sem qualidade.gestao) ficava em cache e o outro a usava por até 5 minutos.
import { describe, expect, it } from 'vitest';
import { ArmazemMemoria } from '../../sessao/armazem.js';
import { CacheConfig, espacoDoCache, processoDaFonte } from './cache-config.js';

describe('cache de configuração por espaço', () => {
  it('o cliente do núcleo é o espaço; a memória sintética tem o espaço do processo', () => {
    expect(espacoDoCache('e2e_abc1234', true)).toBe('cliente-e2e_abc1234');
    expect(espacoDoCache('e2e_abc1234', false, 'abcdef12-0000')).toBe('memoria-abcdef12');
    expect(espacoDoCache(null, true, '12345678-0000')).toBe('memoria-12345678');
    expect(espacoDoCache(null, false)).not.toBe(espacoDoCache(null, false));
    // A mesma fonte em memória dá o mesmo espaço (duas instâncias sobre ela invalidam juntas); outra fonte, outro.
    const f1 = {};
    expect(espacoDoCache(null, false, processoDaFonte(f1))).toBe(
      espacoDoCache(null, false, processoDaFonte(f1)),
    );
    expect(processoDaFonte(f1)).not.toBe(processoDaFonte({}));
  });

  it('sem espaço a chave é a de antes; com espaço, dois processos no mesmo armazém não se leem', async () => {
    const armazem = new ArmazemMemoria();
    expect(new CacheConfig(armazem).chave('rede-sintetica', 'pc', 'liberacao')).toBe(
      'sgh:rede-sintetica:cfg:pc:liberacao',
    );
    const banco = new CacheConfig(armazem, espacoDoCache('e2e_abc1234', true));
    const sintetica = new CacheConfig(armazem, espacoDoCache(null, false));
    const desligada = { chaves: [] as string[] };
    const ligada = { chaves: ['qualidade.gestao'] };
    const k = (c: CacheConfig) => c.chave('rede-sintetica', 'pc', 'liberacao');
    expect(await banco.lerOuCarregar(k(banco), 300, () => Promise.resolve(desligada))).toEqual(desligada);
    expect(await sintetica.lerOuCarregar(k(sintetica), 300, () => Promise.resolve(ligada))).toEqual(ligada);
    expect(k(banco)).not.toBe(k(sintetica));
  });
});
