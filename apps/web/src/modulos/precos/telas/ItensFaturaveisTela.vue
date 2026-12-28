<script setup lang="ts">
// Itens faturáveis próprios do hospital: procurar, incluir, corrigir e tirar de uso (nunca apagar). O código e o tipo não
// mudam depois de criados: é por eles que a conta acha o item.
import type { ItemFaturavelCadastro } from '@sgh/contratos';
import { TIPOS_ITEM_PROPRIO, validarItemFaturavel } from '@sgh/dominio-preco';
import { SanteBotao } from '@sgh/ui';
import { useQuery } from '@tanstack/vue-query';
import { computed, ref } from 'vue';
import MensagemErro from '../../../casca/MensagemErro.vue';
import { pode } from '../../../casca/sessao/pode.js';
import { lerItensFaturaveis, lerTabelasCadastro } from '../api-comercial.js';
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
const busca = ref('');
const termo = ref('');
const pagina = ref(0);
const q = useQuery({
  queryKey: computed(() => ['itens-faturaveis', termo.value, pagina.value]),
  queryFn: () => lerItensFaturaveis(termo.value, pagina.value),
});
const apoio = useQuery({ queryKey: ['tabelas-cadastro'], queryFn: lerTabelasCadastro });
const paginas = computed(() => Math.max(1, Math.ceil((q.data.value?.total ?? 0) / 25)));
const { tc, erro, mensagem, ocupado, gravar, opcoes } = usarComercial(() => q.refetch());

const editado = ref<ItemFaturavelCadastro | null>(null);
const aberto = ref(false);
const form = ref<FormularioComercial>({});
const tentou = ref(false);
const campos = computed<CampoComercial[]>(() => {
  const num = (campo: string, tipo: 'inteiro' | 'decimal', maximo: number, obrigatorio = false) => ({
    campo,
    tipo,
    rotulo: tc(`itens.${campo}`),
    maximo,
    obrigatorio,
  });
  const grupos = (apoio.data.value?.grupos ?? []).map((g) => ({ valor: String(g.id), rotulo: g.nome }));
  const e = editado.value;
  if (e && !grupos.some((g) => g.valor === String(e.grupoId)))
    grupos.push({ valor: String(e.grupoId), rotulo: e.grupo });
  return [
    ...(e
      ? []
      : ([
          { campo: 'codigo', tipo: 'texto', rotulo: tc('itens.codigoDica'), maximo: 15, obrigatorio: true },
          {
            campo: 'tipoItem',
            tipo: 'opcao',
            rotulo: tc('itens.tipo'),
            obrigatorio: true,
            opcoes: opcoes('itens.tipos', TIPOS_ITEM_PROPRIO),
          },
        ] as const)),
    { campo: 'descricao', tipo: 'texto', rotulo: tc('itens.descricao'), maximo: 250, obrigatorio: true },
    { campo: 'descricaoResumida', tipo: 'texto', rotulo: tc('itens.descricaoResumida'), maximo: 60 },
    {
      campo: 'grupoId',
      tipo: 'opcao',
      numerica: true,
      rotulo: tc('itens.grupo'),
      obrigatorio: true,
      opcoes: [{ valor: '', rotulo: tc('escolha') }, ...grupos],
    },
    {
      campo: 'sexo',
      tipo: 'opcao',
      rotulo: tc('itens.sexo'),
      obrigatorio: true,
      opcoes: opcoes('itens.sexos', ['ambos', 'masculino', 'feminino']),
    },
    num('idadeMinima', 'inteiro', 150),
    num('idadeMaxima', 'inteiro', 150),
    num('quantidadeMaxima', 'decimal', 99_999),
    num('numeroAuxiliares', 'inteiro', 9, true),
    num('porteAnestesico', 'inteiro', 8),
    {
      campo: 'situacao',
      tipo: 'opcao',
      rotulo: tc('situacao'),
      obrigatorio: true,
      opcoes: opcoes('itens.situacoes', ['ativo', 'inativo', 'bloqueado']),
    },
    ...(form.value['situacao'] && form.value['situacao'] !== 'ativo'
      ? [
          {
            campo: 'motivoInativacao',
            tipo: 'texto',
            rotulo: tc('itens.motivoInativacao'),
            maximo: 150,
          } as const,
        ]
      : []),
    { campo: 'exigeAutorizacao', tipo: 'sim', rotulo: tc('itens.exigeAutorizacao') },
  ];
});
const errosAgora = computed<Record<string, string>>(() => {
  const e = errosDeDigitacao(campos.value, form.value);
  if (!editado.value && !e['codigo'] && !/^[1-9]\d{0,14}$/.test(String(form.value['codigo'] ?? '').trim()))
    e['codigo'] = 'Use só algarismos, sem zero na frente.';
  if (Object.keys(e).length) return e;
  const v = paraEnvio(campos.value, form.value);
  return validarItemFaturavel({
    idadeMinima: v['idadeMinima'] as number | null,
    idadeMaxima: v['idadeMaxima'] as number | null,
    situacao: String(v['situacao']),
    motivoInativacao: (v['motivoInativacao'] as string | null) ?? null,
  });
});
const erros = computed(() => (tentou.value ? errosAgora.value : {}));

