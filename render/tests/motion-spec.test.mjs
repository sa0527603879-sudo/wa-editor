import { validateMotion, motionPose } from "../src/motion/spec.mjs";
function runTests(validate, pose) {
  const layer={kind:"text",x:0.1,y:0.1,w:0.8,h:0.2,start:0,end:2,enter:"rise",color:"text",text:"קלט → פלט",size:0.06,role:"title",align:"center"};
  const scene={id:"demo",s:2,e:5,purpose:"Explain a process",evidence:"Illustrative fixture only",background:"dark",layers:[layer]};
  const base={duration:10,fps:30,titles:[{s:0,e:1}],motion:[scene]};
  const clone=()=>JSON.parse(JSON.stringify(base));
  let n=0;
  const ok=(condition,msg)=>{if(!condition)throw new Error(msg);n++;};
  validate(base);validate({duration:10,fps:30});ok(true,"valid and legacy");
  const rejects=(mutate)=>{const x=clone();mutate(x);let rejected=false;try{validate(x)}catch{rejected=true}ok(rejected,"invalid input accepted");};
  rejects(x=>x.motion=null);
  rejects(x=>x.motion[0].layers[0].html="<script>");
  rejects(x=>x.motion[0].layers[0].color="url(https://example.com)");
  rejects(x=>x.motion[0].layers[0].x=0.9);
  rejects(x=>x.motion[0].layers[0].size=Infinity);
  rejects(x=>x.motion[0].layers[0].start=2.1);
  rejects(x=>x.motion[0].layers[0].text="bad\nline");
  rejects(x=>x.motion[0].layers[0].outline=true);
  rejects(x=>x.motion[0].s=0.5);
  rejects(x=>x.motion[0].e=11);
  rejects(x=>x.motion.push({...x.motion[0],id:"other",s:4,e:7}));
  rejects(x=>x.motion[0].layers=Array(33).fill(layer));
  rejects(x=>x.motion[0].layers[0].enter="eval");
  rejects(x=>x.motion[0].e=2.2);
  rejects(x=>x.motion[0].layers[0].kind="iframe");
  {const x=clone();x.motion[0].s=2.74;x.motion[0].e=6.34;x.motion[0].layers[0].end=6.34-2.74+1e-9;x.motion[0].layers[0].end=3.6;validate(x);ok(true,"float rounding tolerated");}
  {const x=clone();x.motion[0].layers[0].color="ink";validate(x);ok(true,"ink colour accepted");}
  ok(!pose(layer,-0.01).visible,"before");
  ok(pose(layer,0).opacity===0,"entrance");
  ok(pose(layer,0.4).opacity===1 && pose(layer,0.4).y===0,"settled");
  ok(!pose(layer,2).visible,"end");
  ok(pose({...layer,enter:"pop"},0).scale===0.85,"scale");
  ok(JSON.stringify(pose(layer,0.2))===JSON.stringify(pose(layer,0.2)),"deterministic");
  return n;
}
console.log(`motion: ${runTests(validateMotion, motionPose)} checks passed`);
