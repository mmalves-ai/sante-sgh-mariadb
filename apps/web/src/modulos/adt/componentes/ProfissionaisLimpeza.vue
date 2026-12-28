<script setup lang="ts">
// Quem faz a limpeza dos leitos, dentro de `/higienizacao/solicitacoes`, só para a supervisão
// (hotelaria.limpeza.liberar): incluir colaborador próprio ou de empresa terceirizada, ligar ao usuário do aplicativo da
// higienização, corrigir e inativar. Sem ninguém aqui a limpeza não pode ser assumida.
import { SanteBotao, SanteCampoTexto, SanteSelecao } from '@sgh/ui';
import { useQuery, useQueryClient } from '@tanstack/vue-query';
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { novaChave } from '../api-adt.js';
import {
  gravarProfissionalLimpeza,
  listarProfissionaisLimpeza,
  type ProfissionalLimpeza,
} from '../api-profissional-limpeza.js';
import ErroAdt from './ErroAdt.vue';

const { t } = useI18n();
const cliente = useQueryClient();
const lista = useQuery({
  queryKey: ['adt', 'hig', 'profissionais'],
  queryFn: () => listarProfissionaisLimpeza(),
});
const VAZIO = { vinculo: 'proprio', colaborador: '', empresa: '', nome: '', login: '', ativo: true };
const editando = ref<ProfissionalLimpeza | null>(null);
const f = ref({ ...VAZIO });
const erro = ref<unknown>(null);
const mensagem = ref<string | null>(null);
const ocupado = ref(false);
const opcoes = computed(() => ({
  vinculos: (['proprio', 'terceirizado'] as const).map((v) => ({
    valor: v as string,
    rotulo: t(`adt.hig.prof.vinculos.${v}`),
  })),
  colaboradores: [
    { valor: '', rotulo: t('adt.escolha') },
    ...(lista.data.value?.colaboradores ?? []).map((c) => ({ valor: String(c.codigo), rotulo: c.nome })),
  ],
  empresas: [
    { valor: '', rotulo: t('adt.escolha') },
    ...(lista.data.value?.empresas ?? []).map((c) => ({ valor: String(c.codigo), rotulo: c.nome })),
  ],
}));
const completo = computed(() =>
  f.value.vinculo === 'proprio'
    ? !!f.value.colaborador
    : !!f.value.empresa && f.value.nome.trim().length >= 3,
);
function abrir(p: ProfissionalLimpeza): void {
  editando.value = p;
  mensagem.value = null;
  f.value = {
    vinculo: p.vinculo,
    colaborador: p.colaborador === null ? '' : String(p.colaborador),
    empresa: p.empresa === null ? '' : String(p.empresa),
    nome: p.nome,
    login: p.login ?? '',
    ativo: p.ativo,
  };
}
function limpar(): void {
  editando.value = null;
  f.value = { ...VAZIO };
}
async function gravar(): Promise<void> {
  erro.value = null;
  mensagem.value = null;
  ocupado.value = true;
  try {
    const e = editando.value;
    const proprio = f.value.vinculo === 'proprio';
    await gravarProfissionalLimpeza(
      {
        ...(e ? { id: e.id, versao: e.versao } : {}),
        vinculo: proprio ? 'proprio' : 'terceirizado',
        colaborador: proprio ? Number(f.value.colaborador) : null,
        empresa: proprio ? null : Number(f.value.empresa),
        nome: proprio ? null : f.value.nome.trim(),
        login: f.value.login.trim() || null,
        ativo: f.value.ativo,
      },
      novaChave('prof-limpeza'),
    );
    mensagem.value = t('adt.hig.prof.gravado');
    limpar();
    await cliente.invalidateQueries({ queryKey: ['adt'] });
  } catch (x) {
    erro.value = x;
  } finally {
    ocupado.value = false;
  }
}
</script>

<template>
  <section class="painel" aria-labelledby="prof-limpeza" data-testid="profissionais-limpeza">
    <h2 id="prof-limpeza">{{ t('adt.hig.prof.titulo') }}</h2>
    <p class="secundario">{{ t('adt.hig.prof.texto') }}</p>
    <ErroAdt v-if="lista.isError.value" :erro="lista.error.value" />
    <template v-else-if="lista.data.value">
      <p v-if="lista.data.value.itens.length === 0">{{ t('adt.nenhum') }}</p>
      <ul v-else>
        <li v-for="p in lista.data.value.itens" :key="p.id" class="acoes">
          {{ p.nome }}
          <span class="secundario">
            {{ p.empresaNome ?? t(`adt.hig.prof.vinculos.${p.vinculo}`) }}
            <template v-if="p.login"> · {{ p.login }}</template>
            <template v-if="!p.ativo"> · {{ t('adt.hig.prof.inativo') }}</template>
          </span>
          <SanteBotao
            variante="texto"
            :rotulo="t('adt.hig.prof.alterar', { nome: p.nome })"
            @acionar="abrir(p)"
          />
        </li>
      </ul>
      <form @submit.prevent="gravar">
        <div class="filtros">
          <SanteSelecao
            v-model="f.vinculo"
            :rotulo="t('adt.hig.prof.vinculo')"
            :opcoes="opcoes.vinculos"
            data-testid="prof-vinculo"
          />
          <SanteSelecao
            v-if="f.vinculo === 'proprio'"
            v-model="f.colaborador"
            :rotulo="t('adt.hig.prof.colaborador')"
            :opcoes="opcoes.colaboradores"
            data-testid="prof-colaborador"
          />
          <template v-else>
            <SanteSelecao
              v-model="f.empresa"
              :rotulo="t('adt.hig.prof.empresa')"
              :opcoes="opcoes.empresas"
              data-testid="prof-empresa"
            />
            <SanteCampoTexto
              v-model="f.nome"
              :rotulo="t('adt.hig.prof.nome')"
              :max-bytes="150"
              obrigatorio
              data-testid="prof-nome"
            />
          </template>
          <SanteCampoTexto
            v-model="f.login"
            :rotulo="t('adt.hig.prof.login')"
            :max-bytes="60"
            data-testid="prof-login"
          />
          <label v-if="editando"
            ><input v-model="f.ativo" type="checkbox" /> {{ t('adt.hig.prof.ativo') }}</label
          >
        </div>
        <p class="acoes">
          <SanteBotao
            tipo="submit"
            :rotulo="editando ? t('adt.hig.prof.gravar') : t('adt.hig.prof.incluir')"
            :desabilitado="!completo || ocupado"
            data-testid="prof-gravar"
          />
          <SanteBotao
            v-if="editando"
            variante="secundario"
            :rotulo="t('adt.guias.cancelar')"
            @acionar="limpar"
          />
        </p>
      </form>
    </template>
    <p v-if="mensagem" role="status">{{ mensagem }}</p>
    <ErroAdt v-if="erro" :erro="erro" />
  </section>
</template>

<style src="../../agenda/componentes/estilo-agenda.css"></style>
