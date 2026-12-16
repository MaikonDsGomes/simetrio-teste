import fs from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
const modulePath = 'C:\\Program Files\\WindowsApps\\OpenAI.CodexPrimaryRuntime.v26-1130-87-0_26.1130.87.0_x64__3k8sg7r9htsxt\\dependencies\\node\\node_modules\\@oai\\artifact-tool\\dist\\artifact_tool.mjs';
const { Presentation, PresentationFile } = await import(pathToFileURL(modulePath).href);
const p = Presentation.create({ slideSize: { width: 1280, height: 736 } });
const s = p.slides.add();
const c = { bg:'#F0EBE3', navy:'#142F46', body:'#506A7B', teal:'#087F83', orange:'#D87523', line:'#CFDADF' };
s.background.fill = c.bg;
function box(x,y,w,h,fill) { return s.shapes.add({geometry:'rect', position:{left:x,top:y,width:w,height:h}, fill, line:{style:'solid',fill:'none',width:0}}); }
function text(t,x,y,w,h,pt,color,bold=false) {
  const z=s.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{style:'solid',fill:'none',width:0}});
  z.text=t;
  z.text.style={fontSize:`${pt}pt`,typeface:'Arial',color,bold,verticalAlignment:'middle',wrap:true};
  return z;
}
text('PITCH | SIMETRIO CAPITAL',50,24,430,24,10,c.teal,true);
text('Dificuldades técnicas',50,82,1100,54,32,c.navy,true);
const rows=[
  ['Meta de 25 imóveis','Na execução de 15/12, 13 imóveis foram confirmados e 164 ficaram em revisão. Faltaram evidências para atingir a meta.'],
  ['Triangulação de dados','Anúncio, edital e processo podem divergir em lote, fração e valor da última praça. A associação por imóvel exige conferência.'],
  ['Acesso às fontes','Bloqueios, CAPTCHA e autos restritos limitam consultas. A aplicação registra a pendência e a fonte consultada.'],
  ['Escala da coleta','Limites de páginas, PDFs e consultas podem encerrar a busca antes da meta. Priorizar candidatos pendentes ajuda a aproveitar o orçamento.'],
  ['Análise processual','Débito, penhora e recursos exigem atos e datas específicos. A IA ainda precisa de validação real para apoiar a síntese documental.']
];
rows.forEach(([title,body],i)=>{
  const y=166+i*82;
  text(String(i+1).padStart(2,'0'),56,y+8,54,55,14,c.orange,true);
  text(title,125,y+5,320,61,19,c.navy,true);
  text(body,462,y+4,699,64,15,c.body);
  box(115,y+77,1040,1,c.line);
});
box(40,685,1180,1,c.line);
text('Coletor de leilões judiciais em SP | Base da execução de 15 dez 2026',50,692,1050,25,9,c.body);
const root='C:\\projetos\\simetrio-teste-tecnico\\deliverables';
const pptx=await PresentationFile.exportPptx(p); await pptx.save(root+'\\dificuldades_tecnicas.pptx');
const png=await p.export({slide:s,format:'png',scale:2}); await fs.writeFile(root+'\\dificuldades_tecnicas.png',new Uint8Array(await png.arrayBuffer()));
