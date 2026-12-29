<script setup lang="ts">
// Cadastro das salas cirúrgicas, dentro de `/cirurgia/salas`: incluir a sala (também a primeira do hospital), corrigir,
// interditar, inativar e reativar. Só aparece para quem edita salas (cirurgia.sala.editar).
import { SanteBotao, SanteCampoTexto, SanteSelecao } from '@sgh/ui';
import { useQuery, useQueryClient } from '@tanstack/vue-query';
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { novaChave } from '../api-cirurgia.js';
import { gravarSala, lerCadastroSalas, type SalaCadastro } from '../api-sala-cirurgica.js';
import ErroCirurgia from './ErroCirurgia.vue';

const { t } = useI18n();
const cliente = useQueryClient();
const cadastro = useQuery({ queryKey: ['cirurgia', 'salas', 'cadastro'], queryFn: () => lerCadastroSalas() });
const VAZIA = {
  codigo: '',
  nome: '',
  nomeCurto: '',
  unidade: '',
  centroCusto: '',
  setor: '',
  preparo: '0',
  situacao: 'ativa',
};
const editando = ref<SalaCadastro | null>(null);
const f = ref({ ...VAZIA });
const erro = ref<unknown>(null);
const mensagem = ref<string | null>(null);
const ocupado = ref(false);
const vazio = computed(() => ({ valor: '', rotulo: t('cirurgia.salas.cad.escolha') }));
/** Os ativos e, na sala aberta, o que ela já tem mesmo inativo (para alterar o resto sem trocar). */
const escolhas = (
  lista: readonly { id: number; nome: string; ativo: boolean }[] | undefined,
  atual: number | null | undefined,
) => [
  vazio.value,
  ...(lista ?? [])
    .filter((x) => x.ativo || x.id === atual)
    .map((x) => ({
      valor: String(x.id),
      rotulo: x.ativo ? x.nome : t('cirurgia.salas.cad.inativo', { nome: x.nome }),
    })),
];
const opcoes = computed(() => ({
  unidades: [
    vazio.value,
    ...(cadastro.data.value?.unidades ?? []).map((u) => ({ valor: String(u.id), rotulo: u.nome })),
  ],
  centros: escolhas(cadastro.data.value?.centrosCusto, editando.value?.centroCusto),
  setores: escolhas(cadastro.data.value?.setores, editando.value?.setor),
  situacoes: (['ativa', 'interditada', 'inativa'] as const).map((s) => ({
    valor: s as string,
    rotulo: t(`cirurgia.salas.cad.situacoes.${s}`),
  })),
}));
const completo = computed(
  () =>
    !!f.value.codigo.trim() &&
    !!f.value.nome.trim() &&
    !!f.value.unidade &&
    /^\d{1,3}$/.test(String(f.value.preparo)),
);
function abrir(s: SalaCadastro): void {
  editando.value = s;
  mensagem.value = null;
  f.value = {
    codigo: s.codigo,
    nome: s.nome,
    nomeCurto: s.nomeCurto ?? '',
    unidade: s.unidade === null ? '' : String(s.unidade),
    centroCusto: s.centroCusto === null ? '' : String(s.centroCusto),
    setor: s.setor === null ? '' : String(s.setor),
    preparo: String(s.preparoMinutos),
    situacao: s.situacao,
  };
}
function limpar(): void {
  editando.value = null;
  f.value = { ...VAZIA };
}
async function gravar(): Promise<void> {
  erro.value = null;
  mensagem.value = null;
  ocupado.value = true;
  try {
    const e = editando.value;
    await gravarSala(
      {
        ...(e ? { id: e.id, versao: e.versao } : {}),
        codigo: f.value.codigo.trim(),
        nome: f.value.nome.trim(),
        nomeCurto: f.value.nomeCurto.trim() || null,
        unidade: Number(f.value.unidade),
        centroCusto: f.value.centroCusto ? Number(f.value.centroCusto) : null,
        setor: f.value.setor ? Number(f.value.setor) : null,
        preparoMinutos: Number(f.value.preparo),
        situacao: f.value.situacao as SalaCadastro['situacao'],
      },
      novaChave('sala'),
    );
    mensagem.value = t('cirurgia.salas.cad.gravada');
    limpar();
    await cliente.invalidateQueries({ queryKey: ['cirurgia'] });
  } catch (x) {
    erro.value = x;
  } finally {
    ocupado.value = false;
  }
}
</script>

