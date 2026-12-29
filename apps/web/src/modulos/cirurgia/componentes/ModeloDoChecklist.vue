<script setup lang="ts">
// Modelo do checklist de cirurgia segura, dentro de `/bloco/checklist`: os itens de cada momento, incluir, corrigir,
// tirar e mudar a ordem. Gravar cria uma versão nova; o checklist já aberto segue com a versão dele. Só aparece para
// quem edita os cadastros do centro cirúrgico (cirurgia.sala.editar).
import { SanteBotao, SanteCampoTexto, SanteSelecao } from '@sgh/ui';
import { useQuery, useQueryClient } from '@tanstack/vue-query';
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { novaChave } from '../api-cirurgia.js';
import {
  gravarModeloChecklist,
  type ItemModelo,
  lerModeloChecklist,
  MOMENTOS,
  TIPOS,
} from '../api-modelo-checklist.js';
import ErroCirurgia from './ErroCirurgia.vue';

interface Linha extends Omit<ItemModelo, 'atencaoSe'> {
  readonly chave: number;
  atencaoSe: string;
}
const { t } = useI18n();
const cliente = useQueryClient();
const modelo = useQuery({
  queryKey: ['cirurgia', 'modelo-checklist'],
  queryFn: () => lerModeloChecklist(),
  // Reler sozinho apagaria o que está sendo escrito.
  refetchOnWindowFocus: false,
});
const linhas = ref<Linha[]>([]);
let proxima = 0;
const erro = ref<unknown>(null);
const mensagem = ref<string | null>(null);
const ocupado = ref(false);
function carregar(): void {
  linhas.value = (modelo.data.value?.itens ?? []).map((i) => ({
    ...i,
    atencaoSe: i.atencaoSe ?? '',
    chave: ++proxima,
  }));
}
watch(() => modelo.data.value, carregar, { immediate: true });
const tipos = computed(() =>
  TIPOS.map((x) => ({ valor: x as string, rotulo: t(`cirurgia.modeloChecklist.tipos.${x}`) })),
);
const atencoes = computed(() =>
  (['', 'sim', 'nao'] as const).map((x) => ({
    valor: x as string,
    rotulo: t(`cirurgia.modeloChecklist.atencao.${x || 'nenhuma'}`),
  })),
);
const doMomento = (m: string) => linhas.value.filter((l) => l.momento === m);
const completo = computed(
  () =>
    MOMENTOS.every((m) => doMomento(m).length >= 1 && doMomento(m).length <= 20) &&
    linhas.value.every((l) => l.rotulo.trim().length >= 3),
);
function incluir(momento: ItemModelo['momento']): void {
  linhas.value.push({
    codigo: null,
    momento,
    rotulo: '',
    tipo: 'confirmacao',
    atencaoSe: '',
    chave: ++proxima,
  });
}
function subir(l: Linha): void {
  const irmaos = doMomento(l.momento);
  const antes = irmaos[irmaos.indexOf(l) - 1];
  if (!antes) return;
  const a = linhas.value.indexOf(antes);
  const b = linhas.value.indexOf(l);
  linhas.value.splice(b, 1);
  linhas.value.splice(a, 0, l);
}
const data = (d: string) => d.split('-').reverse().join('/');
async function gravar(): Promise<void> {
  erro.value = null;
  mensagem.value = null;
  ocupado.value = true;
  try {
    const r = await gravarModeloChecklist(
      {
        versaoLida: modelo.data.value?.versao ?? 0,
        itens: MOMENTOS.flatMap((m) =>
          doMomento(m).map((l) => ({
            codigo: l.codigo,
            momento: l.momento,
            rotulo: l.rotulo.trim(),
            tipo: l.tipo,
            atencaoSe: l.atencaoSe === 'sim' || l.atencaoSe === 'nao' ? l.atencaoSe : null,
          })),
        ),
      },
      novaChave('modelo-checklist'),
    );
    mensagem.value = t('cirurgia.modeloChecklist.gravado', { n: r.versao });
    await cliente.invalidateQueries({ queryKey: ['cirurgia', 'modelo-checklist'] });
  } catch (x) {
    erro.value = x;
  } finally {
    ocupado.value = false;
  }
}
</script>

