<script setup lang="ts">
// Manutenção dos modelos de laudo de imagem e de métodos gráficos (F3.5, 05-SADT linha 16). Numa tela só: a lista dos
// modelos do estabelecimento e dos pessoais de quem está na sessão (os pessoais de outro médico não aparecem), e o
// formulário ao lado. O alcance do modelo é o exame, o setor ou todos; os campos variáveis ({{campo}}) aparecem na
// hora, enquanto o texto é escrito. O modelo se desativa, nunca se apaga.
import { camposDoModelo } from '@sgh/dominio-sadt';
import { SanteAlerta, SanteBotao, SanteSelecao } from '@sgh/ui';
import { computed, reactive, ref } from 'vue';
import { RouterLink } from 'vue-router';
import {
  type CorpoModelo,
  lerModelosDeLaudo,
  type ModeloDeLaudo,
  type ModelosDeLaudo,
  salvarModeloDeLaudo,
} from '../api-laudo-redacao.js';
import { pode as podePermissao } from '../../../casca/sessao/pode.js';
import { codigoDaRecusa, novaChave } from '../api-sadt.js';
import ErroSadt from '../componentes/ErroSadt.vue';
import SoConsulta from '../componentes/SoConsulta.vue';

const M = {
  titulo: 'Modelos de laudo',
  texto:
    'Os modelos do estabelecimento e os seus modelos pessoais. Na redação do laudo, o seu modelo pessoal do exame é sugerido primeiro.',
  voltar: 'Voltar aos laudos',
  novo: 'Novo modelo',
  vazio: 'Ainda não há modelo de laudo.',
  colNome: 'Nome',
  colAlcance: 'Alcance',
  colTipo: 'Tipo',
  colDono: 'De quem',
  colSituacao: 'Situação',
  pessoalRotulo: 'Pessoal',
  doEstabelecimento: 'Do estabelecimento',
  ativo: 'Ativo',
  inativo: 'Inativo',
  editar: 'Editar',
  abrir: 'Abrir',
  todosExames: 'Todos os exames',
  todosSetores: 'Todos os setores',
  codigo: 'Código',
  nome: 'Nome',
  tipo: 'Tipo',
  exame: 'Exame',
  setor: 'Setor',
  atalho: 'Atalho (opcional)',
  pessoal: 'Modelo pessoal (só eu uso)',
  semProfissional: 'Sua conta não tem profissional ligado: o modelo pessoal não está disponível.',
  donoFixo: 'O dono do modelo não muda depois de criado.',
  textoModelo: 'Texto do modelo',
  dica: 'Use {{campo}} para o que muda a cada laudo: a sigla da medida, exame, peso, altura ou superficie_corporal.',
  campos: 'Campos variáveis: {c}',
  semCampos: 'Sem campos variáveis.',
  modeloAtivo: 'Ativo (aparece na redação do laudo)',
  salvar: 'Salvar modelo',
  salvo: 'Modelo gravado.',
  conflito:
    'Outra pessoa alterou este modelo depois que você o abriu, e a sua gravação não foi feita. A lista já foi atualizada e o que você digitou continua na ficha: copie o que quiser manter, clique em Editar no modelo e grave de novo.',
  faltaCodigo: 'Informe o código.',
  faltaNome: 'Informe o nome (ao menos 2 letras).',
  faltaTexto: 'Escreva o texto do modelo.',
  tipos: {
    texto: 'Texto completo',
    normal: 'Laudo normal',
    alterado: 'Laudo alterado',
    conclusao: 'Conclusão',
    frase: 'Frase pronta',
  } as Record<CorpoModelo['tipo'], string>,
};

const dados = ref<ModelosDeLaudo | null>(null);
const erro = ref<unknown>(null);
const mensagem = ref<string | null>(null);
const gravando = ref(false);
const conflito = ref(false);
// Quem só lê os laudos abre o modelo e lê o texto inteiro, com a ficha travada.
const podeGravar = computed(() => podePermissao('sadt.laudo.criar'));
const f = reactive({
  id: null as number | null,
  versao: null as number | null,
  codigo: '',
  nome: '',
  tipo: 'texto' as string,
  exame: '',
  setor: '',
  atalho: '',
  pessoal: false,
  texto: '',
  ativo: true,
});
const opTipos = (Object.keys(M.tipos) as CorpoModelo['tipo'][]).map((valor) => ({
  valor,
  rotulo: M.tipos[valor],
}));
const opExames = computed(() => [
  { valor: '', rotulo: M.todosExames },
  ...(dados.value?.exames ?? []).map((x) => ({ valor: String(x.id), rotulo: x.nome })),
]);
const opSetores = computed(() => [
  { valor: '', rotulo: M.todosSetores },
  ...(dados.value?.setores ?? []).map((x) => ({ valor: String(x.id), rotulo: x.nome })),
]);
// Validação na hora: o que falta aparece ao lado do botão e os campos variáveis saem do texto pela regra do domínio.
const campos = computed(() => camposDoModelo(f.texto));
const falta = computed(() =>
  f.codigo.trim().length === 0
    ? M.faltaCodigo
    : f.nome.trim().length < 2
      ? M.faltaNome
      : f.texto.trim().length === 0
        ? M.faltaTexto
        : null,
);
const alcance = (m: ModeloDeLaudo) => m.exameNome ?? m.setorNome ?? M.todosExames;

