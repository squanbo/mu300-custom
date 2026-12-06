'use strict';
'require view';
'require rpc';
'require ui';
'require poll';
'require mu300.common as M';

var get=rpc.declare({object:'mu300-power',method:'get',expect:{}});
var configure=rpc.declare({object:'mu300-power',method:'configure',params:['enabled','battery_minutes','saver_minutes','saver_below','plugged_minutes','radio_off','notify_before_sleep'],expect:{}});
var wake=rpc.declare({object:'mu300-power',method:'wake',expect:{}});
var noticeTest=rpc.declare({object:'mu300-power',method:'notice_test',expect:{}});
var noticeLabels={never:'尚未发送',sent:'发送成功',disabled:'短信转发未启用',forward_unavailable:'转发组件不可用',forward_busy:'转发通道忙',forward_test_wait:'请稍后再测试',duplicate:'已处理，未重复发送',timeout:'发送超时',invalid_config:'转发配置无效',invalid_forward_config:'转发模板配置无效',invalid_destination:'转发地址不可用',service_rejected:'转发服务拒绝',service_answer_missing:'未获得服务确认',smtp_auth_failed:'邮件认证失败',message_too_long:'超过单条短信长度',source_unavailable:'发送组件不可用',storage_failed:'记录写入失败',delivery_failed:'发送失败',self_forward_blocked:'收件号码无效'};
var CSS=`
.mud-power{--mp-muted:var(--text-muted,var(--text-light,#777));--mp-line:var(--hairline,var(--border,#ddd));--mp-brand:var(--brand,var(--primary,#009e96));display:flex;flex-direction:column;gap:20px;padding-bottom:16px}
.mud-power .mp-title h2{font-size:1.4rem;margin:0 0 5px;font-weight:700}.mud-power .mp-title p{margin:0;color:var(--mp-muted);font-size:.87rem;line-height:1.65}
.mud-power .mp-hero{margin:0;align-items:flex-start;gap:16px;padding:20px 22px}.mud-power .mp-hero-main{flex:1 1 300px;min-width:0}
.mud-power .mp-eyebrow{font-size:.75rem;color:var(--mp-muted);margin-bottom:7px}.mud-power .mp-state{font-size:1.5rem;font-weight:700;line-height:1.3}.mud-power .mp-state-note{font-size:.82rem;color:var(--mp-muted);margin-top:7px;line-height:1.65}
.mud-power .mp-badges{display:flex;flex-wrap:wrap;gap:7px;justify-content:flex-end}.mud-power .mp-badge{padding:5px 9px;border:1px solid var(--mp-line);border-radius:999px;font-size:.73rem;white-space:nowrap;background:var(--surface,var(--background,#fff));color:var(--mp-muted)}.mud-power .mp-badge.on{color:var(--mp-brand);border-color:color-mix(in oklab,var(--mp-brand) 35%,transparent);background:var(--brand-subtle,var(--surface,#fff))}
.mud-power .mp-stats{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:18px;padding-top:15px;border-top:1px solid var(--mp-line)}.mud-power .mp-stat-label{font-size:.73rem;color:var(--mp-muted)}.mud-power .mp-stat-value{margin-top:5px;font-size:.9rem;font-weight:600}
.mud-power .mp-heading{display:flex;gap:12px;justify-content:space-between;align-items:center;margin-bottom:10px}.mud-power .mp-heading h3{font-size:.92rem;font-weight:650;margin:0}.mud-power .mp-heading span{font-size:.76rem;color:var(--mp-muted)}
.mud-power .mp-controls{padding:4px 20px}.mud-power .mp-control-row{display:flex;align-items:center;justify-content:space-between;gap:20px;padding:18px 0}.mud-power .mp-control-row+.mp-control-row{border-top:1px solid var(--mp-line)}.mud-power .mp-control-name{font-size:.94rem;font-weight:600;line-height:1.5}.mud-power .mp-control-help{font-size:.79rem;color:var(--mp-muted);line-height:1.65;margin-top:4px;max-width:740px}
.mud-power .mp-switch{position:relative;display:block;flex:0 0 44px;width:44px;height:25px;margin:0}.mud-power .mp-switch input{position:absolute;opacity:0;inset:0;width:100%;height:100%;margin:0;z-index:1;cursor:pointer}.mud-power .mp-track{display:block;width:44px;height:25px;border-radius:99px;background:var(--surface-hover,var(--border,#c5cbd3));border:1px solid var(--mp-line);transition:background .16s}.mud-power .mp-track:after{content:'';position:absolute;width:17px;height:17px;top:4px;left:4px;border-radius:50%;background:#fff;box-shadow:0 1px 3px #0003;transition:transform .16s}.mud-power .mp-switch input:checked+.mp-track{background:var(--mp-brand);border-color:transparent}.mud-power .mp-switch input:checked+.mp-track:after{transform:translateX(19px)}.mud-power .mp-switch input:focus-visible+.mp-track{outline:2px solid var(--mp-brand);outline-offset:3px}
.mud-power .mp-policy-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.mud-power .mp-policy{padding:18px;display:flex;flex-direction:column;gap:13px;min-width:0}.mud-power .mp-policy-title{font-size:.92rem;font-weight:600}.mud-power .mp-policy-hint{font-size:.75rem;color:var(--mp-muted);line-height:1.65;margin-top:auto}
.mud-power .mp-number{display:flex;align-items:center;gap:9px}.mud-power .mp-number input{width:105px;max-width:100%;min-height:43px;font-size:1.2rem;font-weight:650;padding:8px 10px;border:1px solid var(--mp-line);border-radius:8px;background:var(--background,var(--surface,#fff));color:var(--text,#222);box-shadow:none;font-variant-numeric:tabular-nums}.mud-power .mp-number input:focus{outline:2px solid color-mix(in oklab,var(--mp-brand) 40%,transparent);outline-offset:1px;border-color:var(--mp-brand)}.mud-power .mp-unit{font-size:.82rem;color:var(--mp-muted)}.mud-power .mp-threshold{display:flex;align-items:center;gap:9px;font-size:.76rem;color:var(--mp-muted)}.mud-power .mp-threshold input{width:56px;min-height:30px;padding:4px 6px;font-size:.85rem;font-weight:500}
.mud-power .mp-note{font-size:.78rem;color:var(--mp-muted);line-height:1.7;margin:10px 2px 0}.mud-power .mp-actions{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:15px 18px;flex-wrap:wrap}.mud-power .mp-actions-text{font-size:.8rem;color:var(--mp-muted);line-height:1.6}.mud-power .mp-action-buttons{display:flex;gap:8px;flex-wrap:wrap}.mud-power .mp-action-buttons .mud-btn{min-height:38px;padding:8px 16px}.mud-power .mp-action-buttons .mp-primary{background:var(--mp-brand);color:#fff;border-color:transparent}
.mud-power .mp-help{padding:18px 20px}.mud-power .mp-help-title{font-size:.89rem;font-weight:650;margin-bottom:12px}.mud-power .mp-help-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}.mud-power .mp-help-item strong{display:block;font-size:.82rem;margin-bottom:5px}.mud-power .mp-help-item p{font-size:.77rem;color:var(--mp-muted);line-height:1.75;margin:0}.mud-power .mp-alert{font-size:.78rem;line-height:1.75;margin-top:14px;padding:10px 12px;border-left:3px solid var(--warning,#d49b34);background:color-mix(in oklab,var(--warning,#d49b34) 8%,transparent);border-radius:0 7px 7px 0}
.mud-power .mp-error{border-left:3px solid var(--error,#cf5b55);padding:12px 15px;font-size:.82rem;line-height:1.7}.mud-power .mp-details{font-size:.76rem;color:var(--mp-muted);line-height:1.75;padding:0 2px}.mud-power .mp-details summary{cursor:pointer;margin-bottom:5px}
@media(max-width:780px){.mud-power .mp-policy-grid,.mud-power .mp-help-grid{grid-template-columns:1fr}.mud-power .mp-badges{justify-content:flex-start}.mud-power .mp-hero{padding:17px}.mud-power .mp-action-buttons{width:100%}.mud-power .mp-action-buttons .mud-btn{flex:1}.mud-power .mp-heading{align-items:flex-start;flex-direction:column;gap:4px}}
`;
return view.extend({
    load:function(){return get();},
    render:function(data){
        M.injectCss();
        if(!data||!data.ok)return E('div',{class:'mud mud-power'},[E('div',{class:'mud-card mp-error'},['电源管理后端不可用，请确认安装完成并重启。'])]);
        var cfg=data.config,fields={},self=this;
        this.stateTitle=E('div',{class:'mp-state'},['读取状态…']);this.stateNote=E('div',{class:'mp-state-note'});
        this.serviceBadge=E('span',{class:'mp-badge'});this.enabledBadge=E('span',{class:'mp-badge'});
        this.profileValue=E('div',{class:'mp-stat-value'});this.idleValue=E('div',{class:'mp-stat-value'});
        this.errorNode=E('div',{class:'mud-card mp-error',hidden:true,role:'alert'});
        this.noticeValue=E('div',{class:'mp-control-help','aria-live':'polite'});
        function toggle(name,label,help){
            var input=E('input',{type:'checkbox',role:'switch','aria-label':label,checked:cfg[name]||null});fields[name]=input;
            return E('div',{class:'mp-control-row'},[E('div',{},[E('div',{class:'mp-control-name'},[label]),E('div',{class:'mp-control-help'},[help])]),E('label',{class:'mp-switch'},[input,E('span',{class:'mp-track','aria-hidden':'true'})])]);
        }
        function number(name,label,max,unit,compact){
            var input=E('input',{type:'number',min:0,max:max,step:1,value:cfg[name],'aria-label':label});fields[name]=input;
            return E('label',{class:compact?'mp-number mp-threshold':'mp-number'},compact?[E('span',{},[label]),input,E('span',{class:'mp-unit'},[unit])]:[input,E('span',{class:'mp-unit'},[unit])]);
        }
        function card(title,editor,hint,extra){return E('div',{class:'mud-card mp-policy'},[E('div',{class:'mp-policy-title'},[title]),editor,extra||'',E('div',{class:'mp-policy-hint'},[hint])]);}
        function checked(r){if(!r||!r.ok)throw new Error(r&&r.error||'操作失败');return r;}
        function fail(e){ui.addNotification(null,E('p',{},[String(e.message||e)]),'error');}
        var saveButton=E('button',{type:'button',class:'mud-btn mp-primary'},['保存设置']),wakeButton=E('button',{type:'button',class:'mud-btn'},['请求唤醒']);
        saveButton.addEventListener('click',function(){
            var values=[],bad=false;
            ['enabled','battery_minutes','saver_minutes','saver_below','plugged_minutes','radio_off','notify_before_sleep'].forEach(function(k){if(k==='enabled'||k==='radio_off'||k==='notify_before_sleep')values.push(fields[k].checked);else{if(fields[k].value===''||!fields[k].checkValidity())bad=true;values.push(Number(fields[k].value));}});
            if(bad){fail(new Error('请填写有效的整数范围'));return;}
            saveButton.disabled=true;saveButton.textContent='保存中…';
            return configure.apply(null,values).then(checked).then(function(){return get();}).then(checked).then(function(s){self.paint(s);ui.addNotification(null,E('p',{},['节电设置已保存，服务将在下一轮应用。']),'info');}).catch(fail).finally(function(){saveButton.disabled=false;saveButton.textContent='保存设置';});
        });
        wakeButton.addEventListener('click',function(){wakeButton.disabled=true;return wake().then(checked).then(function(){ui.addNotification(null,E('p',{},['已请求唤醒；热点先恢复，蜂窝重新注册可能需要更久。']),'info');return get();}).then(function(s){self.paint(s);}).catch(fail).finally(function(){wakeButton.disabled=false;});});
        var testButton=E('button',{type:'button',class:'mud-btn'},['发送测试通知']);
        testButton.addEventListener('click',function(){testButton.disabled=true;testButton.textContent='发送中…';return noticeTest().then(function(r){var n=r&&r.notice||{};if(!n.sent)throw new Error(noticeLabels[n.result]||r&&r.error||'发送失败');ui.addNotification(null,E('p',{},['测试通知已发送，本次不会进入休眠。']),'info');}).catch(fail).finally(function(){testButton.disabled=false;testButton.textContent='发送测试通知';return get().then(function(s){self.paint(s);});});});
        var root=E('div',{class:'mud mud-power'},[
            E('style',{},[CSS]),E('div',{class:'mp-title'},[E('h2',{},['空闲节电']),E('p',{},['无人连接时暂时关闭热点与蜂窝，在需要时恢复网络。'])]),
            E('div',{class:'mud-card mud-hero mp-hero'},[E('div',{class:'mp-hero-main'},[E('div',{class:'mp-eyebrow'},['设备状态']),this.stateTitle,this.stateNote,E('div',{class:'mp-stats'},[E('div',{},[E('div',{class:'mp-stat-label'},['当前供电策略']),this.profileValue]),E('div',{},[E('div',{class:'mp-stat-label'},['连续无客户端']),this.idleValue])])]),E('div',{class:'mp-badges'},[this.serviceBadge,this.enabledBadge])]),
            this.errorNode,
            E('section',{},[E('div',{class:'mp-heading'},[E('h3',{},['节电开关']),E('span',{},['更改后点击保存'])]),E('div',{class:'mud-card mp-controls'},[toggle('enabled','自动空闲节电','没有 Wi-Fi 客户端、也没有 USB 电脑连接时，才开始累计空闲时间。'),toggle('radio_off','休眠时关闭蜂窝射频','关闭后可进一步节电，但网络、来电和短信可能暂时不可达。取消时只关闭热点。')])]),
            E('section',{},[E('div',{class:'mp-heading'},[E('h3',{},['休眠前通知']),E('span',{},['沿用短信转发渠道'])]),E('div',{class:'mud-card mp-controls'},[toggle('notify_before_sleep','休眠前发送通知','通过短信转发中已启用的渠道发送“即将休眠”，发送结束后再关闭网络。最多等待 25 秒；发送失败仍按策略休眠，不自动重发。'),E('div',{class:'mp-control-row'},[E('div',{},[E('div',{class:'mp-control-name'},['最近通知']),this.noticeValue,E('div',{class:'mp-control-help'},['测试只发送一条标注为测试的通知，不会关闭 Wi-Fi 或蜂窝。若等待期间有客户端接入，将取消本次休眠。'])]),testButton])])]),
            E('section',{},[E('div',{class:'mp-heading'},[E('h3',{},['供电策略']),E('span',{},['0 分钟表示不自动休眠'])]),E('div',{class:'mp-policy-grid'},[card('电池供电',number('battery_minutes','电池供电空闲分钟数',1440,'分钟'),'使用电池时，连续无客户端达到此时间后休眠。'),card('低电量',number('saver_minutes','低电量空闲分钟数',1440,'分钟'),'电量低于阈值时，优先采用这项策略。',number('saver_below','电量低于',100,'%',true)),card('外接电源',number('plugged_minutes','插电空闲分钟数',1440,'分钟'),'默认 0：接入电源时保持网络可用，不自动休眠。')]),E('p',{class:'mp-note'},['已连接但没有传输流量的 Wi-Fi 客户端，仍算在使用；USB 电脑连接时也不会自动休眠。'])]),
            E('div',{class:'mud-card mp-actions'},[E('div',{class:'mp-actions-text'},['设置持久保存，通常在 10 秒内开始按新策略判断。']),E('div',{class:'mp-action-buttons'},[saveButton,wakeButton])]),
            E('div',{class:'mud-card mp-help'},[E('div',{class:'mp-help-title'},['如何恢复网络']),E('div',{class:'mp-help-grid'},[E('div',{class:'mp-help-item'},[E('strong',{},['短按设备按键']),E('p',{},['短按电源键或 Wi-Fi 键，开始唤醒。'])]),E('div',{class:'mp-help-item'},[E('strong',{},['连接 USB 或电源']),E('p',{},['连接 USB 电脑，或从电池供电切换到外部电源。'])]),E('div',{class:'mp-help-item'},[E('strong',{},['先恢复热点，再连接蜂窝']),E('p',{},['通常约 10 秒内开始处理，蜂窝注册可能需要更久。'])])]),E('div',{class:'mp-alert'},['休眠后不能靠搜索 Wi-Fi 或远程网络请求唤醒。启用前请确认能操作按键或连接 USB。'])]),
            E('details',{class:'mp-details'},[E('summary',{},['适用范围与保护条件']),E('div',{},['此兼容版不接管充电、CPU、SA/NSA 或 SIM 权限设置。双卡双待、切卡、拨号中或客户端状态无法确认时，会跳过自动休眠。'])])
        ]);
        this.paint(data);poll.add(function(){return get().then(function(s){self.paint(s);});},10);return root;
    },
    paint:function(data){
        if(!data||!data.ok)return;
        var s=data.status||{},cfg=data.config||{},states={active:'设备保持活动',notifying:'正在发送休眠通知',entering:'正在进入节电',idle:'设备正在节电',waking:'正在恢复网络','not-running':'节电服务未启动'};
        this.stateTitle.textContent=states[s.state]||'状态暂不可用';this.stateNote.textContent=s.reason||(!cfg.enabled?'自动节电尚未启用，网络保持可用。':'已连接的客户端或 USB 电脑会阻止自动休眠。');
        this.serviceBadge.textContent=data.running?'服务运行中':'服务未运行';this.serviceBadge.className='mp-badge'+(data.running?' on':'');
        this.enabledBadge.textContent=cfg.enabled?'自动节电已启用':'自动节电未启用';this.enabledBadge.className='mp-badge'+(cfg.enabled?' on':'');
        this.profileValue.textContent=({plugged:'外接电源',battery:'电池供电',saver:'低电量',disabled:'未启用'})[s.profile]||'等待判定';
        var sec=Number(s.idle_seconds);this.idleValue.textContent=!cfg.enabled?'—':isFinite(sec)?(sec>=60?Math.floor(sec/60)+' 分 '+sec%60+' 秒':sec+' 秒'):'—';
        this.errorNode.hidden=!s.error;this.errorNode.textContent=s.error?'最近一次异常：'+s.error:'';
        var n=data.notice||{};this.noticeValue.textContent=(n.test?'测试 · ':'')+(noticeLabels[n.result]||'状态未知')+(n.time?' · '+new Date(n.time*1000).toLocaleString():'');
    },
    handleSaveApply:null,handleSave:null,handleReset:null
});
