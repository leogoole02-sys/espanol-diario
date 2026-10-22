import {resolveGenerated} from './morphology';
export type Kind='conjugation'|'grammar'|'sentence';
export type Question={id:string;kind:Kind;topic:string;level:string;prompt:string;es?:string;answers:string[];hint:string;explanation:string;rule:string;subject?:string;forms?:string[];errors?:Record<string,string>;tense?:string;person?:number;lemma?:string;skills?:string[];difficulty?:number;mode?:'recognition'|'recall'|'context';choices?:string[]};
export const topics=['现在时','复合时态','过去虚拟式','过去时辨析','虚拟式用法','将来与条件','代词与介词','命令式','非人称形式'];
export const kindNames:Record<Kind,string>={conjugation:'动词变位',grammar:'语法语境',sentence:'造句 · 中译西'};
const persons=['yo','tú','él / ella / usted','nosotros','vosotros','ellos / ustedes'];
type Row=[string,string,string,string,string[],string[],string];
const rows:Row[]=[
['pres-tener','tener','Presente','现在时',['tengo','tienes','tiene','tenemos','tenéis','tienen'],[],'tener 的 yo 形式是 tengo；tú、él、ellos 发生词干变化，nosotros 和 vosotros 不变。'],
['pres-sentir','sentirse','Presente','现在时',['me siento','te sientes','se siente','nos sentimos','os sentís','se sienten'],[],'sentirse 要保留自复代词。现在时 e→ie 不发生在 nosotros 和 vosotros。'],
['pres-preferir','preferir','Presente','现在时',['prefiero','prefieres','prefiere','preferimos','preferís','prefieren'],[],'preferir 的 e→ie 发生在重读词干；preferimos、preferís 保留 e。'],
['pres-vestir','vestirse','Presente','现在时',['me visto','te vistes','se viste','nos vestimos','os vestís','se visten'],[],'vestirse 部分人称 e→i；nos vestimos、os vestís 保留 e，代词随人称变化。'],
['plus-salir','salir','Pluscuamperfecto','复合时态',['había salido','habías salido','había salido','habíamos salido','habíais salido','habían salido'],[],'过去完成时 = haber 的过去未完成时 + 过去分词。salir 的分词是 salido，不是 salito。'],
['plus-abrir','abrir','Pluscuamperfecto','复合时态',['había abierto','habías abierto','había abierto','habíamos abierto','habíais abierto','habían abierto'],[],'haber 随人称变化，过去分词保持 abierto；不是 abrido。'],
['perfect-hacer','hacer','Pretérito perfecto compuesto','复合时态',['he hecho','has hecho','ha hecho','hemos hecho','habéis hecho','han hecho'],[],'现在完成时 = haber 现在时 + hecho。助动词随人称变化，hecho 不变。'],
['perfect-volver','volver','Pretérito perfecto compuesto','复合时态',['he vuelto','has vuelto','ha vuelto','hemos vuelto','habéis vuelto','han vuelto'],[],'volver 的过去分词是不规则的 vuelto。不要写成 volvido。'],
['subpast-poder','poder','Imperfecto de subjuntivo','过去虚拟式',['pudiera','pudieras','pudiera','pudiéramos','pudierais','pudieran'],['pudiese','pudieses','pudiese','pudiésemos','pudieseis','pudiesen'],'从 pudieron 去掉 -ron，再加对应词尾；-ra 和 -se 两组都接受。pusiera 属于 poner，不是 poder。'],
['subpast-tener','tener','Imperfecto de subjuntivo','过去虚拟式',['tuviera','tuvieras','tuviera','tuviéramos','tuvierais','tuvieran'],['tuviese','tuvieses','tuviese','tuviésemos','tuvieseis','tuviesen'],'从 tuvieron 去掉 -ron 形成词干。nosotros 形式 tuviéramos / tuviésemos 必须有重音。'],
['subpast-viajar','viajar','Imperfecto de subjuntivo','过去虚拟式',['viajara','viajaras','viajara','viajáramos','viajarais','viajaran'],['viajase','viajases','viajase','viajásemos','viajaseis','viajasen'],'viajaron 去掉 -ron，再加词尾。nosotros 是 viajáramos / viajásemos，注意 á。'],
['subpres-ser','ser','Presente de subjuntivo','虚拟式用法',['sea','seas','sea','seamos','seáis','sean'],[],'ser 的现在虚拟式词干为 se-，vosotros 是 seáis。'],
['subpres-tener','tener','Presente de subjuntivo','虚拟式用法',['tenga','tengas','tenga','tengamos','tengáis','tengan'],[],'从 tengo 的 teng- 出发，加虚拟式词尾。tengáis 必须保留重音。'],
['future-venir','venir','Futuro simple','将来与条件',['vendré','vendrás','vendrá','vendremos','vendréis','vendrán'],[],'venir 的将来时词干是不规则的 vendr-，再加将来时词尾。'],
['cond-poder','poder','Condicional simple','将来与条件',['podría','podrías','podría','podríamos','podríais','podrían'],[],'poder 的条件式使用 podr-，所有人称的 -ía 都保留重音。']
];
export const conjugations:Question[]=rows.flatMap(([id,verb,tense,topic,forms,alt,rule])=>forms.map((answer,i)=>({id:`${id}-${i}`,kind:'conjugation' as const,topic,level:['过去虚拟式','虚拟式用法'].includes(topic)?'B1–B2':'A2–B1',prompt:verb,es:`${tense} · ${persons[i]}`,answers:[answer,...(alt[i]?[alt[i]]:[])],hint:topic==='复合时态'?'先确认 haber 的时态、人称，再写过去分词。':topic==='过去虚拟式'?'从简单过去时 ellos 的形式出发，去掉 -ron。':'先看清人称，再考虑词干、词尾和重音。',explanation:rule,rule,subject:persons[i],forms:[...forms,...alt]})));
const g=(id:string,topic:string,prompt:string,es:string,answers:string[],rule:string,hint:string):Question=>({id,kind:'grammar',topic,level:'B1–B2',prompt,es,answers,rule,explanation:rule,hint});
const grammar:Question[]=[
g('g-si-tener','过去虚拟式','填入 tener，表示现在不真实的假设。','Si yo ____ más tiempo, viajaría más.',['tuviera','tuviese'],'现在不真实的假设常用 si + 过去虚拟式，主句用条件式。这里不能用 tendría。','主句 viajaría 给出假设线索。'),
g('g-si-poder','过去虚拟式','填入 poder 的恰当形式。','Si ellos ____ venir, nos ayudarían.',['pudieran','pudiesen'],'ellos 对应复数 pudieran / pudiesen；不是单数 pudiera，也不是 poner 的 pusieran。','先看 ellos，再看 ayudarían。'),
g('g-wish','过去虚拟式','填入 estar，希望你现在在这里。（假定你不在）','Ojalá ____ aquí conmigo ahora. (tú)',['estuvieras','estuvieses'],'用过去虚拟式表达与现在现实有距离的愿望，tú 是 estuvieras / estuvieses。','这里假定对方现在不在。'),
g('g-before','复合时态','填入 salir，强调到达之前已经离开。','Cuando llegué, vosotros ya ____ .',['habíais salido'],'以 llegué 为过去参照点，更早完成的动作使用过去完成时 habíais salido。','先发生的那个过去动作用什么？'),
g('g-never','复合时态','填入 ver，表达过去某时之前从未看过。','Antes de aquel viaje, nunca ____ el mar. (yo)',['había visto'],'以过去那次旅行作参照，之前没看过海：había visto。ver 的分词是 visto。','haber 的过去未完成时 + 不规则分词。'),
g('g-hope','虚拟式用法','填入 tener。','Espero que vosotros ____ un buen día.',['tengáis'],'希望别人发生某事：espero que + 虚拟式。vosotros 是 tengáis。','espero que 表达愿望。'),
g('g-doubt','虚拟式用法','填入 ser。','No creo que eso ____ verdad.',['sea'],'否定的 no creo que 在这里引出未被说话人肯定的内容，用虚拟式 sea。','留意 no creo que。'),
g('g-future-cuando','虚拟式用法','填入 llegar，指将来尚未发生的到达。','Te llamaré cuando ____ a casa. (yo)',['llegue'],'cuando 引导将来尚未发生的时间从句时，用现在虚拟式：cuando llegue。','主句 llamaré 指向将来。'),
g('g-child','过去时辨析','填入 ser，描述童年的背景。','Cuando ____ pequeño, vivía en Qingdao. (yo)',['era'],'描述过去的状态和背景用 imperfecto：era pequeño。','这是背景状态。'),
g('g-yesterday','过去时辨析','填入 ir，表示昨天一次已完成的行动。','Ayer ____ a la universidad. (yo)',['fui'],'ayer 的一次完成行动用 indefinido：fui。','时间范围已结束，动作作为整体叙述。'),
g('g-interrupt','过去时辨析','填入 estudiar，描述电话响起时正在进行的背景。','Yo ____ cuando sonó el teléfono.',['estudiaba','estaba estudiando'],'持续的背景可用 estudiaba，也可用 estaba estudiando；sonó 是打断它的事件。','区分背景和突然发生的事件。'),
g('g-everyday','过去时辨析','填入 levantarse，表示过去的习惯。','Antes, nosotros ____ a las siete todos los días.',['nos levantábamos'],'过去反复发生的习惯用 imperfecto，且保留 nos。levantábamos 的 á 不能漏。','todos los días 表示反复发生。'),
g('g-polite','将来与条件','填入 poder，用条件式委婉提出请求。','¿____ ayudarme un momento? (tú)',['podrías'],'条件式 podrías 让请求更委婉。tú 对应 -ías。','使用 poder 的条件式。'),
g('g-future','将来与条件','填入 tener，使用简单将来时。','Mañana ____ una reunión. (nosotros)',['tendremos'],'tener 将来时使用 tendr-，nosotros 是 tendremos。','不是 teneremos。'),
g('g-se-lo','代词与介词','填入两个代词，代替“给 Ana 那本书”。','¿Le has dado el libro a Ana? Sí, ya ____ he dado.',['se lo'],'le / les 遇到 lo / la / los / las 变成 se，因此是 se lo。','le + lo 会发生变化。'),
g('g-por','代词与介词','填入 por 或 para，表达目的。','Estudio español ____ trabajar en España.',['para'],'para + 不定式表达目的：为了在西班牙工作。','问的是“为了什么”。'),
g('g-since','代词与介词','填入表示“从……起”的介词。','Vivo en Barcelona ____ septiembre.',['desde'],'desde + 起始时间：desde septiembre = 从九月起。','后面是开始的时间点。'),
g('g-neg-command','虚拟式用法','填入 ir，组成 tú 的否定命令。','No ____ tan deprisa.',['vayas'],'tú 的否定命令用现在虚拟式：no vayas。','不要用肯定命令 ve。')
];
const s=(id:string,topic:string,prompt:string,answers:string[],rule:string,hint:string,errors?:Record<string,string>):Question=>({id,kind:'sentence',topic,level:'B1–B2',prompt,answers,rule,explanation:rule,hint,errors});
const sentences:Question[]=[
s('s-si','过去虚拟式','如果我有更多时间，我会多旅行。',['Si tuviera más tiempo, viajaría más.','Si tuviese más tiempo, viajaría más.','Si yo tuviera más tiempo, viajaría más.','Si yo tuviese más tiempo, viajaría más.'],'si + 过去虚拟式，主句使用条件式。-ra / -se 都是合法答案。','用 si + tener 的过去虚拟式。',{'si tendría':'这个现在不真实的假设中，si 从句用 tuviera / tuviese；条件式用在主句。'}),
s('s-arrive','复合时态','我到的时候，他们已经离开了。',['Cuando llegué, ya se habían ido.','Cuando llegué, ellos ya se habían ido.','Cuando llegué, ya habían salido.','Cuando llegué, ellos ya habían salido.'],'先离开，后到达。离开要用过去完成时 habían salido / se habían ido。','llegar 用简单过去时；更早发生的离开用过去完成时。',{'habían salito':'salir 的过去分词是 salido，不是 salito。','habían salieron':'haber 后接过去分词 salido，不能接 salieron。'}),
s('s-hope','虚拟式用法','我希望你们明天能来。（用 vosotros 和 poder）',['Espero que podáis venir mañana.','Espero que vosotros podáis venir mañana.'],'espero que 表达对他人的愿望，使用 podáis；vosotros 不应写成 puedan。','espero que + poder 现在虚拟式。',{'podéis':'这里表达希望，espero que 后用虚拟式 podáis，而非陈述式 podéis。','puedan':'题目指定 vosotros，应使用 podáis。'}),
s('s-child','过去时辨析','小时候，我每年夏天都去海边。（用 ir）',['De pequeño, iba a la playa todos los veranos.','De pequeña, iba a la playa todos los veranos.','Cuando era pequeño, iba a la playa todos los veranos.','Cuando era pequeña, iba a la playa todos los veranos.'],'过去反复发生的习惯用 iba，童年背景用 era。','每年夏天提示过去的习惯。'),
s('s-request','将来与条件','你能帮我一下吗？（用 poder 的条件式，tú）',['¿Podrías ayudarme un momento?','¿Me podrías ayudar un momento?','¿Podrías ayudarme?','¿Me podrías ayudar?'],'podrías 是 tú 的条件式。代词可放在变位动词前，或接在不定式后。','可用 ayudarme / me podrías ayudar。'),
s('s-cuando','虚拟式用法','我到家后会给你打电话。（用 cuando 和 llamar）',['Te llamaré cuando llegue a casa.','Cuando llegue a casa, te llamaré.'],'将来尚未发生的 cuando 时间从句用现在虚拟式 llegue。','主句用将来时，cuando 从句用现在虚拟式。',{'cuando llegaré':'cuando 引导将来时间从句，这里用 llegue，不用 llegaré。','cuando llego':'说的是将来尚未发生的到达，这里用 llegue。'}),
s('s-barcelona','代词与介词','我从九月起就住在巴塞罗那。',['Vivo en Barcelona desde septiembre.','Desde septiembre vivo en Barcelona.'],'从过去开始并持续至今，可以用现在时 vivo + desde + 起始点。','从……起 = desde。'),
s('s-finished','复合时态','会议开始之前，我们已经完成了工作。',['Antes de que empezara la reunión, ya habíamos terminado el trabajo.','Antes de que empezase la reunión, ya habíamos terminado el trabajo.','Ya habíamos terminado el trabajo antes de que empezara la reunión.','Ya habíamos terminado el trabajo antes de que empezase la reunión.'],'工作早于会议开始完成：habíamos terminado；antes de que + 虚拟式。','两个重点：habíamos terminado；antes de que + 过去虚拟式。'),
s('s-wish','过去虚拟式','但愿你现在在这里。（tú，用 ojalá；假定你不在）',['Ojalá estuvieras aquí ahora.','Ojalá estuvieses aquí ahora.','Ojalá estuvieras aquí.','Ojalá estuvieses aquí.'],'过去虚拟式表达与现在现实有距离的愿望。','estar → estuvieron → estuviera。'),
s('s-book','代词与介词','我已经把它给她了。（它指 el libro，用代词）',['Ya se lo he dado.','Se lo he dado ya.'],'le + lo 变成 se lo；现在完成时为 he dado。','先处理 le + lo，再写现在完成时。',{'le lo':'le 与 lo 连用时要变成 se lo。'}),
s('s-believe','虚拟式用法','我不认为这是真的。（用 no creer que）',['No creo que sea verdad.','No creo que esto sea verdad.','No creo que eso sea verdad.'],'no creo que 后在这里用虚拟式 sea。','ser 的现在虚拟式：sea。',{'es verdad':'这里 no creo que 后用 sea verdad。'}),
s('s-study','代词与介词','我学西班牙语是为了在西班牙工作。',['Estudio español para trabajar en España.','Aprendo español para trabajar en España.'],'para + 不定式表达目的。español 和 España 的 ñ 是字母本身。','为了做某事：para + 不定式。')
];
export const questions:Question[]=[...conjugations,...grammar,...sentences];
class Registry extends Map<string,Question>{get(id:string):Question|undefined{const saved=super.get(id);if(saved)return saved;const q=resolveGenerated(id);if(q&&q.id!==id)return undefined;if(q){if(this.size>2500){for(const key of this.keys())if(key.startsWith('c~')||key.startsWith('x~')){this.delete(key);break}}this.set(id,q)}return q}has(id:string){return !!this.get(id)}}
export const questionById=new Registry(questions.map(q=>[q.id,q]));
export const DATA_VERSION='2026-10-20.2';