async function carregar(): Promise<void> {
  erro.value = null;
  try {
    dados.value = await lerModelosDeLaudo();
  } catch (x) {
    erro.value = x;
  }
}
function novo(): void {
  Object.assign(f, {
    id: null,
    versao: null,
    codigo: '',
    nome: '',
    tipo: 'texto',
    exame: '',
    setor: '',
    atalho: '',
    pessoal: false,
    texto: '',
    ativo: true,
  });
  conflito.value = false;
  mensagem.value = null;
}
function editar(m: ModeloDeLaudo): void {
  Object.assign(f, {
    id: m.id,
    versao: m.versao,
    codigo: m.codigo,
    nome: m.nome,
    tipo: m.tipo,
    exame: m.exame ? String(m.exame) : '',
    setor: m.setor ? String(m.setor) : '',
    atalho: m.atalho ?? '',
    pessoal: m.pessoal,
    texto: m.texto,
    ativo: m.ativo,
  });
  conflito.value = false;
  mensagem.value = null;
}
async function salvar(): Promise<void> {
  if (falta.value || !podeGravar.value) return;
  erro.value = null;
  conflito.value = false;
  mensagem.value = null;
  gravando.value = true;
  try {
    const r = await salvarModeloDeLaudo(
      {
        id: f.id,
        versao: f.versao,
        codigo: f.codigo.trim(),
        nome: f.nome.trim(),
        exame: f.exame ? Number(f.exame) : null,
        setor: f.setor ? Number(f.setor) : null,
        pessoal: f.pessoal,
        tipo: f.tipo as CorpoModelo['tipo'],
        atalho: f.atalho.trim() || null,
        texto: f.texto,
        ativo: f.ativo,
      },
      novaChave('laudo.modelo'),
    );
    f.id = r.id;
    mensagem.value = M.salvo;
    await carregar();
    f.versao = dados.value?.itens.find((m) => m.id === r.id)?.versao ?? null;
  } catch (x) {
    if (codigoDaRecusa(x) === 'conflito-versao') {
      // Sem reler a lista, o Editar devolveria a versão velha e o conflito se repetiria a cada tentativa.
      conflito.value = true;
      await carregar();
    } else erro.value = x;
  } finally {
    gravando.value = false;
  }
}
void carregar();
</script>

