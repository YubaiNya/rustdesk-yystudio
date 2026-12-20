'use strict';
const repo = 'https://github.com/YubaiNya/rustdesk-yystudio';
const appStore = 'https://apps.apple.com/app/id1581225015';
const osNames = {windows:'Windows',android:'Android',macos:'macOS',linux:'Linux',ios:'iOS / iPadOS'};
const notes = {
  windows:'EXE 可直接运行，MSI 用于安装。无商业代码签名。',
  macos:'请选择 Mac 的芯片类型。此版本未经 Apple 公证。',
  linux:'Debian / Ubuntu 选 DEB，Fedora 或 openSUSE 选对应 RPM。',
  android:'新款手机通常用 ARM64。沿用原 Android 发布签名。',
  ios:'定制 IPA 需要自行签名。App Store 原版需手动设置服务器。'
};
const $ = selector => document.querySelector(selector);
function el(tag, text='', cls='') {
  const item=document.createElement(tag);
  item.textContent=text;
  if(cls) item.className=cls;
  return item;
}
function icon(symbol) {
  const ns='http://www.w3.org/2000/svg';
  const svg=document.createElementNS(ns,'svg');
  const use=document.createElementNS(ns,'use');
  svg.setAttribute('aria-hidden','true');
  use.setAttribute('href','#'+symbol);
  svg.append(use);
  return svg;
}
function link(title,url,cls='') {
  const item=el('a',title,cls);
  item.href=url;
  item.rel='noreferrer';
  return item;
}
function copyButton(value,title) {
  const button=el('button',title,'checksum');
  let timer;
  button.type='button';
  button.addEventListener('click',async()=>{
    try {
      await navigator.clipboard.writeText(value);
      button.textContent='已复制';
      clearTimeout(timer);
      timer=setTimeout(()=>{button.textContent=title},1800);
    } catch { window.prompt('请手动复制',value) }
  });
  return button;
}
function showConfig(profile) {
  const rows=[['ID 服务器',profile.id],['中继服务器','留空'],['API 服务器',profile.api],['Key',profile.key]];
  for (const [title,value] of rows) {
    const row=el('div',title+'　'+value);
    if(title!=='中继服务器')row.append(copyButton(value,'复制'));
    $('#config').append(row);
  }
}
async function system() {
  const ua=navigator.userAgent;
  const os=/iPad|iPhone|iPod/.test(ua)||(/Mac/.test(ua)&&navigator.maxTouchPoints>1)?'ios':
    /Android/.test(ua)?'android':/Windows/.test(ua)?'windows':/Macintosh/.test(ua)?'macos':/Linux/.test(ua)?'linux':null;
  let arch=null;
  try{
    const hints=await navigator.userAgentData.getHighEntropyValues(['architecture','bitness']);
    if(hints.architecture==='arm')arch=hints.bitness==='32'?'armv7':'aarch64';
    if(hints.architecture==='x86' && hints.bitness==='64')arch='x86_64';
  }catch{}
  if(!arch && /arm64|aarch64/i.test(ua))arch='aarch64';
  if(!arch && !['macos','ios'].includes(os) && /x64|Win64|x86_64/i.test(ua))arch='x86_64';
  return {os,arch};
}
function description(a) {
  const arch=a.platform==='macos'?(a.arch==='aarch64'?'Apple 芯片':'Intel'):
    ({aarch64:'ARM64',x86_64:'x64',armv7:'ARMv7'})[a.arch];
  return arch+' · '+(a.format==='suse.rpm'?'openSUSE RPM':a.format.toUpperCase());
}
function validate(d,platforms) {
  if(!/^\d+\.\d+\.\d+$/.test(d.version)||d.app!=='rustdesk'||d.release_id!==d.version || !Array.isArray(d.artifacts))throw Error('manifest');
  for(const a of d.artifacts) {
    if(!/^[a-zA-Z0-9._-]+$/.test(a.file_name)||!a.file_name.startsWith('rustdesk-'+d.version+'-')||
      !/^[0-9a-f]{64}$/.test(a.sha256)||a.size<=0||
      a.url!==repo+'/releases/download/'+d.version+'/'+a.file_name)throw Error('asset');
  }
  if(!platforms.every(id=>d.artifacts.some(a=>a.platform===id)))throw Error('platform');
}
function primary(a) {
  const button=$('#mainbtn');
  button.href=a.url;
  button.rel='noreferrer';
  button.replaceChildren(icon('get'),'下载 '+osNames[a.platform]+' 版');
  $('#hint').textContent=description(a)+'　·　'+size(a)+'　·　基于 RustDesk';
}
function size(a){return (a.size/1048576).toFixed(1)+' MB'}
function render(legacy,detected,active) {
  validate(legacy,Object.keys(osNames));
  const current=['windows','android'];
  if(active)validate(active,[...current,'source']);
  const data=active||legacy;
  const prefix=active?'ylink/':'';
  $('#version').textContent=(active?'YLINK':'YYSTUDIO')+'　/　v'+data.version;
  $('#notice').textContent=active?'':'YLink 新版暂不可用，以下是已验证的旧版。';
  for(const [os,title] of Object.entries(osNames)) {
    const row=el('div','','row');
    row.id='os-'+os;
    const label=el('div','','os');
    const text=el('div');
    const release=active && current.includes(os)?active:legacy;
    const labelVersion=(release===active?'YLink ':'旧版 ') + release.version;
    text.append(el('strong',title),el('p',labelVersion+' · '+notes[os]));
    label.append(icon(os),text);
    const tools=el('div','','tools');
    const list=release.artifacts.filter(a=>a.platform===os);
    if(os==='ios') {
      const store=link('App Store 原版',appStore);
      store.append(' ',icon('arrow'));
      tools.append(store);
      if(detected.os===os) {
        $('#mainbtn').href='#os-ios';
        $('#mainbtn').textContent='查看 iOS 安装选项';
        $('#hint').textContent='定制版需开发者签名，原版可从 App Store 安装';
      }
    }
    const pick=el('select');
    pick.setAttribute('aria-label',title+' 安装包');
    const suggested=detected.os===os && detected.arch ? detected.arch :
      ['macos','android'].includes(os)?'aarch64':'x86_64';
    const preference=['msi','dmg','deb','apk','exe','rpm','suse.rpm'];
    list.sort((a,b)=>Number(b.arch===suggested)-Number(a.arch===suggested)||
        a.arch.localeCompare(b.arch)||preference.indexOf(a.format)-preference.indexOf(b.format));
    list.forEach(a=>pick.add(new Option(description(a),a.file_name)));
    const matching=detected.os===os && os!=='ios';
    const initialValid=matching && list.some(a=>a.arch===detected.arch);
    function choose(clicked=false) {
      const a=list[pick.selectedIndex];
      const sha=copyButton(a.sha256,'复制校验值');
      sha.setAttribute('aria-label','复制 '+title+' '+description(a)+' 的 SHA-256 校验值');
      sha.title=a.sha256;
      const download=link(os==='ios'?'待签名 IPA':'下载 '+size(a),a.url,'get');
      download.setAttribute('aria-label','下载 '+title+' '+description(a)+' '+size(a)+(os==='ios'?' 需要签名':''));
      download.prepend(icon('get'));
      if(os==='ios')tools.replaceChildren(tools.firstElementChild,sha,download);
      else tools.replaceChildren(pick,sha,download);
      if(matching && (clicked||initialValid))primary(a);
      else if(matching) {
        $('#mainbtn').href='#os-'+os;
        $('#mainbtn').textContent='选择 '+title+' 版本';
        $('#hint').textContent='请先确认设备的处理器架构';
      }
    }
    pick.addEventListener('change',()=>{choose(true);pick.focus()});
    choose();
    row.append(label,tools);
    $('#rows').append(row);
  }
  const source=data.artifacts.find(a=>a.platform==='source');
  if(source)$('#links').append(link('完整源码',source.url));
  $('#links').append(link('SHA-256 清单',repo+'/releases/download/'+data.version+'/SHA256SUMS'),
                     link('签名清单',prefix+'rustdesk-update.json'),link('签名文件',prefix+'rustdesk-update.json.sig'),
                     link('旧版文件和校验值',repo+'/releases/tag/'+legacy.version),
                     link('Linux 自动更新说明',repo+'#linux-updates'));
}
async function json(path) {
  const r=await fetch(path,{cache:'no-store',credentials:'omit'});
  if(!r.ok)throw Error('HTTP '+r.status);
  return r.json();
}
json('profile.json').then(showConfig).catch(()=>{$('#config').textContent='暂时无法读取配置，请稍后重试。'});
async function init() {
  try {
    const [data,detected,active]=await Promise.all([
      json('rustdesk-update.json'),system(),
      json('ylink/rustdesk-update.json').catch(()=>null)
    ]);
    if(data.pending) {
      $('#notice').replaceChildren('首个定制发行版还在构建。校验通过后，这里将提供安装包。 ',link('查看构建进度',repo+'/actions/workflows/build.yml'));
      $('#version').textContent='YYSTUDIO　/　正在构建';
      $('#mainbtn').href=repo+'/actions/workflows/build.yml';
      $('#mainbtn').textContent='查看构建进度';
      $('#hint').textContent='Windows · macOS · Linux · Android · iOS';
      setTimeout(init,60000);
      return;
    }
    render(data,detected,active);
  } catch {
    $('#notice').replaceChildren('暂时无法读取已验证的下载列表。 ',link('前往 GitHub 发布页',repo+'/releases'));
  }
}
init();
