/** Recreate the historical development set without indexing the rest of the library. */
import fs from 'node:fs'
import path from 'node:path'
import {parseChart} from '../src/timeline.mjs'

const [root, target] = process.argv.slice(2)
if (!root || !target) throw Error('node music/collect.mjs <charts> <new-local-directory>')
const read = p => fs.readFileSync(p, 'utf8').replace(/^\uFEFF/, '')
const folds = JSON.parse(read(new URL('./cohort.json', import.meta.url)))
const {sealed} = JSON.parse(read(new URL('../protocols/v7-split.json', import.meta.url)))
const ids = folds.flat().sort()
if (ids.length !== 34 || new Set(ids).size !== 34 || ids.some(id => sealed.includes(id)))
  throw Error('unexpected development IDs')

const folders = fs.readdirSync(root)
const cases = []
for (const id of ids) {
  const found = folders.filter(name => name.startsWith(id + ' '))
  if (found.length !== 1) throw Error('missing or ambiguous folder for ' + id)
  const folder = found[0]
  const text = read(path.join(root, folder, 'maidata.txt'))
  const bpm = Number(text.match(/&wholebpm=([\d.]+)/)?.[1])
  if (!(bpm > 0)) throw Error('missing BPM ' + id)
  for (const slot of [5, 6]) {
    if (!text.includes('&inote_' + slot + '=')) continue
    const c = parseChart(text, slot)
    if (String(c.meta.songId).padStart(6, '0') !== id || c.meta.first !== 0)
      throw Error('metadata mismatch ' + id)
    const times = c.points.map(p => p.sec)
    const spans = [...c.branches.map(b => [b.start,b.end]), ...c.holds.map(h => [h.at,h.release])]
    cases.push({id, slot, bpm, folder, times, spans})
  }
}
if (cases.length !== 38 || new Set(cases.map(r=>r.id)).size !== 34 ||
    cases.reduce((n,r)=>n+r.times.length,0) !== 31327) throw Error('development set changed')
fs.mkdirSync(target, {recursive:true})
fs.writeFileSync(path.join(target,'cases.json'), JSON.stringify(cases), {flag:'wx'})
console.log('34 songs, 38 charts, 31327 timestamps')
