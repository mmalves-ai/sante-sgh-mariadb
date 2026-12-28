<script setup lang="ts">
// Caixas do balcão e quem recebe em cada um. Sem isto, ninguém abre o caixa: a abertura procura o caixa da pessoa.
import { SanteSelecao } from '@sgh/ui';
import { useQuery, useQueryClient } from '@tanstack/vue-query';
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { type CaixaDoCadastro, gravarCaixa, lerCadastroCaixas } from '../api-caixas.js';
import { novaChave } from '../api-faturamento.js';
import ErroFaturamento from './ErroFaturamento.vue';
import MensagemFaturamento from './MensagemFaturamento.vue';

const { t } = useI18n({
  useScope: 'local',
  messages: {
    'pt-BR': {
      titulo: 'Caixas e operadores',
      texto:
        'Cadastre os caixas do balcão e quem pode receber em cada um. Só o operador do caixa consegue abri-lo.',
      nenhum: 'Nenhum caixa cadastrado.',
      codigo: 'Código',
      descricao: 'Descrição',
      operadores: 'Operadores',
      semOperador: 'Sem operador',
      situacao: 'Situação',
      ativo: 'Ativo',
      inativo: 'Inativo',
      acao: 'Ação',
      novo: 'Novo caixa',
      alterar: 'Alterar',
      incluirPessoa: 'Incluir operador',
      tirar: 'Tirar {nome}',
      emUso: 'Caixa em uso (ativo)',
      gravar: 'Gravar caixa',
      desistir: 'Desistir',
      gravado: 'Caixa {codigo} gravado.',
    },
  },
});
const qc = useQueryClient();
const cadastro = useQuery({ queryKey: ['faturamento', 'cadastro-caixas'], queryFn: lerCadastroCaixas });
type Forma = {
  id: number | null;
  versao: number | null;
  codigo: string;
  descricao: string;
  ativo: boolean;
  operadores: { id: number; nome: string }[];
};
const form = ref<Forma | null>(null);
const escolhido = ref<number | null>(null);
const erro = ref<unknown>(null);
const mensagem = ref<string | null>(null);
const gravando = ref(false);
const opcoesPessoa = computed(() =>
  (cadastro.data.value?.pessoas ?? [])
    .filter((p) => !form.value?.operadores.some((o) => o.id === p.id))
    .map((p) => ({ valor: p.id, rotulo: p.nome })),
);
function abrir(c: CaixaDoCadastro | null) {
  form.value = c
    ? { ...c, operadores: [...c.operadores] }
    : { id: null, versao: null, codigo: '', descricao: '', ativo: true, operadores: [] };
  escolhido.value = null;
  erro.value = null;
  mensagem.value = null;
}
function incluir(valor: unknown) {
  const p = cadastro.data.value?.pessoas.find((x) => x.id === Number(valor));
  if (p) form.value?.operadores.push(p);
  escolhido.value = null;
}
async function gravar() {
  const f = form.value;
  if (!f) return;
  erro.value = null;
  gravando.value = true;
  try {
    await gravarCaixa({ ...f, operadores: f.operadores.map((o) => o.id) }, novaChave('gravar-caixa'));
    mensagem.value = t('gravado', { codigo: f.codigo });
    form.value = null;
    await qc.invalidateQueries({ queryKey: ['faturamento'] });
  } catch (e) {
    erro.value = e;
  } finally {
    gravando.value = false;
  }
}
</script>

<template>
  <section aria-labelledby="cxc-titulo" data-testid="cadastro-caixas">
    <h2 id="cxc-titulo">{{ t('titulo') }}</h2>
    <p>{{ t('texto') }}</p>
    <ErroFaturamento v-if="cadastro.error.value" :erro="cadastro.error.value" />
    <MensagemFaturamento :texto="mensagem" testid="cxc-mensagem" />
    <table v-if="cadastro.data.value?.caixas.length" class="tabela" data-testid="cxc-lista">
      <thead>
        <tr>
          <th scope="col">{{ t('codigo') }}</th>
          <th scope="col">{{ t('descricao') }}</th>
          <th scope="col">{{ t('operadores') }}</th>
          <th scope="col">{{ t('situacao') }}</th>
          <th scope="col">{{ t('acao') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="c in cadastro.data.value.caixas" :key="c.id">
          <td>{{ c.codigo }}</td>
          <td>{{ c.descricao }}</td>
          <td>{{ c.operadores.map((o) => o.nome).join(', ') || t('semOperador') }}</td>
          <td>{{ c.ativo ? t('ativo') : t('inativo') }}</td>
          <td>
            <button type="button" :data-testid="`cxc-alterar-${c.id}`" @click="abrir(c)">
              {{ t('alterar') }}
            </button>
          </td>
        </tr>
      </tbody>
    </table>
    <p v-else-if="cadastro.data.value">{{ t('nenhum') }}</p>
    <button v-if="!form && cadastro.data.value" type="button" data-testid="cxc-novo" @click="abrir(null)">
      {{ t('novo') }}
    </button>
    <form v-if="form" class="filtros" data-testid="cxc-form" @submit.prevent="gravar">
      <span class="campo">
        <label for="cxc-codigo">{{ t('codigo') }}</label>
        <input id="cxc-codigo" v-model="form.codigo" maxlength="30" required data-testid="cxc-codigo" />
      </span>
      <span class="campo">
        <label for="cxc-descricao">{{ t('descricao') }}</label>
        <input
          id="cxc-descricao"
          v-model="form.descricao"
          minlength="3"
          maxlength="150"
          required
          data-testid="cxc-descricao"
        />
      </span>
      <span class="campo">
        <SanteSelecao
          :model-value="escolhido"
          :rotulo="t('incluirPessoa')"
          :opcoes="opcoesPessoa"
          data-testid="cxc-pessoa"
          @update:model-value="incluir"
        />
      </span>
      <ul v-if="form.operadores.length" data-testid="cxc-operadores">
        <li v-for="o in form.operadores" :key="o.id">
          {{ o.nome }}
          <button type="button" @click="form.operadores = form.operadores.filter((x) => x.id !== o.id)">
            {{ t('tirar', { nome: o.nome }) }}
          </button>
        </li>
      </ul>
      <label><input v-model="form.ativo" type="checkbox" data-testid="cxc-ativo" /> {{ t('emUso') }}</label>
      <button type="submit" :disabled="gravando" data-testid="cxc-gravar">{{ t('gravar') }}</button>
      <button type="button" data-testid="cxc-desistir" @click="form = null">{{ t('desistir') }}</button>
    </form>
    <ErroFaturamento v-if="erro" :erro="erro" />
  </section>
</template>
