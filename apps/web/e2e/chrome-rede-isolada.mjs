#!/usr/bin/env node
/* global process, console */
// Chrome do E2E numa rede própria (só loopback), com a porta do web atravessando por um socket Unix. Ligado por
// E2E_REDE_ISOLADA=1 (playwright.config.ts, executablePath); o runner do GitHub não precisa.
//
// Causa medida (e2e-estavel, 28/11/2026): o Chrome no Linux escuta as mudanças de rede da máquina (netlink) e, a
// cada uma, derruba TODAS as conexões, inclusive as do loopback, com net::ERR_NETWORK_CHANGED. Na VM, qualquer
// contêiner que sobe ou cai (de qualquer projeto) cria ou apaga uma interface virtual; o trace da falha do @jornada
// mostrou 351 a 375 pedidos do servidor do web abortados no mesmo décimo de segundo, no instante do 'die' de um
// contêiner, e a tela nunca apareceu. Dentro de um namespace de rede próprio (bwrap --unshare-net, sem root) o
// Chrome não vê as interfaces da máquina.
//
// Fora (modo padrão): socket Unix → 127.0.0.1:<porta do web> da máquina; sobe o bwrap com este mesmo arquivo em
// modo --dentro. Dentro: 127.0.0.1:<porta> do namespace → socket Unix; sobe o Chrome com os descritores 3 e 4
// herdados (o Playwright fala com ele por --remote-debugging-pipe).
import { spawn } from 'node:child_process';
import { rmSync } from 'node:fs';
import net from 'node:net';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const CHROME = process.env['E2E_CHROME'] || '/opt/google/chrome/chrome';
const ESTE = fileURLToPath(import.meta.url);

function ponte(servidor, conectar) {
  return net
    .createServer((entrada) => {
      const saida = conectar();
      const fechar = () => {
        entrada.destroy();
        saida.destroy();
      };
      entrada.on('error', fechar).on('close', fechar);
      saida.on('error', fechar).on('close', fechar);
      entrada.pipe(saida).pipe(entrada);
    })
    .on('error', (erro) => {
      console.error(`chrome-rede-isolada: ${servidor}: ${erro.message}`);
      process.exit(70);
    });
}

function rodar(comando, argumentos, aoSair) {
  const filho = spawn(comando, argumentos, { stdio: [0, 1, 2, 3, 4] });
  for (const sinal of ['SIGTERM', 'SIGINT', 'SIGHUP']) process.on(sinal, () => filho.kill(sinal));
  filho.on('error', (erro) => {
    console.error(`chrome-rede-isolada: ${comando}: ${erro.message}`);
    aoSair();
    process.exit(70);
  });
  filho.on('exit', (codigo, sinal) => {
    aoSair();
    process.exit(codigo ?? (sinal ? 128 : 1));
  });
}

const args = process.argv.slice(2);
if (args[0] === '--dentro') {
  const [, socket, porta, separador, ...chrome] = args;
  if (separador !== '--') process.exit(64);
  const servidor = ponte('dentro', () => net.connect(socket));
  servidor.listen(Number(porta), '127.0.0.1', () => rodar(CHROME, chrome, () => servidor.close()));
} else {
  const porta = Number(process.env['E2E_PORTA_WEB']);
  if (!Number.isInteger(porta) || porta <= 0) {
    console.error('chrome-rede-isolada: E2E_PORTA_WEB ausente');
    process.exit(64);
  }
  const socket = join(process.env['TMPDIR'] || '/tmp', `ponte-${process.pid}.sock`);
  rmSync(socket, { force: true });
  const servidor = ponte('fora', () => net.connect(porta, '127.0.0.1'));
  servidor.listen(socket, () =>
    rodar(
      'bwrap',
      [
        '--dev-bind',
        '/',
        '/',
        '--unshare-net',
        '--die-with-parent',
        '--',
        process.execPath,
        ESTE,
        '--dentro',
        socket,
        String(porta),
        '--',
        ...args,
      ],
      () => {
        servidor.close();
        rmSync(socket, { force: true });
      },
    ),
  );
}
