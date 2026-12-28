<script setup lang="ts">
// Tabelas de preço do hospital: criar a tabela já com a primeira edição, corrigir, abrir e encerrar edições, e o preço de
// cada item por data de início. Preço já usado em conta não muda: entra um novo com outra data. Nada se apaga.
import type { TabelaCadastro } from '@sgh/contratos';
import { REFERENCIAS_TABELA_PRECO, TIPOS_TABELA_COMERCIAL } from '@sgh/contratos';
import {
  PARTES_DO_PRECO,
  totalDoPrecoItem,
  validarEdicaoTabela,
  validarPeriodo,
  validarPrecoItem,
  type ValoresPrecoItem,
} from '@sgh/dominio-preco';
import { SanteBotao } from '@sgh/ui';
import { useQuery } from '@tanstack/vue-query';
import { computed, ref } from 'vue';
import MensagemErro from '../../../casca/MensagemErro.vue';
import { pode } from '../../../casca/sessao/pode.js';
import { dataBr } from '../../cadastro/formato.js';
import { lerPrecosDaTabela, lerTabelasCadastro } from '../api-comercial.js';
import CamposComerciais from '../componentes/CamposComerciais.vue';
import {
  type CampoComercial,
  doRegistro,
  errosDeDigitacao,
  type FormularioComercial,
  paraEnvio,
} from '../formulario-comercial.js';
import { usarComercial } from '../usar-comercial.js';

const podeEditar = computed(() => pode('preco.tabela.editar'));
const q = useQuery({ queryKey: ['tabelas-cadastro'], queryFn: lerTabelasCadastro });
const escolhida = ref(0);
const tabela = computed(() => q.data.value?.tabelas.find((x) => x.id === escolhida.value) ?? null);
const edita = computed(() => podeEditar.value && tabela.value !== null && !tabela.value.daRede);
const busca = ref('');
const termo = ref('');
const pagina = ref(0);
const precos = useQuery({
  queryKey: computed(() => ['precos-tabela', escolhida.value, termo.value, pagina.value]),
  queryFn: () => lerPrecosDaTabela(escolhida.value, termo.value, pagina.value),
  enabled: computed(() => escolhida.value > 0),
});
const paginas = computed(() => Math.max(1, Math.ceil((precos.data.value?.total ?? 0) / 25)));
const { tc, erro, mensagem, ocupado, gravar, opcoes, periodo } = usarComercial(async () => {
  await q.refetch();
  if (escolhida.value) await precos.refetch();
});
const reais = (v: number) => v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });

type Aberto = 'nova' | 'tabela' | 'edicao' | 'encerrar' | 'item' | 'preco' | 'retirar';
const aberto = ref<Aberto | null>(null);
const alvo = ref(0);
const form = ref<FormularioComercial>({});
const tentou = ref(false);
const preco = computed(() => precos.data.value?.itens.find((x) => x.id === alvo.value) ?? null);
const edicaoAlvo = computed(() => tabela.value?.edicoes.find((x) => x.id === alvo.value) ?? null);

