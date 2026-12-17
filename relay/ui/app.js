'use strict';
const $=id=>document.getElementById(id);
const token=document.querySelector('meta[name=relay]').content;
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icons={
 box:'M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10 M7.5 4.5l9 5',
 home:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 history:'M3 11a9 9 0 1 1 2 7 M3 4v7h6 M12 7v5l3 2',
 chip:'M5 5h14v14H5z M9 9h6v6H9z M9 2v3 M15 2v3 M2 9h3 M2 15h3 M9 19v3 M15 19v3 M19 9h3 M19 15h3',
 plus:'M5 12h14M12 5v14',help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M9.4 9a2.7 2.7 0 1 1 4.2 2.4L12 13v1 M12 17h.1',
 arrow:'M4 12h16 M14 6l6 6-6 6',next:'M9 6l6 6-6 6',back:'M20 12H4m6-6-6 6 6 6',
 settings:'M3 7h5m4 0h9M3 17h9m4 0h5M8 5h4v4H8z M12 15h4v4h-4z',
 git:'M6 3v12m3 3a3 3 0 1 1-6 0 3 3 0 1 1 6 0 M21 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0 M18 9c0 7-12 2-12 6',
 folder:'M3 5h6l2 2h10v12H3z M3 10h18',down:'M6 9l6 6 6-6',
 filter:'M3 5h18M6 12h12M9 19h6',search:'M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0 M15 15l6 6',
 fault:'M9 4l1 2m4 0 1-2M6 14v-2a6 6 0 0 1 12 0v2a6 6 0 1 1-12 0 M6 10h-3l-1-2 M18 10h3l1-2 M3 14h3m12 0h3 M6 18l-3 2m15-2 3 2M12 12v7',
 tick:'M5 12l4 4L19 6',x:'M6 6l12 12 M6 18 18 6',
 server:'M3 4h18v6H3zM3 14h18v6H3zM6 7h1 M6 17h1',
 lock:'M5 10h14v11H5z M8 10V7a4 4 0 0 1 8 0v3 M12 14v3',
 play:'M6 4l13 8-13 8z',cloud:'M6 18a4 4 0 0 1-1-8 7 7 0 0 1 13.7 0A4 4 0 0 1 18 18z',
 file:'M5 3h9l5 5v13H5z M14 3v6h5M9 13h6m-6 4h4',download:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
 code:'M8 6l-6 6 6 6M16 6l6 6-6 6m-3-14-2 16',menu:'M4 6h16M4 12h16M4 18h16',
 key:'M15 13a6 6 0 1 0-4-4L3 17v4h4v-3h3v-3zM17 7h.2',
 info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 11v6m0-10h.01'
};
const i=(id,n=18)=>'<svg aria-hidden="true" width="'+n+'" height="'+n+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+icons[id]+'"/></svg>';
const btn=(act,label,cls='',attr='')=>'<button type="button" data-act="'+act+'" class="'+cls+'" '+attr+'>'+label+'</button>';
const badges={passed:'验收通过',failed:'未通过',cancelled:'已取消',running:'进行中',unverified:'检查通过 · 待核实'};
const modes={format:'本地格式复查',recover:'继续验收',sample:'示例记录',offline:'离线演示',online:'在线模型',verify:'独立复验'};
const stageNames={start:'准备仓库',snapshot:'创建快照',clarify:'需求澄清',requirements:'确认需求',plan:'开发方案',test_design:'设计验收用例',implement:'生成改动',repair:'修复代码',apply:'检查权限',review:'审阅补丁',check:'运行验收',baseline_check:'基线对照',verify:'核对记录',finish:'复核仓库',done:'交付完成'};
const notice=(s)=>{clearTimeout(notice.timer);$('toast').hidden=false;$('toast').textContent=s;notice.timer=setTimeout(()=>$('toast').hidden=true,4300)};
const localAddress=typeof location==='undefined'?'本机':location.host;
function linkState(message=''){
 const banner=$('connection');
 if(banner){banner.hidden=!message;banner.textContent=message}
 const local=$('serviceLabel');
 if(local)local.textContent=message?'本地连接异常':'本地服务';
 const indicator=$('serviceIndicator');
 if(indicator)indicator.className='dot '+(message?'failed':'passed')
}
async function localRequest(path,options){
 let response;
 try{
   response=await fetch(path,options);
 }catch(err){
   const message='联系不上本机工作台 '+localAddress+'。请保持终端开启；若已关闭，重新双击“启动工作台.cmd”，使用新打开的页面。';
   linkState(message);throw Error(message)
 }
 if(response.status===403){
   const message='工作台会话已失效，请刷新页面。如果服务已重启，请在新页面重新连接模型。';
   linkState(message);throw Error(message)
 }
 linkState();return response
}
async function api(path,data){
 const r=await localRequest('/api/'+path,{method:data?'POST':'GET',headers:{'X-Relay':token,'Content-Type':'application/json'},body:data?JSON.stringify(data):undefined});
 let v;try{v=await r.json()}catch{throw Error('本机服务响应不完整，请检查终端并刷新页面。')} if(!r.ok)throw Error(v.error||'请求失败');return v
}
let state,mode='online',kind='project',view='home',task=null,timeout=60,repairs=1,image='',draft='',timer,filter='all',query='';
const status=s=>'<span class="status '+s+'"><b></b>'+esc(badges[s]||s)+'</span>';
const dot=s=>'<em class="dot '+s+'"></em>';
const when=t=>new Date(t*1000).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false});
const repoName=k=>k==='custom'?state.custom.repo.split(/[\\/]/).pop():(k==='search'?'Pocket List Search':'Pocket List');
const title=t=>t.kind==='repair_demo'?'回放失败与修复':t.id==='repaired'?'修复未完成任务的筛选逻辑':t.kind==='fault'?'复现筛选结果错误':t.need;
const openBtn=(t,cls='')=>btn('task',dot(t.status)+'<span>'+esc(title(t))+'</span>',cls,'data-id="'+t.id+'"');
function frame(){
 $('side').innerHTML='<div class="logo"><svg viewBox="0 0 38 38" width="34" height="34" fill="none"><rect width="38" height="38" rx="11" fill="#6152e7"/><path d="M7 12h9l6 7-6 7H7l6-7z" fill="white"/><path d="m19 12 6 7-6 7h6l6-7-6-7z" fill="#c5baff"/></svg>Relay</div>'+
 '<nav>'+btn('home',i('home')+'交付工作台',view==='home'?'active':'')+btn('repository',i('folder')+'项目管理')+btn('history',i('history')+'交付记录',view==='history'?'active':'')+btn('settings',i('chip')+'模型设置')+'</nav>'+
 '<div class="recent"><label>最近任务</label>'+state.tasks.filter(t=>t.mode!=='sample').slice(0,5).map(t=>openBtn(t,task?.id===t.id&&view==='task'?'selected':'')).join('')+'</div>'+
 '<div class="sidefoot">'+btn('help',i('help')+'使用指南')+'<div class="local">'+i('server',19)+'<div><span id="serviceLabel">'+(token==='preview'?'离线预览':'本地服务')+'</span><small>'+esc(token==='preview'?'仅浏览交付存档':localAddress)+'</small></div><em id="serviceIndicator" class="dot passed"></em></div></div>';
 $('top').innerHTML='<div class="crumb">'+btn('menu',i('menu'),'icon burger','aria-label="导航"')+'<span>工作空间</span>'+i('next',14)+'<b>'+({home:'交付工作台',history:'交付记录',task:'任务详情'}[view])+'</b></div><div class="tools">'+btn('settings',i('chip',16)+esc(state.config?.model||'配置模型')+(state.config?dot('passed'):'') ,'light')+btn('help',i('help',19),'icon','aria-label="使用指南"')+'</div>';
}
function taskRows(tasks){
 return '<div class="rows">'+tasks.map(t=>btn('task','<span class="rowtitle"><span class="tiny '+t.kind+'">'+i(icons[t.kind]?t.kind:'git',16)+'</span><span>'+esc(title(t))+'</span></span><span class="origin">'+esc(t.project||modes[t.mode])+'</span>'+status(t.status)+'<time>'+esc(when(t.created))+'</time>'+i('next',15),'row','data-id="'+t.id+'"')).join('')+(tasks.length?'':'<p class="empty">没有符合条件的记录</p>')+'</div>'
}
let practiceRules=false,profile='',pid='',unitTests=false,folderAction='',pending=null,sourceTask=null;
let loadGeneration=0;
const project=()=>state.projects.find(p=>p.id===pid);
const projectTitle=t=>t.project||repoName(t.kind);
const projectApi=(name,body)=>api('projects/'+name,body);
const bytes=n=>n<1024?n+' B':(n/1024).toFixed(1)+' KB';
const draftWarning=()=>'<label class="consent"><input type="checkbox" id="acceptDraft"><span>我已审阅代码，理解基础检查不代表功能验收，仅保存为开发版本。</span></label>';
function projectActions(){
 return '<div class="projectActions">'+btn('import',i('folder',16)+'打开本地项目','light')+btn('new',i('plus',17)+'新建项目','primary')+'</div>'
}
function demos(){
 const cards=[['search','成功交付','关键词搜索 · 审阅与验收'],['fault','验收失败','筛选错误 · 定位失败断言'],['repair_demo','失败自动修复','两版补丁 · 两次确认']];
 const records='<section class="apiRecords"><b>真实模型记录</b><span>DeepSeek Flash · 只读存档</span><a target="_blank" rel="noopener" href="/reports/success.html">库存交付成功 ↗</a><a target="_blank" rel="noopener" href="/reports/failure.html">方案校验失败 ↗</a><a target="_blank" rel="noopener" href="/reports/line-endings.html">换行故障与恢复 ↗</a></section>';
 return records+'<section class="demoStrip"><div><b>离线演示</b><small>每次新建 Git 副本，回放模型回复并实际运行测试</small></div><div class="demoGrid">'+cards.map(([id,label,hint])=>btn('demo','<strong>'+label+'</strong><small>'+hint+'</small>','demoCard','data-kind="'+id+'"')).join('')+'</div></section>'
}
function home(){
 clearTimeout(timer);view='home';task=null;frame();
 const chosen=project(),active=state.tasks.find(t=>!t.done);
 const alert=active?'<div class="alert">有任务正在执行或等待确认。'+btn('task','继续任务 '+i('arrow',15),'link','data-id="'+active.id+'"')+'</div>':'';
 const history=state.tasks.filter(t=>chosen?t.pid===pid:t.mode!=='sample');
 const head='<section class="heading"><div><h1>'+(chosen?'项目工作台':'我的项目')+'</h1><p>'+(chosen?'从当前提交开始开发，审阅后再保存到本地。':'从零创建项目，或选择电脑上的文件夹。')+'</p></div>'+projectActions()+'</section>';
 const mine=state.projects.map(p=>btn('select-project',i('folder',19)+'<span><b>'+esc(p.name)+'</b><small>'+esc(p.path)+'</small></span>'+i('next',16),'repoItem','data-pid="'+p.id+'"')).join('');
 const extra=state.custom?btn('repo',i('git')+'<span>启动时授权的仓库<small>'+esc(state.custom.repo)+'</small></span>'+i('next',16),'repoItem','data-kind="custom"'):'';
 if(!chosen&&kind!=='custom'){
   $('page').innerHTML=head+alert+(active?'':demos())+(mine||extra?'<section class="panel">'+mine+extra+'</section>':
    '<section class="panel welcome"><div class="welcomeIcon">'+i('git',31)+'</div><h2>选择第一个项目</h2><p>新项目会自动建立 Git 版本。导入已有目录时，先预览文件再确认。</p><div class="welcomeFlow"><span>01　选择目录</span>'+i('next',14)+'<span>02　描述需求</span>'+i('next',14)+'<span>03　保存版本</span></div></section>')+
    '<section class="split"><h2>交付记录</h2>'+btn('history','全部记录 '+i('arrow',14),'link')+'</section>'+
    (history.length?taskRows(history.slice(0,4)):'<div class="note">'+i('history')+'还没有本地任务。可以从历史记录中选择已完成的结果，另存为新项目。'+btn('history','查看记录','link')+'</div>');
   return
 }
 const name=chosen?.name||repoName(kind),base=(chosen?state.profiles?.[pid]:state.custom)?.base;
 $('page').innerHTML=head+alert+(active?'':demos())+
 '<section class="composer"><div class="repo">'+btn('repository',i('folder',17)+esc(name)+i('down',14),'repoBtn')+
 '<span id="branch" class="branch">'+i('git',15)+'本地 Git</span><span class="safe">'+i('lock',14)+'独立副本</span></div>'+
 '<textarea id="need" aria-label="需求描述" maxlength="2900" placeholder="描述想实现的项目，或告诉 Relay 要在当前版本上改什么…">'+esc(draft)+'</textarea>'+
 (base?'<label class="consent"><input type="checkbox" id="fresh"><span>从练习初始版本 '+esc(base.slice(0,8))+' 创建临时副本，保留现有提交。结果可另存。</span></label>':'')+
 '<div class="composerFoot">'+btn('options',i('settings',16)+'验收设置','soft')+'<span class="hint">'+(state.config?'发送前需确认':'尚未连接模型')+'</span>'+
 btn(active?'task':'start',(active?'继续当前任务':!state.config?'连接模型':'开始交付')+i('arrow',17),'primary',active?'data-id="'+active.id+'"':'')+'</div></section>'+
 (chosen?'<section class="split"><h2>项目文件</h2>'+btn('refreshFiles',i('history',15)+'刷新','link')+'</section><div id="files"></div>':'<p class="scope-help">此仓库使用启动参数指定的检查。若要保存本地版本，请通过“打开本地项目”登记。</p>')+
 '<section class="split"><h2>最近交付</h2>'+btn('history','全部记录 '+i('arrow',14),'link')+'</section>'+taskRows(history.slice(0,5));
 $('need').oninput=e=>draft=e.target.value;
 if(chosen)loadFiles()
}
async function loadFiles(){
 const gen=++loadGeneration, current=pid;
 const box=$('files');box.innerHTML='<div class="note">正在读取已提交的文件…</div>';
 try{
   const data=await projectApi('files',{pid});
   if(gen!==loadGeneration||view!=='home'||pid!==current)return;
   $('branch').innerHTML=i('git',15)+esc(data.branch||'分离 HEAD')+' · '+esc(data.head.slice(0,8));
   box.innerHTML=(data.dirty?'<div class="alert">存在未提交或未跟踪的改动。下方展示上次提交，请先自行提交或妥善保存改动，再开始开发。</div>':'')+
    '<section class="filebox"><div class="fileHeader"><div><b>Git 已提交 · '+data.files.length+' 个文件</b><small>'+esc(project().path)+'</small></div><input id="findFile" placeholder="按文件名搜索" aria-label="按文件名搜索"></div><div class="fileList" id="fileList"></div></section>';
   const render=()=>{
     const q=$('findFile').value.toLowerCase();
     $('fileList').innerHTML=data.files.filter(f=>f.name.toLowerCase().includes(q)).map(f=>
       btn('readFile',i('file',16)+'<span>'+esc(f.name)+'</span><small>'+bytes(f.size)+'</small><small>'+(f.restricted?'仅列出':f.locked?'受保护':'预览')+'</small>'+i(f.restricted?'lock':'next',14),
       'fileRow','data-name="'+esc(f.name)+'" data-head="'+esc(data.head)+'" '+(f.restricted?'disabled':''))).join('')||'<p class="empty">暂无匹配文件</p>'
   };
   $('findFile').oninput=render;render()
 }catch(e){if(gen===loadGeneration)box.innerHTML='<div class="alert">'+esc(e.message)+'</div>'}
}
function selectProject(id){
 practiceRules=false;profile='';pid=id;kind='project';mode='online';unitTests=false;draft='';
 if(typeof localStorage!=='undefined')try{localStorage.setItem('relay-last',pid)}catch{}
 home()
}
function repository(){
 modal('切换项目',state.projects.map(p=>btn('select-project',i('folder')+'<span>'+esc(p.name)+'<small>'+esc(p.path)+'</small></span>'+(p.id===pid?i('tick'):''),'repoItem','data-pid="'+p.id+'"')).join('')+
 (state.custom?btn('repo',i('git')+'启动时授权的仓库','repoItem','data-kind="custom"'):'')+
 '<p>可以使用已有 Git 仓库，也可以选择普通文件夹后初始化 Git。</p>',projectActions())
}
function onboarding(action){
 folderAction=action;
 const importing=action==='import';
 const name=action==='fork'?'从此结果新建项目':importing?'打开本地项目':'从零新建项目';
 modal(name,(!importing?field('项目名称','<input id="projectName" placeholder="例如 my-app" maxlength="90">'):'')+
 field(importing?'项目文件夹':'存放位置','<div class="picker"><input id="projectPath" placeholder="选择文件夹或粘贴绝对路径" autocomplete="off">'+btn('pick',i('folder',16)+'浏览','light')+'</div>')+
 '<div class="note">'+i('info',16)+'<span>'+(importing?'先检查 Git 状态和待提交文件。已有仓库保留原历史，普通目录确认后才初始化。':'将创建同名子文件夹，不会覆盖已存在的路径。'+(action==='fork'?'复制所选任务的基线和改动，原项目保持不变。':'首次提交包含 README 和忽略规则。'))+'</span></div>',
 btn('close','取消','light')+btn('prepare','预览并检查','primary'))
}
async function prepare(){
 const name=$('projectName')?.value||'';
 const t=folderAction==='fork'?sourceTask:null;
 const result=await projectApi('prepare',{action:folderAction,name,path:$('projectPath').value,task:t?.id});
 pending=result;
 const action={initialize:'初始化 Git 并提交',existing:'登记已有仓库',new:'创建项目',fork:'另存为新项目'}[result.action];
 const summary={initialize:'将执行 git init，仅提交预览中的源码。已忽略项不进入 Git，未被管理的文件留在原处。',existing:'不创建新提交，不修改工作区。',new:'创建 README.md、.gitignore 和本地 main 分支。',fork:'根据确认为可用的历史补丁建立独立项目，保留基线和本次改动。'}[result.action];
 modal('确认项目','<p>'+summary+'</p><pre>'+esc(result.path)+'</pre>'+
 (result.dirty?'<div class="alert">仓库有本地改动。仅可先查看已提交版本。</div>':'')+
 (result.files.length?detail('文件清单 · '+result.files.length,bullets(result.files.map(f=>f.name)),true):'')+
 (result.skipped.length?detail('跳过的文件 · '+result.skipped.length,bullets(result.skipped)):'')+
 (result.action==='initialize'?'<small>已有忽略规则、.env、依赖目录和常见密钥文件默认排除。请人工核对清单。</small>':'')+
 (t?.status==='unverified'?draftWarning():''),
 btn('close','取消','light')+btn('confirmProject',action,'primary'))
}
function versionControls(t){
 if(t.report?.format_only||!t.done||!t.patch||!['passed','unverified'].includes(t.status)||token==='preview')return '';
 return '<div class="versionBox">'+(t.saved?'<b>'+i('tick',16)+' 已保存本地版本 '+esc(t.saved.slice(0,8))+'</b>':t.pid&&!t.fresh?'<p>当前是候选版本。保存后才能在下一次任务中使用这些改动。</p>':'<p>可以把这个结果复制为独立的本地项目，再继续开发。</p>')+
 '<div class="actions left">'+(t.pid&&!t.fresh?btn(t.saved?'continue':'saveVersion',t.saved?'回到项目继续开发':'保存版本并继续','primary'):'')+
 btn('fork',i('git',16)+'从此结果新建项目','light')+'</div></div>'
}
function saveVersion(){
 const p=state.projects.find(p=>p.id===task.pid);
 modal('保存本地 Git 版本','<p>以下补丁将写入此仓库的当前分支，并创建本地提交。不会推送到远程。</p><pre>'+esc(p.path)+'\n基线 '+esc(task.report.base)+'</pre>'+
 diff(task.patch)+(task.status==='unverified'?draftWarning():''),
 btn('close','取消','light')+btn('confirmSave','确认写入并提交','primary'))
}
async function projectClick(a,b,d){
 if(a==='saveVersion'){saveVersion();return true}
 if(a==='new'||a==='import'||a==='fork'){
    sourceTask=a==='fork'?task:null;onboarding(a);return true
 }
 if(a==='pick'){
    const target=$('projectPath');
    const v=await projectApi('pick',{});if(v.path)target.value=v.path;return true
 }
 if(a==='prepare'){await prepare();return true}
 if(a==='confirmProject'||a==='confirmSave'){
    const needsAck=(a==='confirmSave'?task:sourceTask)?.status==='unverified';
    const draftOK=needsAck?$('acceptDraft'):null;
    if(needsAck&&!draftOK?.checked)throw Error('请先确认已了解功能尚待核实');
    const acceptDraft=!!draftOK?.checked;
    let id;
    if(a==='confirmSave'){
       const result=await projectApi('save',{id:task.id,confirm:true,manifest:task.report.manifest,acceptDraft});
       id=result.pid
    }else{
       const result=await projectApi('confirm',{ticket:pending.ticket,confirm:true,manifest:sourceTask?.report.manifest,acceptDraft});
       id=result.id
    }
    d.close();state=await api('state');selectProject(id);notice(a==='confirmSave'?'已创建本地提交，可继续输入下一条需求':'项目已就绪');return true
 }
 if(a==='select-project'||a==='continue'){
   if(d.open)d.close();
   selectProject(a==='continue'?task.pid:b.dataset.pid);return true
 }
 if(a==='refreshFiles'){await loadFiles();return true}
 if(a==='readFile'){
   const data=await projectApi('read',{pid,name:b.dataset.name,head:b.dataset.head});
   modal('文件预览','<small>'+esc(b.dataset.name)+' · '+esc(b.dataset.head.slice(0,8))+'</small><pre>'+esc(data.text)+'</pre>');return true
 }
 if(a==='demo'){
    const result=await api('start',{mode:'offline',kind:b.dataset.kind,timeout,image});
    await openTask(result.id);return true
 }
 if(a==='repeatDemo'){
   const result=await api('start',{mode:'offline',kind:task.kind,timeout,repairs:0});
   await openTask(result.id);return true
 }
 return false
}
function list(){
 clearTimeout(timer);view='history';task=null;frame();
 $('page').innerHTML='<section class="heading"><div><h1>交付记录</h1><p>按项目查看保存的记录，也可从旧结果另存新项目。</p></div>'+btn('home',i('plus')+'新建交付','primary')+'</section><div class="filters"><input aria-label="搜索任务" id="query" placeholder="搜索需求或仓库" value="'+esc(query)+'"><select aria-label="按状态筛选" id="filter"><option value="all">全部状态</option>'+Object.entries(badges).map(([k,n])=>'<option value="'+k+'" '+(k===filter?'selected':'')+'>'+n+'</option>').join('')+'</select></div><div id="historyRows"></div>';
 const update=()=>{$('historyRows').innerHTML=taskRows(state.tasks.filter(t=>(filter==='all'||t.status===filter)&&(title(t)+' '+projectTitle(t)).toLowerCase().includes(query.toLowerCase())))};
 $('filter').onchange=e=>{filter=e.target.value;update()};$('query').oninput=e=>{query=e.target.value;update()};update()
}
function modal(name,body,foot=''){
 const d=$('dialog');d.innerHTML='<div class="dialogTitle"><h2>'+name+'</h2>'+btn('close',i('x'),'icon','aria-label="关闭"')+'</div><div class="dialogBody">'+body+'<div class="error" id="err" role="alert"></div></div>'+(foot?'<div class="dialogFoot">'+foot+'</div>':'');if(!d.open)d.showModal();d.scrollTop=0;
}
const field=(name,html)=>'<label class="field">'+name+html+'</label>';
function settings(){
 const cfg=state.config;const url=cfg?.url||'https://api.deepseek.com/chat/completions';
 modal('模型设置',field('服务商','<select id="provider"><option value="deepseek">DeepSeek</option><option value="custom">其他兼容接口</option></select>')+field('API 地址','<input id="url" type="url" autocomplete="off" value="'+esc(url)+'">')+
 field('模型名称','<input id="model" autocomplete="off" placeholder="填写服务商提供的模型 ID" value="'+esc(cfg?.model||'deepseek-flash')+'">')+
 field('API Key','<input id="key" type="password" autocomplete="off" spellcheck="false" placeholder="'+(cfg?'已配置，重新连接请填写新密钥':'在本机输入密钥')+'">')+
 '<div class="note">'+i('lock',17)+'<span>仅保存在本机服务内存中，关闭服务后清除。测试只向所填地址发送一条固定消息，不含仓库代码，可能产生少量费用。</span></div>',
 (cfg?btn('disconnect','断开连接','danger'):'')+btn('close','取消','light')+btn('connect','测试并连接','primary'));
 $('provider').value=url==='https://api.deepseek.com/chat/completions'?'deepseek':'custom';
 $('provider').onchange=e=>{let d=e.target.value==='deepseek';$('url').value=d?'https://api.deepseek.com/chat/completions':'';$('model').value=d?'deepseek-flash':'';$('key').value=''};
 $('url').onchange=()=>{$('key').value=''};
}
function options(){
 const bound=kind==='project' && state.profiles?.[pid];
 const c=bound?bound:kind==='project'&&profile?JSON.parse(profile):kind==='project'?{checks:[['git','diff','--cached','--check'],['Python / JSON 语法检查']],evidence:[],red:null}:state.custom;
 const optional=c.base&&c.checks.length===2&&c.checks[1].at(-1)==='test_feature';
 const preset=optional?'<label class="consent"><input type="checkbox" id="practiceRules" '+(practiceRules?'checked':'')+'><span>附加旧练习的固定业务测试及证据。默认只运行原接口回归和模型生成的用例。仅当新需求与下列旧标准一致时勾选。</span></label>':'';
 modal('验收设置',preset+'<p>在线任务先完成至少两轮澄清。改动后模型另行设计 Python 用例，下列命令作为独立检查执行。</p><p>'+(c.red?'生成用例优先用于基线对照。未生成时仅在启用对应命令后使用第 '+c.red+' 组。':'生成用例后自动比较原始代码。')+'</p>'+
 codes(optional?c.checks.slice(0,1):c.checks)+(optional?'<h3>可选旧练习命令</h3>'+codes(c.checks.slice(1)):'')+(kind==='project'&&!bound?field('自定义验收 JSON（可选，替代默认命令）','<textarea id="profile" placeholder="checks、evidence、red">'+esc(profile)+'</textarea>')+'<p>留空时由模型建议 Python 函数用例。下方附加测试仅用于默认命令。</p>'+'<label class="consent"><input type="checkbox" id="unitTests" '+(unitTests?'checked':'')+'><span>附加运行 python -m unittest -v（需已有测试）</span></label>':'')+(optional?'<h3>旧练习标准（可选）</h3>':'<h3>验收标准</h3>')+bullets(c.evidence.map(r=>(r.id?r.id+' · ':'')+r.criterion))+(c.evidence.length?'':'<p>未覆盖的标准需人工核实。</p>')+
 field('单条验收超时（秒）','<input id="timeout" type="number" min="1" max="600" value="'+timeout+'">')+
 (mode==='online'?field('方案纠错、代码修复次数（各阶段上限）','<select id="repairs">'+[0,1,2].map(n=>'<option '+(n===repairs?'selected':'')+'>'+n+'</option>').join('')+'</select>'):'')+
 field('可选 Docker 镜像','<input id="image" placeholder="留空使用本机临时副本" value="'+esc(image)+'">')+'<p>指定镜像时仅使用本地 Docker，不会自动拉取或回退。</p>',btn('saveOptions','完成','primary'));
}
const bullets=items=>'<ul>'+items.map(v=>'<li>'+esc(v)+'</li>').join('')+'</ul>';
const codes=cmds=>'<pre>'+cmds.map(v=>esc(v.map(t=>t.includes(' ')?JSON.stringify(t):t).join(' '))).join('\n')+'</pre>';
const section=(name,content)=>'<section class="panel"><h2>'+name+'</h2>'+content+'</section>';
const detail=(name,content,opened=false)=>'<details '+(opened?'open':'')+'><summary>'+name+'</summary>'+content+'</details>';
const diff=patch=>'<pre class="diff">'+patch.split('\n').map(s=>'<span class="'+(s.startsWith('+')?'add':s.startsWith('-')?'del':s.startsWith('@@')?'loc':'')+'">'+(esc(s)||' ')+'</span>').join('')+'</pre>';
function progress(t){
 const stages=['澄清与确认','方案与编码','生成用例','审阅改动','自动验收','交付结果'];
 const j=({clarify:0,requirements:0,test_design:2,start:0,snapshot:0,plan:1,implement:1,repair:1,apply:1,verify:1,review:3,baseline_check:4,check:4,finish:5,done:5})[t.stage]??0;
 return '<div class="steps">'+stages.map((s,k)=>'<div class="step '+(k<j||t.status==='passed'?'past':k===j?t.done?'halt':'current':'')+'"><b>'+(k<j||t.status==='passed'?i('tick',15):k+1)+'</b>'+s+'</div>').join('')+'</div>'
}
function resultPanel(t){
 let r=t.report;
 let s='';
 if(r.coverage?.length) s+='<div class="coverage">'+r.coverage.map(v=>'<div>'+status(({MATCHED:'passed',UNVERIFIED:'unverified'})[v.status]||'failed')+esc((v.source==='regression'?'回归 · ':'')+(v.id?v.id+' · ':'')+v.criterion)+'</div>').join('')+'</div>';
 const log=(v,n,base=false)=>detail(n+' · 退出码 '+v.code+' · '+v.seconds+' s',codes([v.argv])+'<pre>'+esc(v.output||'无输出')+'</pre>',!base&&v.code!==0);
 if(r.before)s+=log(r.before,'原始版本对照',true);
 (r.results||[]).forEach((v,k)=>s+=log(v,'检查 '+(k+1)));
 for(const [idx,a] of (r.attempts||[]).entries()) if(a.error&&idx<r.attempts.length-1) s+=detail('第 '+(idx+1)+' 版未通过',a.results.map((v,k)=>log(v,'检查 '+(k+1))).join(''));
 return s?section('验收结果',s):''
}
function promptPanel(t){
 const p=t.prompt,plan=t.proposal;
 if(!p)return '';
 let s='',actions='';
 if(p.action==='send'){
   s=section('确认发送范围','<p>'+(t.mode==='recover'?'沿用原需求与候选代码，继续设计验收用例。确认后将发送原有问答、已确认方案、候选改动和以下文件。':'先完成至少两轮澄清。起始阶段只提供筛选后的目标源码与需求，不发送预设用例。')+'将向 <b>'+esc(t.model?.url)+'</b> 发送需求、下列可读文件的内容及必要的验收日志。请先排除私密信息。</p>'+detail('可读文件 · '+t.files.length,bullets(t.files),t.files.length<9));
   actions=btn('answer','同意发送 '+i('arrow',15),'primary','data-value="send"')
 }else if(p.action==='clarify'){
   s=section('补充需求','<p>'+esc(plan.question)+'</p><textarea aria-label="需求答复" id="answer" placeholder="告诉模型你的选择…" '+(p.example?'readonly':'')+'>'+esc(p.example)+'</textarea>'+(p.example?'<small>离线演示使用已记录的回答，在线模式可自由修改。</small>':''));
   actions=btn('answer','提交答复 '+i('arrow',15),'primary')
 }else if(p.action==='confirm'){
   s=section('确认需求', '<p>'+esc(plan.summary)+'</p><textarea id="answer" placeholder="还要补充什么？填写后点击更新需求。"></textarea>');
   actions=btn('answer','更新需求','light')+btn('answer','确认需求，制定方案','primary','data-value="confirm"')
 }else if(p.action==='go'){
   s=section('确认开发方案',(t.report.requirements?'<h3>已确认需求</h3><p>'+esc(t.report.requirements)+'</p><p>确认后先生成改动，再由模型设计用例。审阅通过后才会执行。</p>':'')+planHTML(plan)+(plan.bindings?.length?'<h3>证据绑定</h3>'+bullets(plan.bindings.map(r=>(r.id||r.criterion)+' → 第 '+r.check+' 组 · '+r.contains)):'')+(plan.pending?.length?'<h3>以下标准需人工核实</h3>'+bullets(plan.pending)+'<p>可重新规划补充业务用例，继续后仅可保存开发版本。</p>':'')+(t.mode!=='offline'?'<textarea id="answer" aria-label="调整意见" placeholder="希望调整方案？在这里补充修改意见。"></textarea>':''));
   actions=(t.mode!=='offline'?btn('answer','重新规划','light'):'')+btn('answer','确认并生成代码 '+i('arrow',15),'primary','data-value="go"')
 }else if(p.action==='test'){
   const reviewed=t.report.plan||{};
   const tests=(reviewed.cases?.length?'<h3>模型生成的业务用例 · '+reviewed.cases.length+' 项</h3>'+reviewed.cases.map(c=>'<pre>'+esc(c.id+' · '+c.module+'.'+c.function+'('+JSON.stringify(c.args)+') → '+(c.raises?'抛出 '+c.raises:JSON.stringify(c.expected))+(c.unchanged?' · 输入不变':''))+'</pre>').join(''):'')+(reviewed.manual?'<h3>人工核实</h3><p>'+esc(reviewed.manual)+'</p>':'')+(reviewed.regression?.length?'<h3>独立回归检查</h3>'+bullets(reviewed.regression.map(r=>r.criterion)):'');
   const last=t.report.attempts?.at(-2);
   const failure=last?.error?'<div class="alert">'+esc(last.error)+'</div><pre>'+esc(last.results?.at(-1)?.output||'')+'</pre>':'';
   s=section(last?'复审修复后的改动':'审阅改动',failure+tests+'<p>'+esc(t.report.diffstat)+'</p>'+diff(t.patch)+'<h3>即将执行</h3>'+codes(t.report.commands)+'<p>'+(t.report.red_check?'先在原始快照运行第 '+t.report.red_check+' 组，预期失败。':'')+esc(t.report.image?'在容器 '+t.report.image+' 内运行。':'仅在信任代码时继续，测试将以本机用户权限执行。')+'</p>');
   actions=btn('answer',i('play',16)+'确认并运行验收','primary','data-value="test"')
 }
 return s+'<div class="actions">'+btn('cancel','取消任务','light')+actions+'</div>'
}
function planHTML(p){return '<p>'+esc(p.scope)+'</p><h3>实现思路</h3><p>'+esc(p.design)+'</p><h3>任务拆分</h3>'+bullets(p.tasks)+'<h3>验收标准</h3>'+bullets(p.criteria.map((v,i)=>(p.criterion_ids?.[i]?p.criterion_ids[i]+' · ':'')+v))+(p.cases?.length?'<h3>待确认业务用例</h3><pre>'+esc(JSON.stringify(p.cases,null,2))+'</pre>':'')+'<h3>授权文件</h3><pre>'+esc(p.paths.join('\n'))+'</pre>'}
function conciseError(message){
 const count=(message?.match(/: trailing whitespace\./g)||[]).length;
 return count>1?'Git 检测到 '+count+' 处行尾空白。可从原记录复查换行格式，完整输出见 report.json。':message
}
function renderTask(t){
 let r=t.report;const done=t.done;
 let content='';
 if(!done){
   if(t.prompt&&!t.cancelling) content=promptPanel(t);
   else content=section(esc(stageNames[t.stage]||'处理任务'),'<div class="spinnerline"><span class="spinner"></span>'+(t.cancelling?'正在等待当前步骤停止…':esc(r.events.at(-1)?.detail||'正在准备工作区…'))+'</div>'+(t.cancelling?'':btn('cancel','取消任务','light')))
 }else{
   const files=[...(t.patch?['changes.patch']:[]),'review.md','report.json'];
   content=section('交付结果','<p>'+esc(conciseError(r.error||r.events.at(-1)?.detail||badges[t.status]))+'</p>'+
    (t.recoverable?'<p>沿用已确认的方案和代码，在独立副本重新生成补丁。原失败记录保持不变。</p><div class="actions left">'+btn('format','仅复查格式和语法','light')+btn('recover','继续生成业务用例','primary')+'</div>':'')+
    (r.line_endings?.length?bullets(r.line_endings.map(v=>v.path+' · '+v.lines+' 处换行已统一为 '+v.target)):'')+
    (r.saveWarning?'<div class="alert">'+esc(r.saveWarning)+'</div>':'')+
    versionControls(t)+(t.patch?'<div class="actions left">'+btn('verify',i('play',16)+'独立复验','light')+(t.mode==='sample'&&t.id!=='repaired'&&token!=='preview'?btn('repeatDemo','回放此任务','light'):'')+'</div>':'')+
    (t.folder?'<div class="downloads">'+files.map(n=>btn('download',i('download',15)+n,'light','data-file="'+n+'"')).join('')+'</div>':'')+
    (r.sha256?detail('基线与完整性摘要','<pre>HEAD  '+esc(r.base)+'\nSHA-256  '+esc(r.sha256)+'\nManifest  '+esc(r.manifest)+'</pre>'):''));
   content+=resultPanel(t);
   if(t.patch)content+=section('代码差异',diff(t.patch));
   if(r.plan)content+=section('开发方案',detail('查看范围、任务和标准',planHTML(r.plan)));
 }
 const timeline=r.events.map(v=>'<li><b>'+esc(stageNames[v.stage]||v.stage)+'</b><time>'+esc(new Date(v.time).toLocaleTimeString('zh-CN',{hour12:false}))+'</time><p>'+esc(conciseError(v.detail||v.answer))+'</p></li>').join('');
 if(r.requirements||r.plan?.requirements)content+=section('已确认需求','<p>'+esc(r.requirements||r.plan.requirements)+'</p>');
 if(r.dialogue?.length)content+=section('需求对话',r.dialogue.map(v=>'<h3>'+esc(v.assistant.question||v.assistant.summary||v.assistant.scope)+'</h3><p>'+esc(v.user)+'</p>').join(''));
 const line=section('执行进度','<ol class="timeline">'+timeline+'</ol>');
 $('page').innerHTML='<div class="taskhead">'+btn('home',i('back',16)+'工作台','link')+status(t.status)+'</div><h1 class="taskname">'+esc(title(t))+'</h1><div class="meta">'+i('folder',15)+esc(projectTitle(t))+' · '+esc(modes[t.mode])+' · '+esc(r.source||'准备中')+'</div>'+progress(t)+
 '<div class="columns"><div class="content">'+content+'</div><div class="rail">'+line+(t.folder&&t.mode!=='sample'?'<small class="path">记录目录　'+esc(t.folder)+'</small>':'')+'</div></div>'
}
let generation=0;
async function openTask(id){
 clearTimeout(timer);const seq=++generation;view='task';
 const refresh=async()=>{
   try{
     const t=await api('task/'+id);if(seq!==generation||view!=='task')return;
     if(task?.id!==id||task.rev!==t.rev||task.done!==t.done||task.cancelling!==t.cancelling){
       const latest=await api('state');if(seq!==generation||view!=='task')return;state=latest;task=t;frame();renderTask(t);
     }
     if(!t.done)timer=setTimeout(refresh,650)
   }catch(err){notice(err.message);if(seq===generation&&view==='task')timer=setTimeout(refresh,2400)}
 };task=null;await refresh()
}
function choose(k){practiceRules=false;pid='';kind=k;mode='online';draft='';home()}
async function handle(b){
 let a=b.dataset.act;const d=$('dialog');
 if(a!=='menu')document.body.classList.remove('expanded');
 if(a==='menu')document.body.classList.toggle('expanded');
 if(token==='preview'&&['new','import','pick','verify','download','settings','repository','connect','start'].includes(a)){
   modal('只读预览','<p>请解压源码包，双击“启动工作台.cmd”使用本机项目功能。</p>');return
 }
 if(await projectClick(a,b,d))return;
 if(a==='settings')settings();
 if(a==='repository')repository();
 if(a==='options')options();
 if(a==='help')modal('使用指南','<h3>01　创建或打开项目</h3><p>选择存放位置或已有文件夹，确认文件清单。已有仓库不会自动提交本地修改。</p><h3>02　输入新需求</h3><p>设置模型，确认发送范围和方案，再审阅补丁。基础检查通过只代表格式和部分语法合格。</p><h3>03　保存后继续</h3><p>在结果页确认写入，Relay 会创建本地提交。下次需求从最新提交开始。也可以把过去的结果另存为独立项目。</p><h3>04　离线查看</h3><p>在交付记录中打开示例，选择回放此任务即可实际执行验收。</p>',btn('close','知道了','primary'));
 if(a==='close')d.close();
 if(a==='saveOptions'){
   const t=Number($('timeout').value);if(!Number.isInteger(t)||t<1||t>600)throw Error('超时时间须为 1 到 600 之间的整数');
   if($('profile')){const value=$('profile').value.trim();if(value){const v=JSON.parse(value);if(!Array.isArray(v?.checks)||!v.checks.every(c=>Array.isArray(c)&&c.every(x=>typeof x==='string'))||!Array.isArray(v.evidence)||!v.evidence.every(r=>typeof r?.criterion==='string'))throw Error('请检查 checks 与 evidence 数组')}profile=value}
   practiceRules=!!$('practiceRules')?.checked;unitTests=!!$('unitTests')?.checked;timeout=t;image=$('image').value.trim();repairs=Number($('repairs')?.value??repairs);d.close();notice('已更新验收设置')
 }
 if(a==='connect'){
   let key=$('key').value.trim();if(!key)throw Error('请填写 API Key');
   const url=$('url').value.trim(),model=$('model').value.trim();
   if(!url.startsWith('https://')||!model)throw Error('请填写 HTTPS 地址和模型名');
   b.textContent='正在测试…';$('err').textContent='';
   try{state.config=await api('connect',{url,model,key});if(d.open)d.close();if(view==='home')home();else frame();notice('已连接 '+state.config.model)}
   finally{b.textContent='测试并连接'}
 }
 if(a==='disconnect'){await api('disconnect',{});state.config=null;d.close();frame();if(view==='home')home();notice('已断开，新任务需重新配置')}
 if(a==='repo'){if(d.open)d.close();choose(b.dataset.kind)}
 if(a==='home'||a==='history'){state=await api('state');if(a==='home')home();else list()}
 if(a==='start'){
   if(mode==='online'&&!state.config)return settings();
   const need=$('need').value.trim().replace(/[\r\n]+/g,' ');
   if(!need)throw Error('请先填写需求');
   let t=await api('start',{kind,mode,need,practiceRules,fresh:!!$('fresh')?.checked,timeout,image,repairs,pid,unitTests,acceptance:kind==='project'&&profile?JSON.parse(profile):null});await openTask(t.id)
 }
 if(a==='recover'||a==='format'){
   if(a==='recover'&&!state.config)return settings();
   const next=await api('start',{mode:a,id:task.id,repairs});await openTask(next.id);return
 }
 if(a==='verify'){const t=await api('start',{mode:'verify',id:task.id});await openTask(t.id)}
 if(a==='task')await openTask(b.dataset.id);
 if(a==='answer'||a==='cancel'){
   if(a==='cancel'&&!confirm('取消本次交付？已生成的运行记录仍会保留。'))return;
   const answer=b.dataset.value||$('answer')?.value.trim().replace(/[\r\n]+/g,' ');
   if(a==='answer'&&!answer)throw Error('请填写答复或修改意见');
   if(!b.dataset.value&&a==='answer'&&['go','confirm'].includes(task.prompt?.action)&&answer===task.prompt.action)throw Error('请用确认按钮继续');
   const id=task.id;
   await api('respond',{id,cancel:a==='cancel',prompt:task.prompt?.id,answer});
   if(task?.id===id)await openTask(id)
 }
 if(a==='download'){
   const name=b.dataset.file;
   const r=await localRequest('/api/task/'+task.id+'/'+name,{headers:{'X-Relay':token}});
   if(!r.ok)throw Error('文件不存在');
   const anchor=document.createElement('a');anchor.href=URL.createObjectURL(await r.blob());anchor.download=name;anchor.click();setTimeout(()=>URL.revokeObjectURL(anchor.href),5000)
 }
}
document.addEventListener('click',async e=>{
 if(e.target.classList?.contains('right'))document.body.classList.remove('expanded');
 const b=e.target.closest('button[data-act]');if(!b||b.disabled)return;
 b.disabled=true;
 try{await handle(b)}catch(err){if($('dialog').open)$('err').textContent=err.message;else notice(err.message)}finally{b.disabled=false}
});
$('dialog').addEventListener('close',()=>{$('dialog').innerHTML=''});
$('dialog').addEventListener('click',e=>{if(e.target===$('dialog')){const r=e.target.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)e.target.close()}});
if(token!=='preview'&&typeof window!=='undefined'){
 let checking=false;
 const heartbeat=async()=>{
   if(checking||document.hidden)return;
   checking=true;
   try{await api('health')}catch{}finally{checking=false}
 };
 window.setInterval(heartbeat,6000);
 window.addEventListener('focus',heartbeat)
}
api('state').then(v=>{state=v;
 if(typeof localStorage!=='undefined')try{pid=localStorage.getItem('relay-last')||''}catch{}
 if(!project())pid=state.custom?(state.projects.find(p=>p.path===state.custom.repo)?.id||''):(state.projects.at(-1)?.id||'');
 if(!pid&&state.custom)kind='custom';
 const running=state.tasks.find(t=>!t.done);if(running)openTask(running.id);else if(token==='preview')list();else home()}).catch(e=>{$('page').textContent='连接本地工作台失败，请重新启动。'+e.message});
