import fs from 'node:fs';
import {parseChart} from '../../src/timeline.mjs';
const text=fs.readFileSync(process.argv[2],'utf8');
const data=[5,6].map(slot=>parseChart(text,slot).points.map(p=>{
  if(p.objects.length!==1||p.objects[0].type!=='tap'||!(/^[1-8]$/.test(p.note)))throw Error('not one TAP');
  return [p.sec,Number(p.note)]
}));
process.stdout.write(JSON.stringify(data));
