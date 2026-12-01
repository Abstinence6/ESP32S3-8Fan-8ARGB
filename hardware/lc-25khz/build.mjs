#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
const buildCandidate = function buildCandidate(original){
 function children(s){const t=/"(?:\\.|[^"\\])*"|[()]|[^\s()"]+/g;let m,d=0,a=-1,o=[];while((m=t.exec(s))!==null){if(m[0]==="("){if(d===1)a=m.index;d++}else if(m[0]===")"){if(--d<0)throw Error("Invalid nesting");if(d===1&&a>=0){o.push({k:/^\(\s*([^\s()"]+)/.exec(s.slice(a,a+100))[1],a,b:t.lastIndex});a=-1}}}if(d)throw Error("Unbalanced S-expression");return o}
 function splice(s,c){let i=0,o="";for(const x of c.sort((a,b)=>a.a-b.a)){if(x.a<i)throw Error("Overlap");o+=s.slice(i,x.a)+x.s;i=x.b}return o+s.slice(i)}
 const prop=(s,k)=>new RegExp('\\(property "'+k+'" "((?:\\\\.|[^"\\\\])*)"').exec(s)[1];
 const propSet=(s,k,v)=>s.replace(new RegExp('(\\(property "'+k+'" ")((?:\\\\.|[^"\\\\])*)(")'),(_,a,b,c)=>a+v+c);
 function pads(s){return children(s).filter(x=>x.k==="pad").map(x=>{const p=s.slice(x.a,x.b);return {...x,p,num:/^\(pad "([^"]*)"/.exec(p)[1],net:/\(net "((?:\\.|[^"\\])*)"\)/.exec(p)?.[1]??""}})}
 function padSet(s,map){const ch=[],seen=new Set();for(const p of pads(s)){if(Object.hasOwn(map,p.num)){const [old,n]=map[p.num];if(old!==p.net)throw Error(prop(s,"Reference")+"."+p.num+" unexpected "+p.net);const v=n?p.p.replace(/\(net "[^"]*"\)/,`(net "${n}")`):p.p.replace(/\s*\(net "[^"]*"\)/,"");ch.push({...p,s:v});seen.add(p.num)}}if(seen.size!==Object.keys(map).length)throw Error("Missing pads");return splice(s,ch)}
 const root=children(original), fps=new Map(root.filter(x=>x.k==="footprint").map(x=>{const s=original.slice(x.a,x.b);return [prop(s,"Reference"),{...x,s}]}));
 if(fps.size!==276||root.some(x=>["segment","arc","via","zone"].includes(x.k)))throw Error("Wrong source revision");
 let ix=0;const id=()=>`ac250000-7d25-4a00-8000-${(++ix).toString(16).padStart(12,"0")}`,q=s=>JSON.stringify(String(s)),f=n=>Number(n.toFixed(4));
 const ef='(effects (font (size 1 1) (thickness 0.15)))';
 function line(a,b,c,d,l,w=.1){return `(fp_line (start ${a} ${b}) (end ${c} ${d}) (stroke (width ${w}) (type solid)) (layer "${l}") (uuid "${id()}"))`}
 function rect(w,h,l,z){const x=w/2,y=h/2;return [line(-x,-y,x,-y,l,z),line(x,-y,x,y,l,z),line(x,y,-x,y,l,z),line(-x,y,-x,-y,l,z)].join("\n")}
 function fp(ref,val,kind,x,y,w,h,ps,opt={}){
 const mx=Math.max(w/2,...ps.map(p=>Math.abs(p[1])+p[3]/2)),my=Math.max(h/2,...ps.map(p=>Math.abs(p[2])+p[4]/2));
 return `(footprint "${kind}" (layer "F.Cu") (uuid "${opt.uuid??id()}") (at ${f(x)} ${f(y)})
 (property "Reference" "${ref}" (at 0 ${f(-my-.9)} 0) (layer "F.SilkS") (uuid "${id()}") ${ef})
 (property "Value" ${q(val)} (at 0 ${f(my+.9)} 0) (layer "F.Fab") (hide yes) (uuid "${id()}") ${ef})
 (attr smd${opt.dnp?" dnp":""})
 ${rect(w,h,"F.Fab",.1)}
 ${rect(f(2*mx+.6),f(2*my+.6),"F.CrtYd",.05)}
 ${opt.mark?line(f(-mx-.15),f(-my-.2),f(-mx+.7),f(-my-.2),"F.SilkS",.12):""}
 ${ps.map(([n,px,py,pw,ph,net])=>`(pad "${n}" smd roundrect (at ${px} ${py}) (size ${pw} ${ph}) (layers "F.Cu" "F.Paste" "F.Mask") (roundrect_rratio 0.15) (net ${q(net)}) (uuid "${id()}"))`).join("\n")}
 )`}
 function chip(r,v,k,x,y,w,h,px,pw,ph,n1,n2,opt={}){return fp(r,v,k,x,y,w,h,[["1",-px,0,pw,ph,n1],["2",px,0,pw,ph,n2]],opt)}
 const edits=new Map(),add=new Map(),eco=[];
 function edit(r,p,val,kind){const old=fps.get(r).s;let s=padSet(old,p);if(val!==undefined)s=propSet(s,"Value",val);if(kind)s=s.replace(/^\(footprint "[^"]+"/,`(footprint "${kind}"`);edits.set(r,s);eco.push({ref:r,old:prop(old,"Value"),value:prop(s,"Value"),changes:p})}
 for(let ch=1;ch<=8;ch++){
  const n=k=>`${ch}${k}`,sw=n("FAN_SW"),v=n("FAN_VOUT"),i=n("DRV_IN"),o=n("DRV_OUT"),g=n("GATE"),db=n("DB"),inv=n("PWM_INV"),ub=n("U1B_IN");
  edit(n("Q1"),Object.fromEntries([5,6,7,8].map(p=>[p,[v,sw]])));
  edit(n("D1"),{1:[v,sw]});
  edit(n("Q2"),{3:[n("DC"),i]},"BSS138BK","Package_TO_SOT_SMD:SOT-23");
  edit(n("R2"),{1:[n("PWM_DC_DRV"),inv]});
  edit(n("R4"),{2:[n("DC"),o]},"47R");
  edit(n("R5"),{2:[g,i]},"4.7k");
  edit(n("D2"),{},"BZT52C15-7-F");
  edit(n("JP1"),{1:[n("DC"),db]},"2-pin shunt, closed = 4-pin PWM");
  edit(n("R7"),{1:[inv,"GND"],2:[n("PWM_DC_FILT"),ub]});
  edit(n("C4"),{1:[n("PWM_DC_FILT"),"+12V"]},"100n / 50V");
  edit(n("U1"),{3:[n("PWM_DC_FILT"),ub],4:[n("PWM_DC_DRV"),""]});
  const x=211+51*Math.floor((ch-1)/4),y=77+21*((ch-1)%4),cap=fps.get(n("C2")).s;
  if(pads(cap).map(p=>p.net).join("|")!==v+"|GND")throw Error("C2 mismatch");
  edits.set(n("C2"),chip(n("C2"),"47u/35V EEE-FK1V470P","Capacitor_SMD:CP_Elec_6.3x5.8",x+12,y,6.6,6.6,2.7,3.5,1.6,v,"GND",{uuid:/\(uuid "([^"]+)"\)/.exec(cap)[1],mark:true}));
  eco.push({ref:n("C2"),old:prop(cap,"Value"),value:"47u/35V EEE-FK1V470P",placement:"staged larger case",changes:{}});
  add.set(n("L1"),fp(n("L1"),"680uH MSS1210-684KED","NOF_LC:L_Coilcraft_MSS1210",x,y,12.3,12.3,[["1",0,-4.75,5.5,3,sw],["2",0,4.75,5.5,3,v]],{mark:true}));
  add.set(n("U2"),fp(n("U2"),"MCP1401T-E/OT","Package_TO_SOT_SMD:SOT-23-5",x+21,y-4,1.6,2.9,[["1",-1.1375,-.95,1.325,.6,"GND"],["2",-1.1375,0,1.325,.6,"+12V"],["3",-1.1375,.95,1.325,.6,i],["4",1.1375,.95,1.325,.6,"GND"],["5",1.1375,-.95,1.325,.6,o]],{mark:true}));
  add.set(n("C5"),chip(n("C5"),"1u / 50V X7R","Capacitor_SMD:C_0805_2012Metric",x+27,y-4,2,1.25,.95,1,1.45,"+12V","GND"));
  add.set(n("C6"),chip(n("C6"),"100n / 50V","Capacitor_SMD:C_0603_1608Metric",x+27,y,1.6,.8,.825,.9,.95,v,"GND"));
  add.set(n("C7"),chip(n("C7"),"10u / 25V X7R","Capacitor_SMD:C_1210_3225Metric",x+27,y+4,3.2,2.5,1.4,1.5,2.8,"+12V","GND"));
  add.set(n("R14"),chip(n("R14"),"100k","Resistor_SMD:R_0603_1608Metric",x+21,y+1,1.6,.8,.825,.9,.95,"+12V",g));
  add.set(n("R15"),chip(n("R15"),"0R / DNP bypass","Resistor_SMD:R_2512_6332Metric",x+21,y+6,6.3,3.2,2.7,2,3.4,sw,v,{dnp:true}));
  let d=padSet(fps.get(n("D1")).s,{1:[v,"+12V"],2:["GND",v]});
  d=propSet(d,"Reference",n("D5")).replace(/\(uuid "[^"]+"\)/g,()=>`(uuid "${id()}")`).replace(/\(at [^)]+\)/,`(at ${f(x+35)} ${f(y)} 0)`).replace(/\s*\(path "[^"]*"\)/,"").replace(/\s*\(sheetfile "[^"]*"\)/,"");
  add.set(n("D5"),d);
 }
 let board=splice(original,[...edits].map(([r,s])=>({...fps.get(r),s}))),end=board.lastIndexOf(")");
 board=board.slice(0,end)+`\n(gr_text "LC25 DRAFT - NEW PARTS STAGED - NOT FOR FABRICATION" (at 251 65) (layer "Dwgs.User") (effects (font (size 1.5 1.5) (thickness 0.2))) (uuid "${id()}"))\n`+[...add.values()].join("\n")+"\n"+board.slice(end);
 const oi=children(board),ff=new Map(oi.filter(x=>x.k==="footprint").map(x=>{const s=board.slice(x.a,x.b);return [prop(s,"Reference"),s]}));
 if(ff.size!==340||oi.some(x=>["segment","arc","via","zone"].includes(x.k)))throw Error("Output structure");
 for(const [r,p] of fps)if(!edits.has(r)&&p.s!==ff.get(r))throw Error("Unrelated change "+r);
 for(const k of ["gr_line","gr_text"]){const a=root.filter(x=>x.k===k).map(x=>original.slice(x.a,x.b)),b=oi.filter(x=>x.k===k).map(x=>board.slice(x.a,x.b));if(a.some((v,i)=>v!==b[i]))throw Error("Original graphics changed")}
 const pm=new Map([...ff].map(([r,s])=>[r,pads(s).map(p=>({pin:p.num,net:p.net}))]));
 const net=(r,p,n)=>{if(!pm.get(r)?.some(a=>a.pin===String(p)&&a.net===n))throw Error(`Invalid ${r}.${p}: ${n}`)};
 for(let c=1;c<=8;c++){
  const n=k=>`${c}${k}`,sw=n("FAN_SW"),v=n("FAN_VOUT"),g=n("GATE"),i=n("DRV_IN"),o=n("DRV_OUT");
  for(const p of [5,6,7,8])net(n("Q1"),p,sw);
  for(const [r,p,nm] of [["D1",1,sw],["D1",2,"GND"],["L1",1,sw],["L1",2,v],["J1",2,v],["C2",1,v],["C2",2,"GND"],["U2",1,"GND"],["U2",2,"+12V"],["U2",3,i],["U2",4,"GND"],["U2",5,o],["Q2",3,i],["R5",2,i],["R4",2,o],["R4",1,g],["JP1",1,n("DB")],["Q2",1,n("DB")],["D5",1,"+12V"],["D5",2,v]])net(n(r),p,nm);
  const actual=[...pm].flatMap(([r,ps])=>ps.filter(p=>p.net===sw).map(p=>r+"."+p.pin)).sort();
  const want=["Q1.5","Q1.6","Q1.7","Q1.8","D1.1","L1.1","R15.1"].map(n).sort();if(JSON.stringify(actual)!==JSON.stringify(want))throw Error("Unexpected SW membership");
 }
 const ids=[...board.matchAll(/\(uuid "([^"]+)"\)/g)].map(m=>m[1]);if(new Set(ids).size!==ids.length)throw Error("Duplicate UUIDs");
 const normalize=n=>n==="TACH_CH01"?"TACH":n==="ARGB_DATA_CH01"?"ARGB_DATA":n==="Net1J2_2"?"ARGB_OUT":n.startsWith("1")?n.slice(1):n;
 const cs=[...ff].filter(([r])=>/^1[A-Z]/.test(r)).map(([r,s])=>({r:r.slice(1),v:prop(s,"Value"),fp:/^\(footprint "([^"]+)"/.exec(s)[1],ps:pads(s).filter(p=>p.num).map(p=>({num:p.num,net:normalize(p.net)}))}));
 const order=["Q1","D1","L1","C2","D5","J1","R15","U1","Q2","U2","R4","R5","R14","D2","R6","R2","R3","R7","JP1","Q4","R8","C1","C3","C4","C5","C6","C7","R9","Q3","R10","R11","R12","R13","D3","D4","R1","SJ1","J2"];
 if(cs.length!==order.length||order.some(r=>!cs.some(p=>p.r===r)))throw Error("Channel refs");
 const names={Q1:["S","S","S","G","D","D","D","D"],Q2:["G","S","D"],Q3:["B","E","C"],Q4:["B","E","C"],U1:["1A","GND","2A","2Y","VCC","1Y"],U2:["GND","VDD","IN","GND","OUT#"],J1:["GND","+12V","TACH","PWM"],J2:["5V","DATA","","GND"],C2:["+","-"],D1:["K","A"],D2:["K","A"],D3:["K","A"],D4:["K","A"],D5:["K","A"]};
 const rid=id(),fx=(s=1,e="")=>`(effects (font (size ${s} ${s})) ${e})`,xy=(a,b)=>`${f(a)} ${f(b)}`;
 let lib=[],inst=[],wire=[],label=[];
 for(let j=0;j<order.length;j++){
  const c=cs.find(c=>c.r===order[j]),r=c.r,k=r.match(/^[A-Z]+/)[0],l="NOF_LC:"+r,x=31+59*(j%7),y=37+43*Math.floor(j/7),N=c.ps.length,m=Math.ceil(N/2),h=Math.max(2.54,m*1.27+1.27),w=N>2?7.62:5.08;
  const pp=c.ps.map((p,i)=>{const left=i<m;return {...p,left,px:(left?-1:1)*(w+2.54),py:(((left?m:N-m)-1)/2-(left?i:i-m))*2.54,name:names[r]?.[Number(p.num)-1]||p.num}});
  lib.push(`(symbol ${q(l)} (pin_names (offset 0.508)) (exclude_from_sim no) (in_bom yes) (on_board yes)
   (property "Reference" ${q(k)} (at 0 ${h+2.54} 0) ${fx(1.1)})
   (property "Value" ${q(c.v)} (at 0 ${-h-2.54} 0) ${fx()})
   (property "Footprint" ${q(c.fp)} (at 0 0 0) ${fx(1,"(hide yes)")})
   (property "Datasheet" "" (at 0 0 0) ${fx(1,"(hide yes)")})
   (symbol "${r}_0_1" (rectangle (start ${-w} ${h}) (end ${w} ${-h}) (stroke (width 0.254) (type default)) (fill (type background))))
   (symbol "${r}_1_1" ${pp.map(p=>`(pin passive line (at ${xy(p.px,p.py)} ${p.left?0:180}) (length 2.54) (name ${q(p.name)} ${fx(.9)}) (number ${q(p.num)} ${fx(.85)}))`).join("\n")}))`);
  inst.push(`(symbol (lib_id ${q(l)}) (at ${xy(x,y)} 0) (unit 1) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp ${c.v.includes("DNP")?"yes":"no"}) (uuid "${id()}")
    (property "Reference" ${q(r)} (at ${xy(x,y-h-2)} 0) ${fx(1.1)})
    (property "Value" ${q(c.v)} (at ${xy(x,y+h+2)} 0) ${fx(.95)})
    (property "Footprint" ${q(c.fp)} (at ${xy(x,y)} 0) ${fx(1,"(hide yes)")})
    (property "Datasheet" "" (at ${xy(x,y)} 0) ${fx(1,"(hide yes)")})
    ${pp.map(p=>`(pin ${q(p.num)} (uuid "${id()}"))`).join(" ")}
    (instances (project "FanARGB_Channel_LC" (path "/${rid}" (reference ${q(r)}) (unit 1)))))`);
  for(const p of pp){const a=x+p.px,b=y-p.py,z=a+(p.left?-3.81:3.81);if(!p.net){label.push(`(no_connect (at ${xy(a,b)}) (uuid "${id()}"))`);continue}wire.push(`(wire (pts (xy ${xy(a,b)}) (xy ${xy(z,b)})) (stroke (width 0) (type default)) (uuid "${id()}"))`);label.push(`(label ${q(p.net)} (at ${xy(z,b)} ${p.left?180:0}) ${fx(.9,p.left?"(justify right bottom)":"(justify left bottom)")} (uuid "${id()}"))`)}
 }
 const schematic=`(kicad_sch (version 20250114) (generator "eeschema") (uuid "${rid}") (paper "A3")
 (title_block (title "NotOnlyFans LC25 - repeated channel ECO") (rev "DRAFT") (comment 1 "Pin-accurate label-connected channel only; NOT FOR FABRICATION"))
 (lib_symbols ${lib.join("\n")})
 (text "LC 25 kHz / repeat CH01-08. PCB ref = channel number + schematic ref. Root not imported. Placement pending." (at 12 12 0) ${fx(1.5,"(justify left)")} (uuid "${id()}"))
 ${wire.join("\n")}
 ${label.join("\n")}
 ${inst.join("\n")}
 (sheet_instances (path "/" (page "1"))))\n`;
 children(schematic);
 const csv=["channel,reference,value,pad,net",...[...ff].filter(([r])=>/^[1-8][A-Z]/.test(r)).sort((a,b)=>a[0].localeCompare(b[0],undefined,{numeric:true})).flatMap(([r,s])=>pads(s).filter(p=>p.num).map(p=>[r[0],r,prop(s,"Value"),p.num,p.net].map(v=>`"${String(v).replaceAll('"','""')}"`).join(",")))].join("\n")+"\n";
 const report={status:"DRAFT_UNROUTED_NOT_FOR_FABRICATION",source_blob:"2f4230d0484df26c8288518bffcf2eccca978daa",frequency_hz:25000,nominal_assumed_current_a:.5,old_footprints:276,added_footprints:64,final_footprints:340,changed_footprints:edits.size,tracks:0,verified_channels:8,changes:eco,added:[...add].map(([r,s])=>({ref:r,value:prop(s,"Value"),pads:pm.get(r)})),limitations:["Structural and net verification only; not ERC/DRC signoff","Root schematic not migrated; channel review sheet only","New footprints staged outside outline","No physical startup/stall, EMI or thermal tests","No output current limit; require bench qualification"]};
 return {board,schematic,csv,report};
};
const [input,out]=process.argv.slice(2);if(!input||!out)throw Error("Usage: node build.mjs source.kicad_pcb output-dir");
const c=buildCandidate(fs.readFileSync(input,'utf8'));fs.mkdirSync(out,{recursive:true});
for(const [n,v] of Object.entries({'NotOnlyFans.kicad_pcb':c.board,'FanARGB_Channel_LC.kicad_sch':c.schematic,'channel-pad-netlist.csv':c.csv,'eco-report.json':JSON.stringify(c.report,null,2)+'\n'}))fs.writeFileSync(path.join(out,n),v);
console.log(JSON.stringify({verified_channels:c.report.verified_channels,footprints:c.report.final_footprints,tracks:c.report.tracks}));
