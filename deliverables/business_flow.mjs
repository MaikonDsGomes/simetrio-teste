import fs from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
const modulePath='C:\\Program Files\\WindowsApps\\OpenAI.CodexPrimaryRuntime.v26-1130-87-0_26.1130.87.0_x64__3k8sg7r9htsxt\\dependencies\\node\\node_modules\\@oai\\artifact-tool\\dist\\artifact_tool.mjs';
const {Presentation,PresentationFile}=await import(pathToFileURL(modulePath).href);
const p=Presentation.create({slideSize:{width:1280,height:720}});
const C={bg:'#F6F8FB',navy:'#132B4A',teal:'#137F82',purple:'#34327E',amber:'#D97825',ink:'#273E56',muted:'#607287',line:'#CBD5E1',white:'#FFFFFF',mint:'#EAF5F2',lav:'#F0F0FC',sand:'#FFF4E5',pale:'#EDF2F7'};
const s=p.slides.add(); s.background.fill=C.bg;
function shape(x,y,w,h,fill,geometry='rect',line='#D7E0EA',sw=1){return s.shapes.add({geometry,position:{left:x,top:y,width:w,height:h},fill,line:{style:'solid',fill:line,width:sw},...(geometry==='roundRect'?{borderRadius:'rounded-xl'}:{})})}
function txt(text,x,y,w,h,size=16,color=C.ink,bold=false,align='left'){const z=shape(x,y,w,h,'none','textbox','none',0);z.text=text;z.text.style={fontSize:`${size}pt`,typeface:'Arial',color,bold,alignment:align,verticalAlignment:'middle',wrap:true};return z}
function arrow(x1,y1,x2,color=C.teal){shape(x1,y1,Math.max(3,x2-x1-8),2,color,'rect','none',0);txt('›',x2-15,y1-15,20,32,25,color,true,'center')}
// Header
txt('Da fonte pública à decisão de investimento',60,34,1160,46,28,C.navy,true);
txt('A aplicação organiza a oportunidade, a conferência e a entrega para a equipe Simetrio.',62,82,1120,30,15,C.muted);
// Actors above the process
shape(258,138,190,42,C.lav,'roundRect',C.purple,1); txt('Usuário inicia no front-end',266,143,174,30,11,C.purple,true,'center');
shape(456,138,190,42,C.pale,'roundRect',C.line,1); txt('Agenda dias úteis, 07h30*',464,143,174,30,11,C.ink,true,'center');
shape(864,138,190,42,C.mint,'roundRect',C.teal,1); txt('Microsoft 365',872,143,174,30,11,C.teal,true,'center');
// Main journey nodes
const cards=[
 {x:52,n:'01',title:'Fontes',desc:'Portais de leilão\nEditais e documentos\nDJEN e consultas públicas',accent:C.teal},
 {x:258,n:'02',title:'Coleta',desc:'Usuário inicia pela tela\nou execução agendada\n(dias úteis, 07h30*)',accent:C.purple},
 {x:464,n:'03',title:'Triagem',desc:'Organiza os dados\ne aplica critérios\ndo projeto.',accent:C.teal},
 {x:670,n:'04',title:'Conferência',desc:'Equipe revisa lacunas,\nconflitos e casos\nque pedem atenção.',accent:C.amber},
 {x:876,n:'05',title:'Entrega',desc:'Gera planilha e PDFs.\nOneDrive e e-mail\nquando configurados.',accent:C.teal},
 {x:1082,n:'06',title:'Decisão',desc:'Equipe Simetrio analisa\na oportunidade e define\nos próximos passos.',accent:C.purple},
];
const y=224,w=166,h=190;
for(const c of cards){
 shape(c.x,y,w,h,C.white,'roundRect','#D7E0EA',1);
 shape(c.x,y,5,h,c.accent,'rect','none',0);
 shape(c.x+15,y+15,34,34,c.accent,'ellipse','none',0);
 txt(c.n,c.x+15,y+17,34,30,8,C.white,true,'center');
 txt(c.title,c.x+15,y+60,w-30,30,15,C.navy,true);
 txt(c.desc,c.x+15,y+98,w-30,78,10,C.muted,false);
}
for(let i=0;i<cards.length-1;i++) arrow(cards[i].x+w+2,y+94,cards[i+1].x-4,C.teal);
// User and schedule trigger collection; Microsoft participates in delivery
shape(340,181,2,23,C.purple,'rect','none',0); txt('↓',329,194,24,28,18,C.purple,true,'center');
shape(551,181,2,23,C.ink,'rect','none',0); txt('↓',540,194,24,28,18,C.ink,true,'center');
shape(955,181,2,23,C.teal,'rect','none',0); txt('↓',944,194,24,28,18,C.teal,true,'center');
// Classification outcomes
txt('Resultado da triagem',464,436,220,22,11,C.muted,true);
const pills=[['Mapeados',464,C.mint,C.teal],['Em revisão',574,C.sand,C.amber],['Descartados',684,C.pale,C.muted]];
for(const [label,x,fill,col] of pills){shape(x,462,102,31,fill,'roundRect','none',0);txt(label,x+4,464,94,26,9,col,true,'center')}
// Artifact rail
txt('ARTEFATOS DA EXECUÇÃO',60,530,360,22,11,C.teal,true);
const outputs=[['XLS','Mapeamento de imóveis'],['PDF','Relatório de coleta'],['PDF','Relatório de classificação'],['DIR','Dossiês e evidências']];
outputs.forEach((o,i)=>{const x=60+i*292;shape(x,562,270,62,C.white,'roundRect','#D7E0EA',1);shape(x+13,576,42,32,i===0?C.mint:C.lav,'roundRect','none',0);txt(o[0],x+13,578,42,28,7,i===0?C.teal:C.purple,true,'center');txt(o[1],x+65,571,193,42,11,C.navy,true)});
// Notes
shape(60,642,1160,42,C.navy,'roundRect','none',0);
txt('A classificação orienta a análise; a decisão de investimento continua com a equipe.',78,648,1124,29,13,C.white,true,'center');
txt('* O agendamento depende da API, do worker, do banco, do Redis e do serviço de agenda estarem ativos. A integração Microsoft depende de conta conectada e consentimento.',60,689,1160,22,8,C.muted,false);

const root='C:\\projetos\\simetrio-teste-tecnico\\deliverables';
const pptx=await PresentationFile.exportPptx(p); await pptx.save(root+'\\fluxo_negocio_simetrio.pptx');
const png=await p.export({slide:s,format:'png',scale:2}); await fs.writeFile(root+'\\fluxo_negocio_simetrio.png',new Uint8Array(await png.arrayBuffer()));
console.log('slide, pptx and png created');
