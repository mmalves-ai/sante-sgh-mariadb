<script setup lang="ts">
// Eventos de repasse: o que se paga ou se desconta do médico. Toda regra e todo lançamento pede um evento.
import { SanteSelecao } from '@sgh/ui';
import { useQuery, useQueryClient } from '@tanstack/vue-query';
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { z } from 'zod';
import { enviar, ler } from '../../exames/api-exames.js';
import ErroFaturamento from '../../faturamento/componentes/ErroFaturamento.vue';
import { novaChave } from '../api-repasse.js';
import { usarRepasse } from '../usar-repasse.js';

const { t } = useI18n({
  useScope: 'local',
  messages: {
    'pt-BR': {
      titulo: 'Eventos de repasse',
      texto:
        'O que se paga ou se desconta do médico, como honorário, plantão ou taxa. Toda regra usa um evento.',
      nenhum: 'Nenhum evento cadastrado. Cadastre o primeiro para poder criar regras.',
      codigo: 'Código',
      nome: 'Nome',
      natureza: 'Tipo',
      situacao: 'Situação',
      acao: 'Ação',
      naturezas: { rendimento: 'Pagamento', desconto: 'Desconto', informativo: 'Informativo' },
      ativo: 'Ativo',
      inativo: 'Inativo',
      novo: 'Novo evento',
      alterar: 'Alterar',
      emUso: 'Evento em uso (ativo)',
      gravar: 'Gravar evento',
      desistir: 'Desistir',
    },
  },
});
const R = '/api/repasse/eventos';
const esquema = z.array(
  z.object({
    id: z.number(),
    versao: z.number(),
    codigo: z.string(),
    nome: z.string(),
    natureza: z.string(),
    ativo: z.boolean(),
  }),
);
const qc = useQueryClient();
const { tem } = usarRepasse();
const podeEditar = computed(() => tem('repasse.regra.propor'));
const eventos = useQuery({ queryKey: ['repasse', 'eventos'], queryFn: () => ler(R, esquema) });
const vazio = { id: 0, versao: 0, codigo: '', nome: '', natureza: 'rendimento', ativo: true };
const form = ref<typeof vazio | null>(null);
const erro = ref<unknown>(null);
const gravando = ref(false);
const naturezas = (['rendimento', 'desconto'] as const).map((v) => ({
  valor: v,
  rotulo: t(`naturezas.${v}`),
}));
function abrir(e: typeof vazio | null) {
  form.value = e ? { ...e } : null;
  erro.value = null;
}
async function gravar() {
  const f = form.value;
  if (!f) return;
  erro.value = null;
  gravando.value = true;
  try {
    const id = z.object({ id: z.number() });
    if (f.id)
      await enviar(
        `${R}/${f.id}`,
        { versao: f.versao, nome: f.nome, ativo: f.ativo },
        id,
        novaChave('alterar-evento'),
      );
    else
      await enviar(
        R,
        { codigo: f.codigo, nome: f.nome, natureza: f.natureza },
        id,
        novaChave('incluir-evento'),
      );
    form.value = null;
    await qc.invalidateQueries({ queryKey: ['repasse'] });
  } catch (e) {
    erro.value = e;
  } finally {
    gravando.value = false;
  }
}
</script>

<template>
  <section aria-labelledby="evr-titulo" data-testid="eventos-repasse">
    <h2 id="evr-titulo">{{ t('titulo') }}</h2>
    <p>{{ t('texto') }}</p>
    <ErroFaturamento v-if="eventos.error.value" :erro="eventos.error.value" />
    <table v-else-if="eventos.data.value?.length" class="tabela" data-testid="evr-lista">
      <thead>
        <tr>
          <th scope="col">{{ t('codigo') }}</th>
          <th scope="col">{{ t('nome') }}</th>
          <th scope="col">{{ t('natureza') }}</th>
          <th scope="col">{{ t('situacao') }}</th>
          <th v-if="podeEditar" scope="col">{{ t('acao') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="e in eventos.data.value" :key="e.id">
          <td>{{ e.codigo }}</td>
          <td>{{ e.nome }}</td>
          <td>{{ t(`naturezas.${e.natureza}`) }}</td>
          <td>{{ e.ativo ? t('ativo') : t('inativo') }}</td>
          <td v-if="podeEditar">
            <button type="button" :data-testid="`evr-alterar-${e.id}`" @click="abrir(e)">
              {{ t('alterar') }}
            </button>
          </td>
        </tr>
      </tbody>
    </table>
    <p v-else-if="eventos.data.value">{{ t('nenhum') }}</p>
    <button
      v-if="podeEditar && !form && eventos.data.value"
      type="button"
      data-testid="evr-novo"
      @click="abrir(vazio)"
    >
      {{ t('novo') }}
    </button>
    <form v-if="form" class="filtros" data-testid="evr-form" @submit.prevent="gravar">
      <template v-if="!form.id">
        <span class="campo">
          <label for="evr-codigo">{{ t('codigo') }}</label>
          <input id="evr-codigo" v-model="form.codigo" maxlength="30" required data-testid="evr-codigo" />
        </span>
        <span class="campo">
          <SanteSelecao
            v-model="form.natureza"
            :rotulo="t('natureza')"
            :opcoes="naturezas"
            data-testid="evr-natureza"
          />
        </span>
      </template>
      <span class="campo">
        <label for="evr-nome">{{ t('nome') }}</label>
        <input
          id="evr-nome"
          v-model="form.nome"
          minlength="3"
          maxlength="150"
          required
          data-testid="evr-nome"
        />
      </span>
      <label v-if="form.id"
        ><input v-model="form.ativo" type="checkbox" data-testid="evr-ativo" /> {{ t('emUso') }}</label
      >
      <button type="submit" :disabled="gravando" data-testid="evr-gravar">{{ t('gravar') }}</button>
      <button type="button" data-testid="evr-desistir" @click="abrir(null)">{{ t('desistir') }}</button>
    </form>
    <ErroFaturamento v-if="erro" :erro="erro" />
  </section>
</template>