function abrir(i: ItemFaturavelCadastro | null): void {
  editado.value = i;
  const inicial = i ?? { tipoItem: 'procedimento', sexo: 'ambos', numeroAuxiliares: 0, situacao: 'ativo' };
  form.value = { situacao: String(inicial.situacao) };
  form.value = doRegistro(campos.value, { ...inicial });
  tentou.value = false;
  erro.value = null;
  mensagem.value = null;
  aberto.value = true;
}
async function salvar(): Promise<void> {
  tentou.value = true;
  if (Object.keys(errosAgora.value).length || ocupado.value) return;
  const v = paraEnvio(campos.value, form.value);
  // A versão sai da lista relida: depois de um conflito, salvar de novo leva a atual.
  const atual = q.data.value?.itens.find((x) => x.id === editado.value?.id) ?? editado.value;
  const ok = atual
    ? await gravar('PUT', `precos/cadastro/itens/${atual.id}`, { ...v, versao: atual.versao })
    : await gravar('POST', 'precos/cadastro/itens', v);
  if (ok !== null) aberto.value = false;
}
function buscar(): void {
  termo.value = busca.value.trim();
  pagina.value = 0;
}
</script>

<template>
  <section class="tela" aria-labelledby="itens-titulo" data-testid="tela-itens-faturaveis">
    <h1 id="itens-titulo">{{ tc('itens.titulo') }}</h1>
    <p>{{ tc('itens.texto') }}</p>
    <form class="filtros" role="search" @submit.prevent="buscar">
      <div class="campo">
        <label for="itens-busca">{{ tc('busca') }}</label>
        <input id="itens-busca" v-model="busca" type="search" data-testid="itens-busca" />
      </div>
      <SanteBotao :rotulo="tc('buscar')" tipo="submit" variante="secundario" />
      <SanteBotao
        v-if="podeEditar && !aberto"
        :rotulo="tc('itens.novo')"
        data-testid="item-novo"
        @acionar="abrir(null)"
      />
    </form>
    <p v-if="mensagem" role="status" data-testid="itens-mensagem">{{ mensagem }}</p>
    <MensagemErro v-if="erro" :erro="erro" />
    <MensagemErro v-if="apoio.isError.value" :erro="apoio.error.value" />
    <form v-if="aberto" class="formulario" novalidate data-testid="form-item" @submit.prevent="salvar">
      <h2>
        {{ editado ? `${editado.codigo} — ${tc(`itens.tipos.${editado.tipoItem}`)}` : tc('itens.novo') }}
      </h2>
      <CamposComerciais v-model="form" :campos="campos" :erros="erros" prefixo="item" />
      <div class="botoes">
        <SanteBotao :rotulo="tc('salvar')" tipo="submit" :desabilitado="ocupado" data-testid="item-salvar" />
        <SanteBotao :rotulo="tc('cancelar')" variante="texto" @acionar="aberto = false" />
      </div>
    </form>
    <MensagemErro v-if="q.isError.value" :erro="q.error.value" />
    <p v-else-if="!q.data.value" role="status">{{ tc('carregando') }}</p>
    <p v-else-if="q.data.value.itens.length === 0" data-testid="itens-vazio">{{ tc('itens.vazio') }}</p>
    <template v-else>
      <table data-testid="lista-itens">
        <thead>
          <tr>
            <th scope="col">{{ tc('codigo') }}</th>
            <th scope="col">{{ tc('itens.descricao') }}</th>
            <th scope="col">{{ tc('itens.tipo') }}</th>
            <th scope="col">{{ tc('itens.grupo') }}</th>
            <th scope="col">{{ tc('situacao') }}</th>
            <th v-if="podeEditar" scope="col">{{ tc('acoes') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="i in q.data.value.itens" :key="i.id">
            <td>{{ i.codigo }}</td>
            <th scope="row">{{ i.descricao }}</th>
            <td>{{ tc(`itens.tipos.${i.tipoItem}`) }}</td>
            <td>{{ i.grupo }}</td>
            <td>{{ tc(`itens.situacoes.${i.situacao}`) }}</td>
            <td v-if="podeEditar">
              <SanteBotao
                :rotulo="tc('editar')"
                variante="texto"
                :data-testid="`item-editar-${i.id}`"
                @acionar="abrir(i)"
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
        <span>{{ tc('pagina', { pagina: pagina + 1, total: paginas, n: q.data.value.total }) }}</span>
        <SanteBotao
          :rotulo="tc('proxima')"
          variante="texto"
          :desabilitado="pagina + 1 >= paginas"
          @acionar="pagina++"
        />
      </div>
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
  margin: var(--sgh-espaco-2) 0;
}
.campo {
  display: grid;
  gap: var(--sgh-espaco-1);
}
.formulario {
  margin: var(--sgh-espaco-3) 0;
}
</style>