const camposTabela = computed<CampoComercial[]>(() => [
  { campo: 'descricao', tipo: 'texto', rotulo: tc('nome'), maximo: 150, obrigatorio: true },
  {
    campo: 'convenioId',
    tipo: 'opcao',
    numerica: true,
    rotulo: tc('tabelas.convenio'),
    opcoes: [
      { valor: '', rotulo: tc('tabelas.todos') },
      ...(q.data.value?.convenios ?? []).map((c) => ({ valor: String(c.id), rotulo: c.nome })),
    ],
  },
  {
    campo: 'tipoItem',
    tipo: 'opcao',
    rotulo: tc('tabelas.tipoItem'),
    obrigatorio: true,
    opcoes: opcoes('tabelas.tipos', TIPOS_TABELA_COMERCIAL),
  },
  {
    campo: 'referencia',
    tipo: 'opcao',
    rotulo: tc('tabelas.referencia'),
    obrigatorio: true,
    opcoes: opcoes('tabelas.referencias', REFERENCIAS_TABELA_PRECO),
  },
  { campo: 'codigoTabelaTiss', tipo: 'texto', rotulo: tc('tabelas.codigoTabelaTiss'), maximo: 2 },
  {
    campo: 'situacao',
    tipo: 'opcao',
    rotulo: tc('situacao'),
    obrigatorio: true,
    opcoes: opcoes('tabelas.situacoes', ['em_elaboracao', 'ativa', 'inativa']),
  },
  { campo: 'observacao', tipo: 'area', rotulo: tc('observacao'), maximo: 5000 },
]);
const camposEdicao = computed<CampoComercial[]>(() => [
  { campo: 'edicao', tipo: 'texto', rotulo: tc('tabelas.edicao'), maximo: 30, obrigatorio: true },
  { campo: 'inicio', tipo: 'data', rotulo: tc('inicio'), obrigatorio: true },
  { campo: 'fim', tipo: 'data', rotulo: tc('fim') },
]);
const camposValores = computed<CampoComercial[]>(() => [
  { campo: 'inicio', tipo: 'data', rotulo: tc('inicio'), obrigatorio: true },
  ...PARTES_DO_PRECO.map((campo): CampoComercial => ({
    campo,
    tipo: 'decimal',
    rotulo: tc(`tabelas.${campo}`),
  })),
]);
const campos = computed<readonly CampoComercial[]>(() => {
  switch (aberto.value) {
    case 'nova':
      return [
        { campo: 'codigo', tipo: 'texto', rotulo: tc('codigo'), maximo: 30, obrigatorio: true },
        ...camposTabela.value,
        ...camposEdicao.value,
      ];
    case 'tabela':
      return camposTabela.value;
    case 'edicao':
      return camposEdicao.value;
    case 'encerrar':
      return [{ campo: 'fim', tipo: 'data', rotulo: tc('fimEncerrar'), obrigatorio: true }];
    case 'item':
      return [
        {
          campo: 'codigoItem',
          tipo: 'texto',
          rotulo: tc('tabelas.codigoItem'),
          maximo: 20,
          obrigatorio: true,
        },
        ...camposValores.value,
      ];
    case 'preco':
      return camposValores.value;
    case 'retirar':
      return [
        {
          campo: 'inicio',
          tipo: 'opcao',
          rotulo: tc('tabelas.qualPreco'),
          obrigatorio: true,
          opcoes: [
            { valor: '', rotulo: tc('escolha') },
            ...(preco.value?.vigencias ?? []).map((v) => ({
              valor: v.inicio,
              rotulo: `${dataBr(v.inicio)}: ${reais(v.total)}`,
            })),
          ],
        },
        { campo: 'motivo', tipo: 'texto', rotulo: tc('motivo'), maximo: 500, obrigatorio: true },
      ];
    default:
      return [];
  }
});
const separar = (v: Record<string, unknown>) => ({
  inicio: String(v['inicio'] ?? ''),
  valores: Object.fromEntries(
    PARTES_DO_PRECO.map((k) => [k, (v[k] as number | null) ?? 0]),
  ) as unknown as ValoresPrecoItem,
});
const comPreco = computed(() => aberto.value === 'item' || aberto.value === 'preco');
const total = computed(() => {
  const { valores } = separar(paraEnvio(campos.value, form.value));
  const t = comPreco.value ? totalDoPrecoItem(valores) : 0;
  return Number.isFinite(t) ? t : 0;
});
const errosAgora = computed<Record<string, string>>(() => {
  const e = errosDeDigitacao(campos.value, form.value);
  const tiss = String(form.value['codigoTabelaTiss'] ?? '').trim();
  if (tiss && !/^\d{2}$/.test(tiss)) e['codigoTabelaTiss'] = 'São dois algarismos, por exemplo 22.';
  if (form.value['referencia'] === 'operadora' && !form.value['convenioId'])
    e['convenioId'] = 'Diga de qual convênio é a tabela.';
  if (Object.keys(e).length) return e;
  const v = paraEnvio(campos.value, form.value);
  const ed = { edicao: String(v['edicao']), inicio: String(v['inicio']), fim: v['fim'] as string | null };
  if (aberto.value === 'nova') return validarEdicaoTabela(ed, []);
  if (aberto.value === 'edicao') return validarEdicaoTabela(ed, tabela.value?.edicoes ?? []);
  if (aberto.value === 'encerrar')
    return validarPeriodo({ inicio: edicaoAlvo.value?.inicio ?? '', fim: ed.fim });
  return comPreco.value ? validarPrecoItem(separar(v)) : {};
});
const erros = computed(() => (tentou.value ? errosAgora.value : {}));

