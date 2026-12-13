// Pass the path to the installed dsh-skill-filesystem/lib/index.js and a test project.
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'
import { mkdir, mkdtemp, cp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import assert from 'node:assert/strict'
const { FileSystemSkillProvider } = await import(pathToFileURL(resolve(process.argv[2])))
const cwd = await mkdtemp(resolve(tmpdir(), 'oneforge-discovery-'))
const api = { signal: new AbortController().signal, invalidate() {} }
const provider = new FileSystemSkillProvider({ get() {}, logger: console }, api,
  { watch: false, dshHome: cwd, agentsHome: cwd })
try {
  await mkdir(resolve(cwd, '.git'))
  await cp(process.argv[3] || 'plugins/oneforge/skills/oneforge', resolve(cwd, '.dsh/skills/oneforge'), {recursive:true})
  const result = await provider.list({cwd})
  const found = (Array.isArray(result) ? result : result.candidates).find(c => c.name === 'oneforge')
  assert.equal(found?.source, 'project-dsh')
  const full = await provider.get(found, {cwd})
  assert.ok(JSON.stringify(full).includes('scripts/forge.py'))
  console.log('DeepSeek Harness discovered and loaded OneForge')
} finally {
  await provider.dispose()
  await rm(cwd, {recursive:true, force:true})
}
