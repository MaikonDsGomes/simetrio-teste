from pathlib import Path
import xml.etree.ElementTree as ET
from html import escape

OUT=Path(__file__).parent
W,H=2500,980
lanes=[('lane_user','Usuário / Agenda',0,145),('lane_ui','Front-end Simetrio',145,175),('lane_api','API + Banco + Fila',320,180),('lane_worker','Worker / Pipeline',500,190),('lane_ms','Microsoft 365',690,150),('lane_logs','Logs operacionais',840,110)]
nodes={
 'start_user':('start','Iniciar coleta\nno front-end',100,54,100,54,'lane_user'),
 'start_timer':('timer','Agenda seg–sex\n07h30',100,102,100,54,'lane_user'),
 'join':('gateway','',260,340,64,64,'lane_api'),
 'auth':('task','Validar sessão\ne permissão',365,340,180,70,'lane_api'),
 'idem':('gateway','Repetição\nda chamada?',590,340,70,70,'lane_api'),
 'existing':('task','Retornar execução\nexistente',710,325,180,65,'lane_api'),
 'create':('task','Criar execução\ne registrar pedido',710,420,180,65,'lane_api'),
 'queue':('task','Enfileirar tarefa\nRedis / Celery',945,420,175,65,'lane_api'),
 'accepted':('task','Responder 202\n+ run_id',1165,420,160,65,'lane_api'),
 'poll':('task','Consultar status\ne histórico',1390,165,180,65,'lane_ui'),
 'collect':('task','Coletar fontes\ne documentos',1170,548,180,70,'lane_worker'),
 'qualify':('task','Cruzar e aplicar\ncritérios',1400,548,180,70,'lane_worker'),
 'classify':('task','Mapear • Revisar\n• Descartar',1630,548,180,70,'lane_worker'),
 'files':('task','Gerar XLSX, PDFs\ne evidências',1855,548,185,70,'lane_worker'),
 'microsoft':('gateway','Conta MS\nconectada?',2075,548,74,74,'lane_worker'),
 'upload':('task','Salvar arquivos\nno OneDrive',2195,710,170,65,'lane_ms'),
 'email':('gateway','Notificar\npor e-mail?',2195,548,74,74,'lane_worker'),
 'send':('task','Enviar links via\nMicrosoft Graph',2310,735,165,65,'lane_ms'),
 'local':('task','Manter entrega\nlocal / pendente',2190,600,175,60,'lane_worker'),
 'update':('task','Atualizar status\ne contagens',2310,340,165,65,'lane_api'),
 'details':('task','Exibir resumo, imóveis,\narquivos e pendências',2310,175,165,76,'lane_ui'),
 'end':('end','Execução\nconsultável',2450,180,48,48,'lane_ui'),
 'log':('task','Gravar JSONL diário\nrequest_id • user_id • run_id',1010,870,310,60,'lane_logs'),
}
edges=[('start_user','join',''),('start_timer','join',''),('join','auth',''),('auth','idem',''),('idem','existing','Sim'),('idem','create','Não'),('existing','poll',''),('create','queue',''),('queue','accepted',''),('accepted','collect',''),('collect','qualify',''),('qualify','classify',''),('classify','files',''),('files','microsoft',''),('microsoft','upload','Sim'),('microsoft','local','Não'),('upload','email',''),('local','update',''),('email','send','Sim'),('email','update','Não'),('send','update',''),('update','poll',''),('poll','details',''),('details','end','')]