<template>
  <section class="painel" aria-labelledby="cad-salas" data-testid="cadastro-salas">
    <h2 id="cad-salas">{{ t('cirurgia.salas.cadastro') }}</h2>
    <ErroCirurgia v-if="cadastro.isError.value" :erro="cadastro.error.value" />
    <template v-else-if="cadastro.data.value">
      <p v-if="cadastro.data.value.unidades.length === 0" class="secundario">
        {{ t('cirurgia.salas.cad.semUnidade') }}
      </p>
      <ul v-if="cadastro.data.value.salas.length">
        <li v-for="s in cadastro.data.value.salas" :key="s.id" class="acoes">
          {{ s.codigo }} · {{ s.nome }}
          <span class="secundario">
            {{ s.unidadeNome }} · {{ t(`cirurgia.salas.cad.situacoes.${s.situacao}`) }}
          </span>
          <SanteBotao
            variante="texto"
            :rotulo="t('cirurgia.salas.cad.alterar', { sala: s.nome })"
            :data-testid="`cad-sala-${s.id}`"
            @acionar="abrir(s)"
          />
        </li>
      </ul>
      <form @submit.prevent="gravar">
        <div class="filtros">
          <SanteCampoTexto
            v-model="f.codigo"
            :rotulo="t('cirurgia.salas.cad.codigo')"
            :max-bytes="30"
            obrigatorio
            data-testid="cad-sala-codigo"
          />
          <SanteCampoTexto
            v-model="f.nome"
            :rotulo="t('cirurgia.salas.cad.nome')"
            :max-bytes="150"
            obrigatorio
            data-testid="cad-sala-nome"
          />
          <SanteCampoTexto
            v-model="f.nomeCurto"
            :rotulo="t('cirurgia.salas.cad.nomeCurto')"
            :max-bytes="20"
          />
          <SanteSelecao
            v-model="f.unidade"
            :rotulo="t('cirurgia.salas.cad.unidade')"
            :opcoes="opcoes.unidades"
            data-testid="cad-sala-unidade"
          />
          <SanteSelecao
            v-model="f.centroCusto"
            :rotulo="t('cirurgia.salas.centroCusto')"
            :opcoes="opcoes.centros"
          />
          <SanteSelecao
            v-model="f.setor"
            :rotulo="t('cirurgia.salas.cad.setor')"
            :opcoes="opcoes.setores"
            data-testid="cad-sala-setor"
          />
          <div class="campo">
            <label for="cad-sala-preparo">{{ t('cirurgia.salas.cad.preparo') }}</label>
            <input id="cad-sala-preparo" v-model="f.preparo" type="number" min="0" max="600" />
          </div>
          <SanteSelecao
            v-model="f.situacao"
            :rotulo="t('cirurgia.salas.cad.situacao')"
            :opcoes="opcoes.situacoes"
          />
        </div>
        <p class="acoes">
          <SanteBotao
            tipo="submit"
            :rotulo="editando ? t('cirurgia.salas.cad.gravar') : t('cirurgia.salas.cad.incluir')"
            :desabilitado="!completo || ocupado"
            data-testid="cad-sala-gravar"
          />
          <SanteBotao
            v-if="editando"
            variante="secundario"
            :rotulo="t('cirurgia.salas.cad.cancelar')"
            @acionar="limpar"
          />
        </p>
      </form>
    </template>
    <p v-if="mensagem" role="status">{{ mensagem }}</p>
    <ErroCirurgia v-if="erro" :erro="erro" />
  </section>
</template>

<style src="../../agenda/componentes/estilo-agenda.css"></style>
