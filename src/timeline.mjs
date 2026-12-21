/** Simai subset. Keep full precision internally. Time intervals are [start, end). */
function number(raw, allowZero = false) {
  const n = Number(raw)
  if (!/^(?:\d+\.?\d*|\.\d+)$/.test(raw) || !Number.isFinite(n) || n < 0 || (!allowZero && !n))
    throw new Error('非法时间参数 ' + raw)
  return n
}

function duration(raw, bpm) {
  if (raw.startsWith('#')) return number(raw.slice(1),true)
  if (!raw.includes(':')) return number(raw, true)
  const m = /^(\d+):(\d+)$/.exec(raw)
  if (!m) throw new Error('不支持的时值 ' + raw)
  return (240 / bpm) * number(m[2], true) / number(m[1])
}

// A chained slide has one duration. The input does not tell us how to split
// it across the intermediate legs, so do not synthesize per-leg timestamps.
function pathLegs(raw, from) {
  const leg = /(V[1-8]|pp|qq|[-^<>vpqszw])([1-8])/y
  const legs=[]
  while (leg.lastIndex < raw.length) {
    const m=leg.exec(raw)
    if (!m) throw new Error('无法识别轨迹路径 ' + raw)
    legs.push({from, shape:m[1], to:m[2]})
    from=m[2]
  }
  return legs
}

function slideTime(raw, bpm) {
  const parts = raw.split('##')
  if (parts.length > 2) throw new Error('等待格式错误')
  const explicit = parts.length === 2
  const wait = explicit ? number(parts[0], true) : 60 / bpm
  const move = duration(parts.at(-1), bpm)
  if (!move) throw new Error('轨迹长度为零')
  return { explicit, wait, move }
}

function parseObject(raw, id, point) {
  const match = /^([1-8]|[ABDE][1-8]|C)([bxhf]*)(.*)$/.exec(raw)
  if (!match) throw new Error('无法识别 ' + raw)
  const [, key, flags, tail] = match
  const touch = !/^\d$/.test(key)
  const head = { id, key, raw, at: point.sec, break: flags.includes('b'), flags }
  if (flags.includes('h')) {
    const time = /^\[([^\]]+)\]$/.exec(tail)
    if (!time && tail) throw new Error('无法识别长押 ' + raw)
    const release = head.at + (time ? duration(time[1], point.bpm) : 0)
    return { ...head, type: touch ? 'touchHold' : 'hold', release }
  }
  if (!tail) return { ...head, type: touch ? 'touch' : 'tap' }
  if (touch) throw new Error('不支持的触摸 ' + raw)
  const branches = tail.split('*').map((branch, i) => {
    const m = /^([^\[\]b]+)(b?)\[([^\]]+)\](b?)$/.exec(branch)
    if (!m) throw new Error('不支持的轨迹 ' + branch)
    const legs = pathLegs(m[1],key)
    const timing = slideTime(m[3], point.bpm)
    const start = head.at + timing.wait
    return { id: id + '.' + (i + 1), headId: id, from: key, to: legs.at(-1).to,
      shape: legs.length===1 ? legs[0].shape : 'chain', legs,
      break: !!(m[2] || m[4]), raw: branch, at: head.at,
      ...timing, start, end: start + timing.move }
  })
  return { ...head, type: 'star', branches }
}

function header(source, name) {
  return source.match(new RegExp('^&' + name + '=([^\\r\\n]*)', 'mi'))?.[1].trim() || ''
}

export function parseChart(source, slot = 5) {
  if (!Number.isInteger(slot) || slot < 1) throw new Error('难度槽错误')
  source = source.replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n')
  const marker = new RegExp('^&inote_' + slot + '=', 'mi').exec(source)
  if (!marker) throw new Error('未找到难度槽 ' + slot)
  const firstRaw = header(source, 'first') || '0'
  const first = (firstRaw.startsWith('-') ? -1 : 1) * number(firstRaw.replace(/^[+-]/,''), true)
  const meta = { slot, first, title: header(source,'title'), songId: header(source,'shortid'),
    version: header(source,'version'), level: header(source,'lv_' + slot), designer: header(source,'des_' + slot) }
  const lines = source.slice(marker.index + marker[0].length).split('\n')
  const base = source.slice(0, marker.index).split('\n').length
  const points = [], changes = [], branches = [], holds = []
  let bpm, div = 4, sec = first, beat = 0, grid = 0, pending = '', origin
  function flush() {
    if (!bpm) throw new Error('缺少初始 BPM')
    if (pending) {
      const p = { grid:grid+1, sec, beat, bpm, div, line: origin, note: pending,
        measure: 1 + Math.floor((beat + 1e-8) / 4) }
      const tokens = pending.split('/').flatMap(s => /^[1-8]{2,}$/.test(s) ? [...s] : [s])
      p.objects = tokens.map((s,i) => parseObject(s, [slot,p.grid,i+1].join(':'),p))
      for (const h of p.objects) {
        if (h.branches) branches.push(...h.branches)
        if (h.release !== undefined) holds.push(h)
      }
      points.push(p)
      pending = ''
    }
    grid++
    sec += 240 / (bpm * div)
    beat += 4 / div
  }
  let line = base
  try {
    for (const [i, raw] of lines.entries()) {
      line = base + i
      const s = raw.split('||')[0].replace(/\s/g,'')
      if (s.startsWith('&') || s === 'E') break
      for (let j=0; j<s.length; j++) {
        const c = s[j]
        if (c === ',') { flush(); continue }
        if (c === '(' || c === '{') {
          if (pending) throw new Error('物件中出现时间标记')
          const end = s.indexOf(c === '(' ? ')' : '}', j+1)
          if (end < 0) throw new Error('时间标记未闭合')
          const value = number(s.slice(j+1,end))
          if (c === '(') {
            bpm = value
            changes.push({ sec, beat, bpm, line, grid: grid+1 })
          } else div = value
          j = end
          continue
        }
        if (!pending) origin = line
        pending += c
      }
    }
    if (pending && pending !== 'E') flush()
    if (!points.length) throw new Error('谱面为空')
  } catch (e) {
    throw new Error('槽 ' + slot + ' 第 ' + line + ' 行，第 ' + (grid+1) + ' 格：' + e.message)
  }
  return { meta, changes, points, holds, branches, grids: grid }
}

export function stats(chart) {
  const stars = chart.points.flatMap(p=>p.objects.filter(o=>o.branches))
  return { points: chart.points.length, starCells: chart.points.filter(p=>p.objects.some(o=>o.branches)).length,
    heads: stars.length, sharedHeads: stars.filter(o=>o.branches.length>1).length,
    branches: chart.branches.length, holds: chart.holds.length, explicit: chart.branches.filter(b=>b.explicit).length }
}

// A waiting slide remains pending but never implies uninterrupted hand contact.
export function activeAt(chart, t) {
  return [
    ...chart.branches.filter(b=>b.at<=t && t<b.end).map(b=>({
      id:b.id, headId:b.headId, at:b.at, phase:t<b.start?'waiting':'moving', start:b.start, end:b.end
    })),
    ...chart.holds.filter(h=>h.at<=t && t<h.release).map(h=>({
      id:h.id, at:h.at, phase:'holding', key:h.key, end:h.release
    }))
  ]
}

export function slice(chart, from, to) {
  if (!(to>from)) throw new Error('窗口终点须晚于起点')
  const points = chart.points.filter(p=>p.sec>=from && p.sec<to)
  const carry = t => activeAt(chart,t).filter(a=>a.at<t)
  return {from,to,points, incoming:carry(from), outgoing:carry(to)}
}