<template>
  <section class="modelos" data-testid="laudo-modelos">
    <h1>{{ M.titulo }}</h1>
    <SoConsulta permissao="sadt.laudo.criar" />
    <p>{{ M.texto }}</p>
    <div class="linha">
      <RouterLink :to="{ name: 'sadt.laudos' }" data-testid="modelos-voltar">{{ M.voltar }}</RouterLink>
      <SanteBotao
        v-if="podePermissao('sadt.laudo.criar')"
        :rotulo="M.novo"
        data-testid="modelo-novo"
        @acionar="novo"
      />
    </div>
    <ErroSadt v-if="erro" :erro="erro" />
    <div v-if="conflito" role="alert" data-testid="modelo-conflito">
      <SanteAlerta variante="alerta" :texto="M.conflito" />
    </div>
    <p v-if="mensagem" role="status" data-testid="modelo-mensagem">{{ mensagem }}</p>
    <div v-if="dados" class="colunas">
      <div class="lista">
        <p v-if="dados.itens.length === 0" data-testid="modelos-vazio">{{ M.vazio }}</p>
        <table v-else data-testid="modelos-lista">
          <thead>
            <tr>
              <th scope="col">{{ M.colNome }}</th>
              <th scope="col">{{ M.colAlcance }}</th>
              <th scope="col">{{ M.colTipo }}</th>
              <th scope="col">{{ M.colDono }}</th>
              <th scope="col">{{ M.colSituacao }}</th>
              <th scope="col">
                <span class="so-leitor">{{ podeGravar ? M.editar : M.abrir }}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="m in dados.itens" :key="m.id" :data-testid="`modelo-linha-${m.id}`">
              <td>{{ m.nome }}</td>
              <td>{{ alcance(m) }}</td>
              <td>{{ M.tipos[m.tipo as CorpoModelo['tipo']] ?? m.tipo }}</td>
              <td>{{ m.pessoal ? M.pessoalRotulo : M.doEstabelecimento }}</td>
              <td>{{ m.ativo ? M.ativo : M.inativo }}</td>
              <td>
                <SanteBotao
                  :rotulo="podeGravar ? M.editar : M.abrir"
                  :data-testid="`modelo-editar-${m.id}`"
                  @acionar="editar(m)"
                />
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <form
        v-if="podeGravar || f.id !== null"
        class="ficha"
        data-testid="modelo-ficha"
        @submit.prevent="salvar"
      >
        <div class="linha">
          <label
            >{{ M.codigo }}
            <input v-model="f.codigo" :readonly="!podeGravar" maxlength="30" data-testid="modelo-codigo"
          /></label>
          <label
            >{{ M.nome }}
            <input v-model="f.nome" :readonly="!podeGravar" maxlength="150" data-testid="modelo-nome"
          /></label>
        </div>
        <div class="linha">
          <SanteSelecao
            v-model="f.tipo"
            :rotulo="M.tipo"
            :opcoes="opTipos"
            :desabilitado="!podeGravar"
            data-testid="modelo-tipo"
          />
          <SanteSelecao
            v-model="f.exame"
            :rotulo="M.exame"
            :opcoes="opExames"
            :desabilitado="!podeGravar"
            data-testid="modelo-exame"
          />
          <SanteSelecao
            v-model="f.setor"
            :rotulo="M.setor"
            :opcoes="opSetores"
            :desabilitado="!podeGravar"
            data-testid="modelo-setor"
          />
          <label
            >{{ M.atalho }}
            <input v-model="f.atalho" :readonly="!podeGravar" maxlength="30" data-testid="modelo-atalho"
          /></label>
        </div>
        <label>
          <input
            v-model="f.pessoal"
            type="checkbox"
            :disabled="f.id !== null || !dados.temProfissional"
            data-testid="modelo-pessoal"
          />
          {{ M.pessoal }}
        </label>
        <small v-if="podeGravar && f.id !== null">{{ M.donoFixo }}</small>
        <small v-else-if="podeGravar && !dados.temProfissional">{{ M.semProfissional }}</small>
        <label
          >{{ M.textoModelo }}
          <textarea v-model="f.texto" :readonly="!podeGravar" rows="12" data-testid="modelo-texto" />
        </label>
        <small v-if="podeGravar">{{ M.dica }}</small>
        <p role="note" data-testid="modelo-campos">
          {{ campos.length ? M.campos.replace('{c}', campos.join(', ')) : M.semCampos }}
        </p>
        <label
          ><input v-model="f.ativo" :disabled="!podeGravar" type="checkbox" data-testid="modelo-ativo" />
          {{ M.modeloAtivo }}</label
        >
        <div class="linha">
          <SanteBotao
            v-if="podePermissao('sadt.laudo.criar')"
            :rotulo="M.salvar"
            tipo="submit"
            :desabilitado="gravando || falta !== null"
            data-testid="modelo-salvar"
          />
          <span v-if="podeGravar && falta" role="note" data-testid="modelo-falta">{{ falta }}</span>
        </div>
      </form>
    </div>
  </section>
</template>

<style scoped>
.modelos,
.ficha {
  display: grid;
  gap: 0.75rem;
}
.linha {
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem;
  align-items: end;
}
/* A lista e a ficha ficam lado a lado só quando cada uma cabe inteira: em duas metades estreitas a tabela dos modelos
   transbordava por baixo da ficha, que cobria o botão Editar de cada linha (axe target-size). A lista rola na própria
   caixa se ainda faltar largura, sem invadir a ficha. */
.colunas {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 36rem), 1fr));
  gap: 1rem;
  align-items: start;
}
.lista {
  overflow-x: auto;
}
.lista td:last-child {
  white-space: nowrap;
}
table {
  width: 100%;
  border-collapse: collapse;
}
th,
td {
  text-align: left;
  padding: 0.25rem 0.5rem;
}
textarea {
  width: 100%;
}
.so-leitor {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
}
/* Alvo mínimo de 24 px (WCAG 2.5.8, axe target-size): a caixa de marcação padrão tem 13 px, o campo de texto padrão
   cerca de 21 px e o link de voltar, a altura da linha do texto. */
.ficha input {
  min-block-size: 1.5rem;
}
input[type='checkbox'] {
  inline-size: 1.5rem;
  block-size: 1.5rem;
  vertical-align: middle;
}
.linha a {
  display: inline-flex;
  align-items: center;
  min-block-size: 1.5rem;
}
@media (max-width: 900px) {
  .colunas {
    grid-template-columns: 1fr;
  }
}
</style>

<style scoped src="../estilo-formulario.css"></style>
