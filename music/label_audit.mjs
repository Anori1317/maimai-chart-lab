/** Count explicit supervision only. Local source charts never leave the machine. */
import fs from 'node:fs'
import path from 'node:path'
import {parseChart} from '../src/timeline.mjs'

const [root, cache] = process.argv.slice(2)
if (!root || !cache) throw Error('node music/label_audit.mjs <charts> <feature-cache>')
const read = p => fs.readFileSync(p, 'utf8').replace(/^\uFEFF/, '')
const ids = JSON.parse(read(new URL('./cohort.json', import.meta.url))).flat()
const {sealed} = JSON.parse(read(new URL('../protocols/v7-split.json', import.meta.url)))
const rows = JSON.parse(read(path.join(cache, 'cases.json')))
if (ids.length !== 34 || new Set(ids).size !== 34 || ids.some(i => sealed.includes(i)) ||
    rows.length !== 38 || new Set(rows.map(r => r.id)).size !== 34 ||
    new Set(rows.map(r => r.id + '/' + r.slot)).size !== rows.length ||
    rows.some(r => !ids.includes(r.id) || ![5,6].includes(r.slot)) ||
    rows.reduce((n,r) => n + r.times.length, 0) !== 31327)
  throw Error('unexpected development manifest')

const total = new Map()
function count(key, id, slot, n=1) {
  if (!n) return
  if (!total.has(key)) total.set(key, {5:0, 6:0, songs:new Set()})
  const item = total.get(key)
  item[slot] += n
  item.songs.add(id)
}

const folders = fs.readdirSync(root)
for (const {id,slot,folder,times,spans,bpm} of rows) {
  const found = folders.filter(f => f.startsWith(id + ' '))
  if (found.length !== 1 || found[0] !== folder) throw Error('unexpected chart folder ' + id)
  const text = read(path.join(root, folder, 'maidata.txt'))
  const chart = parseChart(text, slot)
  const events = [...chart.branches.map(b => [b.start,b.end]), ...chart.holds.map(h => [h.at,h.release])]
  if (String(chart.meta.songId).padStart(6,'0') !== id || chart.meta.first !== 0 ||
      Number(text.match(/&wholebpm=([\d.]+)/)?.[1]) !== bpm ||
      JSON.stringify(chart.points.map(p => p.sec)) !== JSON.stringify(times) ||
      JSON.stringify(events) !== JSON.stringify(spans))
    throw Error('timeline mismatch ' + id + '/' + slot)
  count('charts', id, slot)
  count('points', id, slot, chart.points.length)
  count('branches', id, slot, chart.branches.length)
  count('explicitWaitBranches', id, slot, chart.branches.filter(b => b.explicit).length)
  for (const {objects} of chart.points) {
    count('heads', id, slot, objects.length)
    if (objects.length >= 2) count('multiHeadPoints', id, slot)
    if (objects.filter(o => /^[1-8]$/.test(o.key)).length === 2) count('twoButtonPoints', id, slot)
    if (objects.some(o => o.type === 'hold')) count('buttonHoldPoints', id, slot)
    if (objects.some(o => o.type === 'touch' || o.type === 'touchHold')) count('touchFamilyPoints', id, slot)
    if (objects.some(o => o.type === 'star')) count('starPoints', id, slot)
    if (objects.some(o => o.type === 'hold') && objects.some(o => o.type === 'touch'))
      count('buttonHoldWithTouchPoints', id, slot)
    for (const o of objects) {
      count(o.type, id, slot)
      if (o.branches?.length > 1) count('sharedHeads', id, slot)
    }
  }
}
console.log('label\tMASTER\tRe:MASTER\ttotal\tdistinctSongs')
for (const [key,r] of total) console.log([key,r[5],r[6],r[5]+r[6],r.songs.size].join('\t'))
