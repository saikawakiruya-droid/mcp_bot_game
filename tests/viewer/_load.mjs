// テストの共通部品: 観戦画面の JS の場所と、記録の読み込み。
// 観戦画面を別の場所から試すときは、環境変数 PRISM_VIEWER_STATIC に static フォルダを指定する。
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
export const STATIC = process.env.PRISM_VIEWER_STATIC
  ? resolve(process.env.PRISM_VIEWER_STATIC)
  : resolve(here, '..', '..', 'src', 'prism_garden_server', 'static');
export const FIXTURES = join(here, 'fixtures');

export async function load(name) {
  return import(pathToFileURL(join(STATIC, 'js', name)).href);
}

export function readJSON(path) {
  return JSON.parse(readFileSync(path, 'utf8'));
}

export function fixture(name) {
  return readJSON(join(FIXTURES, name));
}

/** 見本とテスト用の記録をすべて [名前, 記録] で返す。 */
export function allRecords() {
  const out = [];
  const sdir = join(STATIC, 'samples');
  for (const f of readdirSync(sdir)) {
    if (f.endsWith('.json') && f !== 'index.json') out.push(['samples/' + f, readJSON(join(sdir, f))]);
  }
  for (const f of readdirSync(FIXTURES)) {
    if (f.endsWith('.json')) out.push(['fixtures/' + f, readJSON(join(FIXTURES, f))]);
  }
  return out;
}
