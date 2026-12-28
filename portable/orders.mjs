// Independent integer-order-v1 evaluator. One compact JSON array per line:
// [rules,[[field,"unsigned decimal"],...]]. Decimal strings avoid JSON number rounding.
import {createInterface} from 'node:readline';

function expect(ok) { if (!ok) throw new Error('invalid integer-order-v1 input'); }
function solve(line) {
  expect(Buffer.byteLength(line)<=1048576);
  const input=JSON.parse(line);
  // Deterministic compact encoding also rejects duplicate object keys.
  expect(JSON.stringify(input)===line && Array.isArray(input) && input.length===2);
  let [rules, entries]=input;
  const fields=new Set(), world=new Map();
  let leaves=0;
  function compile(node,depth) {
    expect(depth<=12);
    if (Array.isArray(node)) {
      expect(++leaves<=64 && node.length===4 && node.every(s=>typeof s==='string' && s.trim()));
      const [,op,a,b]=node;
      expect(a!==b && ['eq','ne','lt','le'].includes(op));
      fields.add(a);fields.add(b);
      return ()=>{
        const x=world.get(a),y=world.get(b);
        switch(op){case 'eq':return x===y;case 'ne':return x!==y;case 'le':return x<=y;case 'lt':return x<y;}
      };
    }
    expect(node && typeof node==='object' && Object.keys(node).length===1);
    const [[op,kids]]=Object.entries(node);
    expect(Array.isArray(kids) && kids.length && ['all','any','if'].includes(op));
    const parts=kids.map(k=>compile(k,depth+1));
    if(op==='all')return ()=>parts.every(p=>p());
    if(op==='any')return ()=>parts.some(p=>p());
    expect(parts.length===3);
    return ()=>parts[0]()?parts[1]():parts[2]();
  }
  if(Array.isArray(rules))expect(rules.every(Array.isArray));
  const run=compile(Array.isArray(rules)?{all:rules}:rules,0);
  expect(fields.size<=6 && Array.isArray(entries));
  for(const entry of entries){
    expect(Array.isArray(entry) && entry.length===2);
    const [key,num]=entry;
    expect(fields.has(key) && !world.has(key) && typeof num==='string' && /^(0|[1-9][0-9]{0,77})$/.test(num));
    const v=BigInt(num);expect(v<(1n<<256n));world.set(key,v);
  }
  const missing=[...fields].filter(k=>!world.has(k));
  const anchors=[...new Set(world.values())].sort((a,b)=>a<b?-1:1);
  // At most m distinct free ranks between adjacent fixed values. Evaluate their Cartesian power.
  const pool=[];
  let start=0n;
  for(const bound of [...anchors,null]){
    for(let i=0n;i<BigInt(missing.length) && (bound===null || start+i<bound);++i)pool.push(start+i);
    if(bound!==null){pool.push(bound);start=bound+1n;}
  }
  let mask=0;
  function visit(i){
    if(i===missing.length){mask |= run()?1:2;return;}
    for(const n of pool){world.set(missing[i],n);visit(i+1);if(mask===3)break;}
  }
  visit(0);expect(mask>0);
  return ['','clear','violation','unknown'][mask];
}

for await (const line of createInterface({input:process.stdin,crlfDelay:Infinity})) {
  try { console.log(solve(line)); }
  catch { console.error('Invalid compact integer-order-v1 record');process.exitCode=2;break; }
}
