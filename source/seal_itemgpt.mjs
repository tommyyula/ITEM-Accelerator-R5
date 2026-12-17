#!/usr/bin/env node
// Node 22. Pipe one UTF-8 passphrase on stdin. No credentials in arguments.
import { createCipheriv, pbkdf2Sync, randomBytes } from 'node:crypto';
import { mkdir, readFile, rename, rm, writeFile } from 'node:fs/promises';
import { dirname, isAbsolute, resolve } from 'node:path';
import { gzipSync } from 'node:zlib';

const marker = '<script id="sealed" type="application/octet-stream"></script>';
const rounds = 750000;

async function main() {
  const paths = process.argv.slice(2);
  if (paths.length !== 4 || !isAbsolute(paths[0]) || process.stdin.isTTY) {
    throw Error('Usage: node seal.mjs <absolute-deck.html> <index.html> <deck.bin> <offline.html>  (pipe password via stdin)');
  }
  const [source, templatePath, binaryPath, offlinePath] = paths.map(path => resolve(path));
  if (new Set([source, templatePath, binaryPath, offlinePath]).size !== 4) throw Error('Use four distinct paths.');
  const template = await readFile(templatePath, 'utf8');
  if (template.split(marker).length !== 2 || !template.includes("connect-src 'self'")) {
    throw Error('Missing or ambiguous gate template marker or policy.');
  }
  const chunks = [];
  for await (const part of process.stdin) chunks.push(part);
  const pass = Buffer.concat(chunks);
  for (const part of chunks) part.fill(0);
  let end = pass.length;
  if (pass[end - 1] === 10) --end;
  if (pass[end - 1] === 13) --end;
  const password = pass.subarray(0, end);
  if (!end || password.includes(10) || password.includes(13)) {
    pass.fill(0);
    throw Error('Provide one nonempty UTF-8 password line.');
  }
  // ITMGATE1 | rounds (u32 BE) | salt (16) | IV (12) | encrypted gzip | GCM tag (16).
  // All 40 header bytes are authenticated along with the ciphertext.
  const header = Buffer.concat([Buffer.from('ITMGATE1'), Buffer.alloc(4), randomBytes(16), randomBytes(12)]);
  header.writeUInt32BE(rounds, 8);
  const key = pbkdf2Sync(password, header.subarray(12, 28), rounds, 32, 'sha256');
  pass.fill(0);
  const cipher = createCipheriv('aes-256-gcm', key, header.subarray(28), { authTagLength: 16 });
  key.fill(0);
  cipher.setAAD(header);
  const packed = gzipSync(await readFile(source), { level: 9 });
  const packet = Buffer.concat([header, cipher.update(packed), cipher.final(), cipher.getAuthTag()]);
  packed.fill(0);
  const offline = template.replace("connect-src 'self'", "connect-src 'none'")
    .replace(marker, () => marker.replace('</script>', packet.toString('base64') + '</script>'));
  for (const [dest, content] of [[binaryPath, packet], [offlinePath, offline]]) {
    await mkdir(dirname(dest), { recursive: true });
    const staging = dest + '.' + randomBytes(8).toString('hex') + '.tmp';
    try {
      await writeFile(staging, content, { flag: 'wx', mode: 0o600 });
      await rename(staging, dest);
    } finally {
      await rm(staging, { force: true });
    }
  }
  console.log('Wrote encrypted deck.bin and standalone HTML (' + packet.length + ' encrypted bytes).');
}
main().catch(error => {
  console.error(error.code || error.message);
  process.exitCode = 1;
});
