'use strict';
'require view';
'require rpc';
'require ui';
'require mu300.common as M';
var get=rpc.declare({object:'mu300-power',method:'buttons_get',expect:{}});
var save=rpc.declare({object:'mu300-power',method:'buttons_configure',params:['power_short','power_long','wifi_short','wifi_double','wifi_long','double_ms'],expect:{}});
var useUpstream=rpc.declare({object:'mu300-power',method:'buttons_use_upstream',expect:{}});
var labels={none:'不执行操作',led:'仅唤醒指示灯',band:'切换 Wi-Fi 2.4 / 5 GHz',hotspot:'开启 / 关闭热点',poweroff:'关闭设备'};
return view.extend({
    load:function(){return get();},
    render:function(data){
        M.injectCss();
        if(!data||!data.ok)return E('div',{class:'mud'},[E('div',{class:'mud-card'},[data&&data.error||'按键配置不可用'])]);
        var cfg=data.config,fields={},keys=['power_short','power_long','wifi_short','wifi_double','wifi_long'];
        var modeNote=E('p',{},[data.mode==='upstream'?'当前使用上游按键规则；保存此页将启用扩展规则。':'当前使用扩展规则，已保留现有按键选择。']);
        var note=E('span',{class:'mb-note',role:'status'},['保存后下一次按键生效。']);
        function row(key,title,hint){
            var input=E('select',{'aria-label':title},Object.keys(labels).filter(function(v){return v!=='poweroff'||key==='power_long';}).map(function(v){return E('option',{value:v,selected:cfg[key]===v||null},[labels[v]]);}));fields[key]=input;
            return E('div',{class:'mb-row'},[E('div',{},[E('strong',{},[title]),E('p',{},[hint])]),input]);
        }
        var ms=E('input',{type:'number',min:250,max:1000,step:10,value:cfg.double_ms,'aria-label':'双击间隔（毫秒）'});
        var button=E('button',{type:'button',class:'mud-btn'},['保存设置']);
        button.addEventListener('click',function(){
            if(ms.value===''||!ms.checkValidity()||!Number.isInteger(Number(ms.value))){ui.addNotification(null,E('p',{},['双击间隔应为 250–1000 毫秒的整数。']),'error');return;}
            button.disabled=true;note.textContent='保存中…';
            return save.apply(null,keys.map(function(k){return fields[k].value;}).concat([Number(ms.value)])).then(function(r){if(!r||!r.ok)throw new Error(r&&r.error||'保存失败');note.textContent='已保存，下一次按键即生效。';modeNote.textContent='当前使用扩展规则。';}).catch(function(e){note.textContent='保存失败';ui.addNotification(null,E('p',{},[String(e.message||e)]),'error');}).finally(function(){button.disabled=false;});
        });
        var nativeButton=E('button',{type:'button',class:'mud-btn'},['使用上游按键规则']);
        nativeButton.addEventListener('click',function(){nativeButton.disabled=true;return useUpstream().then(function(r){if(!r||!r.ok)throw new Error(r&&r.error||'切换失败');modeNote.textContent='当前使用上游规则；扩展设置已保留备份。';note.textContent='上游单击固定亮灯，电源长按固定关机；双击/长按可在设备管理页设置。';}).catch(function(e){ui.addNotification(null,E('p',{},[String(e.message||e)]),'error');}).finally(function(){nativeButton.disabled=false;});});
        return E('div',{class:'mud mb-page'},[
            E('style',{},['.mb-page{display:flex;flex-direction:column;gap:18px}.mb-page h2{margin:0 0 6px;font-size:1.4rem}.mb-page .mb-note,.mb-page p{font-size:.82rem;color:var(--text-muted,var(--text-light,#777));line-height:1.7;margin:4px 0 0}.mb-page .mb-card{padding:18px 22px}.mb-page h3{font-size:1rem;margin:0 0 6px}.mb-page .mb-row{display:flex;align-items:center;justify-content:space-between;gap:20px;padding:17px 0}.mb-page .mb-row+.mb-row{border-top:1px solid var(--hairline,var(--border,#ddd))}.mb-page .mb-row strong{font-size:.9rem}.mb-page select{min-width:230px;max-width:100%;min-height:40px}.mb-page input{width:100px;min-height:40px}.mb-page .mb-actions{display:flex;align-items:center;justify-content:space-between;gap:16px}.mb-page .mb-alert{border-left:3px solid var(--brand,#009e96);padding:12px 16px}.mb-page .mud-btn{background:var(--brand,#009e96);color:#fff;min-height:40px;padding:8px 22px}@media(max-width:700px){.mb-page .mb-row{align-items:flex-start;flex-direction:column;gap:10px}.mb-page select{width:100%}.mb-page .mb-actions{align-items:flex-start;flex-direction:column}}']),
            E('div',{},[E('h2',{},['按键设置']),E('p',{},['为电源键和 Wi-Fi 键选择动作，减少误触。'])]),
            E('div',{class:'mud-card mb-card'},[modeNote,E('p',{},['扩展规则允许自定义单击和电源长按，并排他判定双击。切换上游规则会保留扩展设置备份；两种模式都保留节电唤醒。']),nativeButton,E('p',{},[E('a',{href:L.url('admin','modem','device')},['打开上游设备管理页面'])])]),
            E('div',{class:'mud-card mb-alert'},[E('strong',{},['休眠唤醒始终优先']),E('p',{},['空闲节电时，短按电源键、短按或长按 Wi-Fi 键会先唤醒网络，不执行切频或热点开关。电源长按按下方设置处理。'])]),
            E('section',{class:'mud-card mb-card'},[E('h3',{},['电源键']),row('power_short','电源键单击','短按后松开。'),row('power_long','电源键长按','按住约 3 秒。选择关闭设备后，需要重新开机。')]),
            E('section',{class:'mud-card mb-card'},[E('h3',{},['Wi-Fi 键']),row('wifi_short','Wi-Fi 键单击','默认仅亮灯，不切换频段或关闭热点。'),row('wifi_double','Wi-Fi 键双击','在双击间隔内连续短按两次，只执行双击动作。'),row('wifi_long','Wi-Fi 键长按','按住约 3 秒。切频或关闭热点会中断 Wi-Fi 连接。'),E('div',{class:'mb-row'},[E('div',{},[E('strong',{},['双击间隔']),E('p',{},['250–1000 毫秒。单击动作会等待此间隔，确认不是双击后执行。'])]),E('label',{},[ms,' 毫秒'])])]),
            E('div',{class:'mud-card mb-card mb-actions'},[note,button])
        ]);
    },handleSaveApply:null,handleSave:null,handleReset:null
});
