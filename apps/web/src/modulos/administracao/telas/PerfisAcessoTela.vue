<script setup lang="ts">
// Perfis de acesso: a lista, e num formulário só o nome, a descrição e as ações do perfil (por módulo, com filtro). O
// perfil é o que a ficha do usuário chama de grupo. Só se incluem as ações que quem edita tem; as outras aparecem
// travadas. Gravar pede a senha de novo e, na alteração, o motivo. As regras são conferidas no servidor.
import { useQuery, useQueryClient } from '@tanstack/vue-query';
import {
  SanteAlerta,
  SanteBotao,
  SanteCampoTexto,
  SanteDialogoGravacao,
  SanteSelecao,
  type PedidoGravacao,
} from '@sgh/ui';
import { computed, nextTick, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import MensagemErro from '../../../casca/MensagemErro.vue';
import {
  alterarPerfilAcesso,
  criarPerfilAcesso,
  lerAcoesDoModulo,
  lerPerfilAcesso,
  lerPerfisAcesso,
  type PerfilAcesso,
  situacaoPerfilAcesso,
} from '../api-perfis-acesso.js';
import { codigoSugerido, mudancas, nomeDoModulo, soConsulta } from '../perfis-acesso-tela.js';

const { t } = useI18n({
  useScope: 'local',
  messages: {
    'pt-BR': {
      titulo: 'Perfis de acesso',
      texto:
        'O perfil reúne as ações que um grupo de pessoas pode fazer, como a recepção ou a enfermagem. Escolha o perfil de cada pessoa na ficha do usuário, no campo Grupo.',
      usuarios: 'Usuários',
      novo: 'Novo perfil',
      vazio: 'Nenhum perfil cadastrado.',
      carregando: 'Carregando…',
      legenda: 'Perfis de acesso deste estabelecimento',
      nome: 'Nome',
      codigo: 'Código',
      situacao: 'Situação',
      ativo: 'Ativo',
      inativo: 'Inativo',
      pessoas: 'Pessoas',
      acoes: 'Ações',
      todas: 'Todas',
      deTodos: 'Todos os estabelecimentos',
      alterar: 'Alterar',
      copiar: 'Copiar',
      inativar: 'Inativar',
      reativar: 'Reativar',
      opcoes: 'O que fazer',
      doPerfil: '{acao} {nome}',
      tituloNovo: 'Novo perfil',
      tituloAlterar: 'Alterar o perfil {nome}',
      descricao: 'Descrição (opcional)',
      codigoAjuda: 'O código aparece na ficha do usuário e não muda depois.',
      valeTodos: 'Vale para todos os estabelecimentos',
      escolha: 'Ações do perfil',
      modulo: 'Módulo',
      escolhaModulo: 'Escolha o módulo',
      filtro: 'Filtrar as ações pelo texto',
      marcarConsulta: 'Marcar as de consulta',
      marcarTodas: 'Marcar todas',
      desmarcar: 'Desmarcar todas',
      naoTem: 'você não tem esta ação',
      semAcao: 'Nenhuma ação com este texto.',
      resumo: '{total} ações no perfil; {incluir} a incluir e {retirar} a retirar.',
      administracao: 'O perfil de administração já concede todas as ações: só o nome e a descrição mudam.',
      copiaParcial: '{n} ações do perfil original ficaram de fora da cópia, porque você não as tem.',
      gravar: 'Gravar',
      cancelar: 'Cancelar',
      dialogoCriar: 'Criar o perfil {nome}',
      dialogoAlterar: 'Alterar o perfil {nome}',
      dialogoAlterarTexto: 'A mudança vale para as {n} pessoas que usam este perfil.',
      dialogoInativar: 'Inativar o perfil {nome}',
      dialogoInativarTexto: 'O perfil deixa de ser oferecido. Ele pode ser reativado depois.',
      dialogoReativar: 'Reativar o perfil {nome}',
      motivo: 'Motivo',
      criado: 'Perfil {nome} criado.',
      alterado: 'Perfil {nome} alterado.',
      inativado: 'Perfil {nome} inativado.',
      reativado: 'Perfil {nome} reativado.',
    },
  },
});

const cliente = useQueryClient();
const CHAVE = ['adm', 'perfis-acesso'];
const painel = useQuery({ queryKey: CHAVE, queryFn: lerPerfisAcesso });
const perfis = computed(() => painel.data.value?.perfis ?? []);

interface Edicao {
  readonly id: number | null;
  readonly versao: number;
  readonly administracao: boolean;
  readonly usuarios: number;
  readonly antes: ReadonlySet<string>;
  readonly nomeAntes: string;
  readonly descricaoAntes: string;
}
const edicao = ref<Edicao | null>(null);
const nome = ref('');
const codigo = ref('');
const codigoDigitado = ref(false);
const descricao = ref('');
const deTodos = ref(false);
const marcadas = ref<ReadonlySet<string>>(new Set());
const modulo = ref('');
const filtro = ref('');
const erro = ref<unknown>(null);
const aviso = ref('');
const copiaParcial = ref(0);
const abrindo = ref(false);
const dialogo = ref(false);
const pedido = ref<PedidoGravacao | null>(null);
let ok = '';
let fechaFormulario = false;
const tituloForm = ref<HTMLElement | null>(null);

const nomeModelo = computed({
  get: () => nome.value,
  set: (v: string) => {
    nome.value = v;
    if (edicao.value?.id === null && !codigoDigitado.value) codigo.value = codigoSugerido(v);
  },
});
const codigoModelo = computed({
  get: () => codigo.value,
  set: (v: string) => {
    codigo.value = v;
    codigoDigitado.value = v.trim() !== '';
  },
});

const acoes = useQuery({
  queryKey: computed(() => [...CHAVE, 'acoes', modulo.value]),
  queryFn: () => lerAcoesDoModulo(modulo.value),
  enabled: computed(() => modulo.value !== ''),
});
const semAcento = (x: string) =>
  x
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
const visiveis = computed(() => {
  const f = semAcento(filtro.value.trim());
  const todas = modulo.value === '' ? [] : (acoes.data.value ?? []);
  return f ? todas.filter((a) => semAcento(a.descricao).includes(f)) : todas;
});
const opcoesModulo = computed(() => [
  { valor: '', rotulo: t('escolhaModulo') },
  ...(painel.data.value?.modulos ?? [])
    .map((m) => {
      const n = [...marcadas.value].filter((a) => a.startsWith(`${m.modulo}.`)).length;
      return { valor: m.modulo, rotulo: `${nomeDoModulo(m.modulo)} (${n} de ${m.total})` };
    })
    .sort((a, b) => a.rotulo.localeCompare(b.rotulo, 'pt-BR')),
]);
const muda = computed(() => mudancas(edicao.value?.antes ?? new Set(), marcadas.value));
const pronto = computed(() => {
  const e = edicao.value;
  if (!e || nome.value.trim().length < 3) return false;
  if (e.id === null) return codigo.value.trim().length >= 2;
  return (
    muda.value.incluir.length + muda.value.retirar.length > 0 ||
    nome.value.trim() !== e.nomeAntes ||
    descricao.value.trim() !== e.descricaoAntes
  );
});

function limpar(): void {
  erro.value = null;
  aviso.value = '';
  copiaParcial.value = 0;
}
function preencher(e: Edicao, acoesMarcadas: ReadonlySet<string>): void {
  edicao.value = e;
  marcadas.value = acoesMarcadas;
  nome.value = e.nomeAntes;
  descricao.value = e.descricaoAntes;
  codigo.value = '';
  codigoDigitado.value = false;
  deTodos.value = false;
  modulo.value = '';
  filtro.value = '';
  void nextTick(() => tituloForm.value?.focus());
}
const NOVO: Edicao = {
  id: null,
  versao: 0,
  administracao: false,
  usuarios: 0,
  antes: new Set(),
  nomeAntes: '',
  descricaoAntes: '',
};
function novo(): void {
  limpar();
  preencher(NOVO, new Set());
}
async function abrir(p: PerfilAcesso, copia: boolean): Promise<void> {
  limpar();
  abrindo.value = true;
  try {
    const d = await lerPerfilAcesso(p.id);
    if (copia) {
      const fora = new Set(d.foraDoAlcance);
      preencher(NOVO, new Set(d.acoes.filter((a) => !fora.has(a))));
      copiaParcial.value = fora.size;
    } else
      preencher(
        {
          id: d.id,
          versao: d.versao,
          administracao: d.administracao,
          usuarios: d.usuarios,
          antes: new Set(d.acoes),
          nomeAntes: d.nome,
          descricaoAntes: d.descricao ?? '',
        },
        new Set(d.acoes),
      );
  } catch (e) {
    erro.value = e;
  } finally {
    abrindo.value = false;
  }
}
function marcar(codigos: readonly string[], sim: boolean): void {
  const s = new Set(marcadas.value);
  for (const c of codigos) {
    if (sim) s.add(c);
    else s.delete(c);
  }
  marcadas.value = s;
}
/** A ação que falta a quem edita não entra; a que já está no perfil pode sair. */
const travada = (a: { codigo: string; tenho: boolean }) =>
  !a.tenho && !marcadas.value.has(a.codigo) && !edicao.value?.antes.has(a.codigo);
const incluiveis = (consulta: boolean) =>
  visiveis.value.filter((a) => !travada(a) && (!consulta || soConsulta(a.codigo))).map((a) => a.codigo);

function pedir(p: PedidoGravacao, mensagem: string, fecha: boolean): void {
  erro.value = null;
  aviso.value = '';
  ok = mensagem;
  fechaFormulario = fecha;
  pedido.value = p;
  dialogo.value = true;
}
function gravar(): void {
  const e = edicao.value;
  if (!e || !pronto.value) return;
  const dados = { nome: nome.value.trim(), descricao: descricao.value.trim() || null };
  const id = e.id;
  if (id === null)
    pedir(
      {
        titulo: t('dialogoCriar', { nome: dados.nome }),
        senha: true,
        confirmar: t('gravar'),
        gravar: ({ senha }) =>
          criarPerfilAcesso({
            ...dados,
            codigo: codigo.value.trim(),
            deTodos: deTodos.value,
            acoes: [...marcadas.value].sort(),
            senha,
          }),
      },
      t('criado', { nome: dados.nome }),
      true,
    );
  else
    pedir(
      {
        titulo: t('dialogoAlterar', { nome: e.nomeAntes }),
        texto: t('dialogoAlterarTexto', { n: e.usuarios }),
        motivo: t('motivo'),
        senha: true,
        confirmar: t('gravar'),
        gravar: ({ motivo, senha }) =>
          alterarPerfilAcesso(id, { ...dados, versao: e.versao, ...muda.value, motivo, senha }),
      },
      t('alterado', { nome: dados.nome }),
      true,
    );
}
function pedirSituacao(p: PerfilAcesso): void {
  pedir(
    {
      titulo: t(p.ativo ? 'dialogoInativar' : 'dialogoReativar', { nome: p.nome }),
      ...(p.ativo ? { texto: t('dialogoInativarTexto') } : {}),
      motivo: t('motivo'),
      senha: true,
      confirmar: t(p.ativo ? 'inativar' : 'reativar'),
      gravar: ({ motivo, senha }) =>
        situacaoPerfilAcesso(p.id, { versao: p.versao, ativo: !p.ativo, motivo, senha }),
    },
    t(p.ativo ? 'inativado' : 'reativado', { nome: p.nome }),
    false,
  );
}
async function concluido(): Promise<void> {
  aviso.value = ok;
  if (fechaFormulario) edicao.value = null;
  await cliente.invalidateQueries({ queryKey: CHAVE });
  // As listas de grupo da ficha do usuário e das permissões leem os mesmos perfis.
  await cliente.invalidateQueries({ queryKey: ['adm'] });
  await cliente.invalidateQueries({ queryKey: ['acesso', 'grupos'] });
}
</script>

<template>
  <section class="tela perfis" aria-labelledby="perfis-acesso-titulo">
    <nav>
      <router-link :to="{ name: 'adm.usuarios' }">{{ t('usuarios') }}</router-link>
    </nav>
    <h1 id="perfis-acesso-titulo">{{ t('titulo') }}</h1>
    <p class="nota">{{ t('texto') }}</p>
    <SanteAlerta v-if="aviso" :texto="aviso" variante="info" anunciar data-testid="perfis-acesso-aviso" />
    <MensagemErro v-if="erro" :erro="erro" data-testid="perfis-acesso-erro" />

    <form v-if="edicao" class="form" data-testid="perfis-acesso-form" @submit.prevent="gravar">
      <h2 ref="tituloForm" tabindex="-1">
        {{ edicao.id === null ? t('tituloNovo') : t('tituloAlterar', { nome: edicao.nomeAntes }) }}
      </h2>
      <div class="campos">
        <SanteCampoTexto
          v-model="nomeModelo"
          :rotulo="t('nome')"
          :max-bytes="150"
          obrigatorio
          data-testid="perfis-acesso-nome"
        />
        <div v-if="edicao.id === null">
          <SanteCampoTexto
            v-model="codigoModelo"
            :rotulo="t('codigo')"
            :max-bytes="30"
            obrigatorio
            data-testid="perfis-acesso-codigo"
          />
          <small>{{ t('codigoAjuda') }}</small>
        </div>
        <SanteCampoTexto
          v-model="descricao"
          :rotulo="t('descricao')"
          :max-bytes="500"
          data-testid="perfis-acesso-descricao"
        />
      </div>
      <label v-if="edicao.id === null && painel.data.value?.podeParaTodos" class="marca">
        <input v-model="deTodos" type="checkbox" data-testid="perfis-acesso-de-todos" />
        <span>{{ t('valeTodos') }}</span>
      </label>
      <SanteAlerta v-if="copiaParcial" :texto="t('copiaParcial', { n: copiaParcial })" variante="aviso" />
      <SanteAlerta v-if="edicao.administracao" :texto="t('administracao')" variante="info" />
      <fieldset v-else class="acoes">
        <legend>{{ t('escolha') }}</legend>
        <p role="status" data-testid="perfis-acesso-resumo">
          {{
            t('resumo', {
              total: marcadas.size,
              incluir: muda.incluir.length,
              retirar: muda.retirar.length,
            })
          }}
        </p>
        <div class="campos">
          <SanteSelecao
            id="perfis-acesso-modulo"
            v-model="modulo"
            :rotulo="t('modulo')"
            :opcoes="opcoesModulo"
            data-testid="perfis-acesso-modulo"
          />
          <SanteCampoTexto
            v-if="modulo"
            v-model="filtro"
            :rotulo="t('filtro')"
            :max-bytes="80"
            data-testid="perfis-acesso-filtro"
          />
        </div>
        <template v-if="modulo">
          <p v-if="acoes.isPending.value">{{ t('carregando') }}</p>
          <MensagemErro v-else-if="acoes.isError.value" :erro="acoes.error.value" />
          <template v-else>
            <div class="botoes">
              <SanteBotao
                :rotulo="t('marcarConsulta')"
                variante="secundario"
                data-testid="perfis-acesso-marcar-consulta"
                @acionar="marcar(incluiveis(true), true)"
              />
              <SanteBotao
                :rotulo="t('marcarTodas')"
                variante="secundario"
                data-testid="perfis-acesso-marcar-todas"
                @acionar="marcar(incluiveis(false), true)"
              />
              <SanteBotao
                :rotulo="t('desmarcar')"
                variante="texto"
                data-testid="perfis-acesso-desmarcar"
                @acionar="
                  marcar(
                    visiveis.map((a) => a.codigo),
                    false,
                  )
                "
              />
            </div>
            <p v-if="visiveis.length === 0">{{ t('semAcao') }}</p>
            <ul v-else class="lista">
              <li v-for="a in visiveis" :key="a.codigo">
                <label class="marca">
                  <input
                    type="checkbox"
                    :checked="marcadas.has(a.codigo)"
                    :disabled="travada(a)"
                    :data-testid="`perfis-acesso-acao-${a.codigo}`"
                    @change="marcar([a.codigo], ($event.target as HTMLInputElement).checked)"
                  />
                  <span
                    >{{ a.descricao }}<small v-if="travada(a)"> ({{ t('naoTem') }})</small></span
                  >
                </label>
              </li>
            </ul>
          </template>
        </template>
      </fieldset>
      <div class="botoes">
        <SanteBotao
          :rotulo="t('gravar')"
          tipo="submit"
          :desabilitado="!pronto"
          data-testid="perfis-acesso-gravar"
        />
        <SanteBotao :rotulo="t('cancelar')" variante="texto" @acionar="edicao = null" />
      </div>
    </form>

    <template v-else>
      <div>
        <SanteBotao :rotulo="t('novo')" data-testid="perfis-acesso-novo" @acionar="novo" />
      </div>
      <MensagemErro v-if="painel.isError.value" :erro="painel.error.value" />
      <p v-else-if="painel.isPending.value">{{ t('carregando') }}</p>
      <p v-else-if="perfis.length === 0">{{ t('vazio') }}</p>
      <table v-else data-testid="perfis-acesso-tabela">
        <caption>
          {{
            t('legenda')
          }}
        </caption>
        <thead>
          <tr>
            <th scope="col">{{ t('nome') }}</th>
            <th scope="col">{{ t('codigo') }}</th>
            <th scope="col">{{ t('situacao') }}</th>
            <th scope="col">{{ t('pessoas') }}</th>
            <th scope="col">{{ t('acoes') }}</th>
            <th scope="col">{{ t('opcoes') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="p in perfis" :key="p.id" :data-testid="`perfil-acesso-${p.codigo}`">
            <th scope="row">
              {{ p.nome }}
              <small v-if="p.deTodos">{{ t('deTodos') }}</small>
            </th>
            <td>{{ p.codigo }}</td>
            <td>{{ p.ativo ? t('ativo') : t('inativo') }}</td>
            <td>{{ p.usuarios }}</td>
            <td>{{ p.administracao ? t('todas') : p.acoes }}</td>
            <td>
              <div class="botoes">
                <SanteBotao
                  v-if="p.podeAlterar"
                  :rotulo="t('alterar')"
                  :aria-label="t('doPerfil', { acao: t('alterar'), nome: p.nome })"
                  variante="texto"
                  :desabilitado="abrindo"
                  :data-testid="`perfil-acesso-alterar-${p.codigo}`"
                  @acionar="abrir(p, false)"
                />
                <SanteBotao
                  v-if="!p.administracao"
                  :rotulo="t('copiar')"
                  :aria-label="t('doPerfil', { acao: t('copiar'), nome: p.nome })"
                  variante="texto"
                  :desabilitado="abrindo"
                  :data-testid="`perfil-acesso-copiar-${p.codigo}`"
                  @acionar="abrir(p, true)"
                />
                <SanteBotao
                  v-if="p.podeAlterar"
                  :rotulo="t(p.ativo ? 'inativar' : 'reativar')"
                  :aria-label="t('doPerfil', { acao: t(p.ativo ? 'inativar' : 'reativar'), nome: p.nome })"
                  variante="texto"
                  :data-testid="`perfil-acesso-situacao-${p.codigo}`"
                  @acionar="pedirSituacao(p)"
                />
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </template>
    <SanteDialogoGravacao
      v-model:visivel="dialogo"
      :pedido="pedido"
      @feito="concluido"
      @falha="erro = $event"
    />
  </section>
</template>

<style scoped>
.perfis,
.form,
.acoes {
  display: grid;
  gap: var(--sgh-espaco-3);
  min-width: 0;
}
.nota,
small {
  color: var(--sgh-texto-secundario);
}
.nota {
  margin: 0;
}
th small {
  display: block;
  font-weight: normal;
}
.campos {
  display: grid;
  gap: var(--sgh-espaco-3);
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 18rem), 1fr));
  align-items: start;
}
.botoes {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sgh-espaco-2);
}
.lista {
  display: grid;
  gap: var(--sgh-espaco-1);
  list-style: none;
  margin: 0;
  max-block-size: 28rem;
  overflow-y: auto;
  padding: 0;
}
.marca {
  display: flex;
  align-items: flex-start;
  gap: var(--sgh-espaco-2);
  min-block-size: 24px;
}
</style>