<template>
  <section class="painel" aria-labelledby="modelo-chk" data-testid="modelo-checklist">
    <h2 id="modelo-chk">{{ t('cirurgia.modeloChecklist.titulo') }}</h2>
    <ErroCirurgia v-if="modelo.isError.value" :erro="modelo.error.value" />
    <p v-else-if="!modelo.data.value" role="status">{{ t('cirurgia.carregando') }}</p>
    <template v-else>
      <p>
        {{
          modelo.data.value.versao
            ? t('cirurgia.modeloChecklist.versao', { n: modelo.data.value.versao })
            : t('cirurgia.modeloChecklist.fabrica')
        }}
        {{ t('cirurgia.modeloChecklist.texto') }}
      </p>
      <form @submit.prevent="gravar">
        <fieldset v-for="m in MOMENTOS" :key="m" :data-testid="`modelo-${m}`">
          <legend>{{ t(`cirurgia.modeloChecklist.momentos.${m}`) }}</legend>
          <div v-for="(l, k) in doMomento(m)" :key="l.chave" class="filtros" data-testid="modelo-item">
            <SanteCampoTexto
              v-model="l.rotulo"
              class="texto-item"
              :rotulo="t('cirurgia.modeloChecklist.item', { n: k + 1 })"
              :max-bytes="300"
              obrigatorio
            />
            <SanteSelecao v-model="l.tipo" :rotulo="t('cirurgia.modeloChecklist.tipo')" :opcoes="tipos" />
            <SanteSelecao
              v-model="l.atencaoSe"
              :rotulo="t('cirurgia.modeloChecklist.atencaoSe')"
              :opcoes="atencoes"
            />
            <span class="acoes">
              <SanteBotao
                variante="texto"
                :rotulo="t('cirurgia.modeloChecklist.subir')"
                :aria-label="t('cirurgia.modeloChecklist.subirDe', { item: l.rotulo || k + 1 })"
                :desabilitado="k === 0"
                @acionar="subir(l)"
              />
              <SanteBotao
                variante="texto"
                :rotulo="t('cirurgia.modeloChecklist.tirar')"
                :aria-label="t('cirurgia.modeloChecklist.tirarDe', { item: l.rotulo || k + 1 })"
                @acionar="linhas = linhas.filter((x) => x.chave !== l.chave)"
              />
            </span>
          </div>
          <SanteBotao
            variante="secundario"
            :rotulo="t('cirurgia.modeloChecklist.incluir')"
            :desabilitado="doMomento(m).length >= 20"
            :data-testid="`modelo-incluir-${m}`"
            @acionar="incluir(m)"
          />
        </fieldset>
        <p class="acoes">
          <SanteBotao
            tipo="submit"
            :rotulo="t('cirurgia.modeloChecklist.gravar')"
            :desabilitado="!completo || ocupado"
            data-testid="modelo-gravar"
          />
          <SanteBotao
            variante="secundario"
            :rotulo="t('cirurgia.modeloChecklist.desfazer')"
            :desabilitado="ocupado"
            @acionar="carregar"
          />
        </p>
      </form>
      <ul v-if="modelo.data.value.versoes.length">
        <li v-for="v in modelo.data.value.versoes" :key="v.numero" class="secundario">
          {{
            t(v.vigente ? 'cirurgia.modeloChecklist.vigente' : 'cirurgia.modeloChecklist.encerrada', {
              n: v.numero,
              inicio: data(v.inicio),
              fim: v.fim ? data(v.fim) : '',
              itens: v.itens,
            })
          }}
        </li>
      </ul>
    </template>
    <p v-if="mensagem" role="status">{{ mensagem }}</p>
    <ErroCirurgia v-if="erro" :erro="erro" />
  </section>
</template>

<style src="../../agenda/componentes/estilo-agenda.css"></style>

<style scoped>
.texto-item {
  flex: 1 1 20rem;
}

fieldset {
  min-width: 0;
}
</style>