function abrir(o: Aberto, id = 0, registro: Record<string, unknown> = {}): void {
  aberto.value = o;
  alvo.value = id;
  form.value = doRegistro(campos.value, registro);
  tentou.value = false;
  erro.value = null;
  mensagem.value = null;
}
function escolher(t: TabelaCadastro): void {
  escolhida.value = t.id;
  aberto.value = null;
  busca.value = '';
  termo.value = '';
  pagina.value = 0;
}
function buscar(): void {
  termo.value = busca.value.trim();
  pagina.value = 0;
}
async function salvar(): Promise<void> {
  tentou.value = true;
  if (Object.keys(errosAgora.value).length || ocupado.value) return;
  const v = paraEnvio(campos.value, form.value);
  const base = `precos/cadastro/tabelas/${escolhida.value}`;
  let ok: number | null = null;
  switch (aberto.value) {
    case 'nova': {
      const { edicao, inicio, fim, ...dados } = v;
      ok = await gravar('POST', 'precos/cadastro/tabelas', {
        ...dados,
        primeiraEdicao: { edicao, inicio, fim },
      });
      if (ok !== null) escolhida.value = ok;
      break;
    }
    case 'tabela':
      ok = await gravar('PUT', base, { ...v, versao: tabela.value?.versao });
      break;
    case 'edicao':
      ok = await gravar('POST', `${base}/edicoes`, v);
      break;
    case 'encerrar':
      ok = await gravar('POST', `${base}/edicoes/${alvo.value}/encerramento`, {
        ...v,
        versao: edicaoAlvo.value?.versao,
      });
      break;
    case 'item':
      ok = await gravar('POST', `${base}/precos`, { codigoItem: v['codigoItem'], ...separar(v) });
      break;
    case 'preco':
      ok = await gravar('POST', `${base}/precos/${alvo.value}/vigencias`, separar(v));
      break;
    case 'retirar':
      ok = await gravar('POST', `${base}/precos/${alvo.value}/retirada`, v);
      break;
  }
  if (ok !== null) aberto.value = null;
}
const mudarUso = (p: { id: number; versao: number; ativo: boolean }) =>
  gravar('POST', `precos/cadastro/tabelas/${escolhida.value}/precos/${p.id}/situacao`, {
    versao: p.versao,
    ativo: !p.ativo,
  });
const tituloDoForm = computed(() =>
  aberto.value === 'nova'
    ? tc('tabelas.nova')
    : aberto.value === 'edicao'
      ? tc('tabelas.novaEdicao')
      : aberto.value === 'item'
        ? tc('tabelas.incluirItem')
        : aberto.value === 'preco'
          ? tc('tabelas.novoPrecoDe', { nome: preco.value?.descricao ?? '' })
          : aberto.value === 'retirar'
            ? `${tc('tabelas.retirar')}: ${preco.value?.descricao ?? ''}`
            : aberto.value === 'encerrar'
              ? `${tc('encerrar')} ${edicaoAlvo.value?.edicao ?? ''}`
              : `${tc('editar')} ${tabela.value?.descricao ?? ''}`,
);
</script>