def svg():
 s=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><rect width="100%" height="100%" fill="#f7f8fc"/><style>text{{font-family:Arial,sans-serif;fill:#132b4a}} .lane{{fill:#fff;stroke:#cbd5e1}} .task{{fill:#fff;stroke:#334a78;stroke-width:2}} .ui{{fill:#eeefff;stroke:#42409a;stroke-width:2}} .ms{{fill:#eff8f4;stroke:#18825f;stroke-width:2}} .edge{{fill:none;stroke:#425773;stroke-width:2;marker-end:url(#arrow)}} .event{{fill:#fff;stroke:#167d82;stroke-width:3}} .gateway{{fill:#fff8e8;stroke:#d97925;stroke-width:2}}</style><defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="9" refY="3" orient="auto"><path d="M0,0 L0,6 L9,3 z" fill="#425773"/></marker></defs><text x="48" y="40" font-size="27" font-weight="700">BPMN | Fluxo da aplicação Simetrio Capital</text>']
 for _,name,y,h in lanes:
  s.append(f'<rect class="lane" x="30" y="{y+48}" width="2440" height="{h-4}" rx="8"/><text x="44" y="{y+82}" font-size="17" font-weight="700">{escape(name)}</text>')
 # connectors with elbow routing by midpoint; manual routes tailored for primary process
 routes={('start_user','join'):[(200,81),(260,81)],('start_timer','join'):[(200,129),(230,129),(230,108),(260,108)],('join','auth'):[(324,108),(345,108),(345,90),(365,90)],('auth','idem'):[(545,90),(590,90)],('idem','existing'):[(660,93),(685,93),(685,55),(710,55)],('idem','create'):[(660,93),(685,93),(685,145),(710,145)],('create','queue'):[(890,145),(945,145)],('queue','accepted'):[(1120,145),(1165,145)],('accepted','collect'):[(1325,145),(1375,145),(1375,525),(1170,525),(1170,548)],('collect','qualify'):[(1350,583),(1400,583)],('qualify','classify'):[(1580,583),(1630,583)],('classify','files'):[(1810,583),(1855,583)],('files','microsoft'):[(2040,583),(2075,583)],('microsoft','upload'):[(2112,622),(2112,742),(2195,742)],('microsoft','local'):[(2112,622),(2112,630),(2190,630)],('upload','email'):[(2270,742),(2295,742),(2295,585),(2269,585)],('email','send'):[(2269,585),(2290,585),(2290,767),(2310,767)],('email','update'):[(2269,585),(2310,585)],('send','update'):[(2392,735),(2400,735),(2400,620),(2392,620)],('local','update'):[(2365,630),(2380,630),(2380,613),(2392,613)],('update','poll'):[(2310,580),(2240,580),(2240,208),(1570,208)],('poll','details'):[(1570,197),(2310,197)],('details','end'):[(2475,213),(2475,204)]}
 for a,b,label in edges:
  _,_,x,y,w,h,_=nodes[a]; _,_,x2,y2,w2,h2,_=nodes[b]; pts=routes.get((a,b),[(x+w,y+h/2),(x2,y2+h2/2)])
  s.append('<polyline class="edge" points="'+' '.join(f'{px},{py+48}' for px,py in pts)+'"/>')
  if label:s.append(f'<text x="{pts[0][0]+4}" y="{pts[0][1]+42}" font-size="13">{label}</text>')
 for id,(kind,label,x,y,w,h,lane) in nodes.items():
  y+=48
  if kind=='task':
   cls='ui' if lane=='lane_ui' else ('ms' if lane=='lane_ms' else 'task')
   s.append(f'<rect class="{cls}" x="{x}" y="{y}" width="{w}" height="{h}" rx="12"/>')
  elif kind=='gateway':s.append(f'<polygon class="gateway" points="{x+w/2},{y} {x+w},{y+h/2} {x+w/2},{y+h} {x},{y+h/2}"/>')
  else:s.append(f'<circle class="event" cx="{x+w/2}" cy="{y+h/2}" r="{min(w,h)/2-3}"/>')
  if label:
   lines=label.split('\n'); fs=13 if len(lines)>1 else 14; start=y+h/2-(len(lines)-1)*8
   s.append(f'<text x="{x+w/2}" y="{start}" text-anchor="middle" font-size="{fs}" font-weight="600">'+''.join(f'<tspan x="{x+w/2}" dy="{0 if i==0 else 17}">{escape(t)}</tspan>' for i,t in enumerate(lines))+'</text>')
 s.append('<text x="32" y="966" font-size="13" fill="#59677a">Atualização da interface: resumo, imóvel, arquivos, pendências, status da notificação e retry de entrega quando disponível.</text></svg>')
 return ''.join(s)

# BPMN 2.0 model with lanes, events, gateways, tasks, sequence flows and diagram interchange.
ET.register_namespace('bpmn','http://www.omg.org/spec/BPMN/20100524/MODEL'); ET.register_namespace('bpmndi','http://www.omg.org/spec/BPMN/20100524/DI'); ET.register_namespace('dc','http://www.omg.org/spec/DD/20100524/DC'); ET.register_namespace('di','http://www.omg.org/spec/DD/20100524/DI')
ns='{http://www.omg.org/spec/BPMN/20100524/MODEL}'; di='{http://www.omg.org/spec/BPMN/20100524/DI}'; dc='{http://www.omg.org/spec/DD/20100524/DC}'; did='{http://www.omg.org/spec/BPMN/20100524/DI}'
defs=ET.Element(ns+'definitions',{'id':'Defs_Simetrio','targetNamespace':'http://bpmn.io/schema/bpmn','exporter':'bpmn-js compatible','exporterVersion':'1.0'})
proc=ET.SubElement(defs,ns+'process',{'id':'Process_Coleta','name':'Coleta de imóveis judiciais','isExecutable':'false'})
laneSet=ET.SubElement(proc,ns+'laneSet',{'id':'LaneSet_1'})
for lid,name,_,_ in lanes:
 lane=ET.SubElement(laneSet,ns+'lane',{'id':lid,'name':name})
 for nid,v in nodes.items():
  if v[6]==lid: ET.SubElement(lane,ns+'flowNodeRef').text=nid
for nid,(kind,name,x,y,w,h,lid) in nodes.items():
 tag={'task':'task','gateway':'exclusiveGateway','start':'startEvent','timer':'startEvent','end':'endEvent'}[kind]
 attrs={'id':nid,'name':name.replace('\n',' ')}
 if kind=='gateway':attrs['gatewayDirection']='Diverging' if nid in {'idem','microsoft','email'} else 'Unspecified'
 el=ET.SubElement(proc,ns+tag,attrs)
 if kind=='timer':ET.SubElement(el,ns+'timerEventDefinition')
for i,(a,b,label) in enumerate(edges): ET.SubElement(proc,ns+'sequenceFlow',{'id':f'Flow_{i+1}','sourceRef':a,'targetRef':b,'name':label})
diagram=ET.SubElement(defs,did+'BPMNDiagram',{'id':'Diagram_1'}); plane=ET.SubElement(diagram,did+'BPMNPlane',{'id':'Plane_1','bpmnElement':'Process_Coleta'})
for lid,name,ly,lh in lanes:
 sh=ET.SubElement(plane,did+'BPMNShape',{'id':f'Shape_{lid}','bpmnElement':lid,'isHorizontal':'true'}); ET.SubElement(sh,dc+'Bounds',{'x':'30','y':str(ly+48),'width':'2440','height':str(lh-4)})
for nid,(kind,name,x,y,w,h,lid) in nodes.items():
 sh=ET.SubElement(plane,did+'BPMNShape',{'id':f'Shape_{nid}','bpmnElement':nid}); ET.SubElement(sh,dc+'Bounds',{'x':str(x),'y':str(y+48),'width':str(w),'height':str(h)})
for i,(a,b,label) in enumerate(edges):
 e=ET.SubElement(plane,did+'BPMNEdge',{'id':f'Edge_Flow_{i+1}','bpmnElement':f'Flow_{i+1}'})
 _,_,ax,ay,aw,ah,_=nodes[a]; _,_,bx,by,bw,bh,_=nodes[b]
 pts=[(ax+aw,ay+ah/2),(bx,by+bh/2)]
 for px,py in pts: ET.SubElement(e,did+'waypoint',{'x':str(px),'y':str(py+48)})
ET.indent(defs,space='  ')
(OUT/'fluxo_simetrio.bpmn').write_bytes(ET.tostring(defs,encoding='utf-8',xml_declaration=True))
(OUT/'fluxo_simetrio.svg').write_text(svg(),encoding='utf-8')