<template>
  <section class="tela" aria-labelledby="tabelas-titulo" data-testid="tela-cadastro-tabelas">
    <h1 id="tabelas-titulo">{{ tc('tabelas.titulo') }}</h1>
    <p>{{ tc('tabelas.texto') }}</p>
    <p>
      <router-link to="/precos/itens">{{ tc('tabelas.itens') }}</router-link>
    </p>
    <SanteBotao
      v-if="podeEditar && aberto !== 'nova'"
      :rotulo="tc('tabelas.nova')"
      data-testid="tabela-nova"
      @acionar="abrir('nova', 0, { tipoItem: 'misto', referencia: 'propria', situacao: 'ativa' })"
    />
    <p v-if="mensagem" role="status" data-testid="tabelas-mensagem">{{ mensagem }}</p>
    <MensagemErro v-if="erro" :erro="erro" />
    <form
      v-if="aberto && podeEditar"
      class="formulario"
      novalidate
      data-testid="form-tabela"
      @submit.prevent="salvar"
    >
      <h2>{{ tituloDoForm }}</h2>
      <p v-if="aberto === 'preco'">{{ tc('tabelas.novoPrecoTexto') }}</p>
      <p v-if="aberto === 'retirar'">{{ tc('tabelas.retirarTexto') }}</p>
      <CamposComerciais v-model="form" :campos="campos" :erros="erros" prefixo="tab" />
      <p v-if="comPreco" data-testid="tab-total">{{ tc('tabelas.total', { valor: reais(total) }) }}</p>
      <div class="botoes">
        <SanteBotao
          :rotulo="
            aberto === 'encerrar'
              ? tc('confirmarEncerramento')
              : aberto === 'retirar'
                ? tc('tabelas.confirmarRetirada')
                : tc('salvar')
          "
          tipo="submit"
          :desabilitado="ocupado"
          data-testid="tab-salvar"
        />
        <SanteBotao :rotulo="tc('cancelar')" variante="texto" @acionar="aberto = null" />
      </div>
    </form>

    <MensagemErro v-if="q.isError.value" :erro="q.error.value" />
    <p v-else-if="!q.data.value" role="status">{{ tc('carregando') }}</p>
    <p v-else-if="q.data.value.tabelas.length === 0" data-testid="tabelas-vazio">{{ tc('tabelas.vazio') }}</p>
    <table v-else data-testid="lista-tabelas">
      <thead>
        <tr>
          <th scope="col">{{ tc('codigo') }}</th>
          <th scope="col">{{ tc('nome') }}</th>
          <th scope="col">{{ tc('tabelas.convenio') }}</th>
          <th scope="col">{{ tc('tabelas.tipoItem') }}</th>
          <th scope="col">{{ tc('tabelas.quantidade') }}</th>
          <th scope="col">{{ tc('situacao') }}</th>
          <th scope="col">{{ tc('acoes') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="x in q.data.value.tabelas" :key="x.id" :aria-current="x.id === escolhida || undefined">
          <td>{{ x.codigo }}</td>
          <th scope="row">
            {{ x.descricao }} <em v-if="x.daRede">({{ tc('tabelas.daRede') }})</em>
          </th>
          <td>{{ x.convenio ?? tc('tabelas.todos') }}</td>
          <td>{{ tc(`tabelas.tipos.${x.tipoItem}`) }}</td>
          <td>{{ x.itens }}</td>
          <td>{{ tc(`tabelas.situacoes.${x.situacao}`) }}</td>
          <td class="botoes">
            <SanteBotao
              :rotulo="tc('tabelas.abrir')"
              variante="texto"
              :data-testid="`tabela-abrir-${x.id}`"
              @acionar="escolher(x)"
            />
            <SanteBotao
              v-if="podeEditar && !x.daRede"
              :rotulo="tc('editar')"
              variante="texto"
              :data-testid="`tabela-editar-${x.id}`"
              @acionar="(escolher(x), abrir('tabela', x.id, { ...x }))"
            />
          </td>
        </tr>
      </tbody>
    </table>

    <template v-if="tabela">
      <h2>{{ tc('tabelas.edicoes', { nome: tabela.descricao }) }}</h2>
      <p>{{ tc('tabelas.edicoesTexto') }}</p>
      <p v-if="tabela.edicoes.length === 0">{{ tc('tabelas.semEdicoes') }}</p>
      <ul v-else data-testid="lista-edicoes">
        <li v-for="v in tabela.edicoes" :key="v.id">
          <strong>{{ v.edicao }}</strong
          >: {{ periodo(v.inicio, v.fim) }}
          <SanteBotao
            v-if="edita"
            :rotulo="tc('encerrar')"
            variante="texto"
            :data-testid="`edicao-encerrar-${v.id}`"
            @acionar="abrir('encerrar', v.id)"
          />
        </li>
      </ul>
      <SanteBotao
        v-if="edita"
        :rotulo="tc('tabelas.novaEdicao')"
        variante="secundario"
        data-testid="edicao-nova"
        @acionar="abrir('edicao')"
      />

      <h2>{{ tc('tabelas.precos', { nome: tabela.descricao }) }}</h2>
      <form class="filtros" role="search" @submit.prevent="buscar">
        <div class="campo">
          <label for="precos-busca">{{ tc('busca') }}</label>
          <input id="precos-busca" v-model="busca" type="search" data-testid="precos-busca" />
        </div>
        <SanteBotao :rotulo="tc('buscar')" tipo="submit" variante="secundario" />
        <SanteBotao
          v-if="edita"
          :rotulo="tc('tabelas.incluirItem')"
          data-testid="preco-incluir"
          @acionar="abrir('item')"
        />
      </form>
      <MensagemErro v-if="precos.isError.value" :erro="precos.error.value" />
      <p v-else-if="!precos.data.value" role="status">{{ tc('carregando') }}</p>
      <p v-else-if="precos.data.value.itens.length === 0" data-testid="precos-vazio">
        {{ tc('tabelas.semPrecos') }}
      </p>
      <template v-else>
        <table data-testid="lista-precos">
          <thead>
            <tr>
              <th scope="col">{{ tc('codigo') }}</th>
              <th scope="col">{{ tc('tabelas.item') }}</th>
              <th scope="col">{{ tc('tabelas.precoAtual') }}</th>
              <th v-if="edita" scope="col">{{ tc('acoes') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="p in precos.data.value.itens" :key="p.id">
              <td>{{ p.codigo }}</td>
              <th scope="row">
                {{ p.descricao }} <em v-if="!p.ativo">({{ tc('tabelas.inativo') }})</em>
              </th>
              <td>
                <span v-if="p.porIndice">{{ tc('tabelas.porIndice') }}</span>
                <template v-else>
                  <div v-for="v in p.vigencias" :key="v.inicio">
                    {{ dataBr(v.inicio) }}: {{ reais(v.total) }}
                  </div>
                </template>
              </td>
              <td v-if="edita" class="botoes">
                <template v-if="!p.porIndice">
                  <SanteBotao
                    :rotulo="tc('tabelas.novoPreco')"
                    variante="texto"
                    :data-testid="`preco-novo-${p.id}`"
                    @acionar="abrir('preco', p.id)"
                  />
                  <SanteBotao
                    v-if="p.vigencias.length > 0"
                    :rotulo="tc('tabelas.retirar')"
                    variante="texto"
                    :data-testid="`preco-retirar-${p.id}`"
                    @acionar="abrir('retirar', p.id)"
                  />
                </template>
                <SanteBotao
                  :rotulo="p.ativo ? tc('tabelas.tirarDeUso') : tc('tabelas.porEmUso')"
                  variante="texto"
                  :desabilitado="ocupado"
                  :data-testid="`preco-uso-${p.id}`"
                  @acionar="mudarUso(p)"
                />
              </td>
            </tr>
          </tbody>
        </table>
        <div v-if="paginas > 1" class="botoes">
          <SanteBotao
            :rotulo="tc('anterior')"
            variante="texto"
            :desabilitado="pagina === 0"
            @acionar="pagina--"
          />
          <span>{{ tc('pagina', { pagina: pagina + 1, total: paginas, n: precos.data.value.total }) }}</span>
          <SanteBotao
            :rotulo="tc('proxima')"
            variante="texto"
            :desabilitado="pagina + 1 >= paginas"
            @acionar="pagina++"
          />
        </div>
      </template>
    </template>
    <p v-if="!podeEditar">{{ tc('somenteConsultaPrecos') }}</p>
  </section>
</template>

<style scoped>
.filtros,
.botoes {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  gap: var(--sgh-espaco-2);
}
.filtros,
.formulario {
  margin: var(--sgh-espaco-2) 0;
}
.campo {
  display: grid;
  gap: var(--sgh-espaco-1);
}
</style>
