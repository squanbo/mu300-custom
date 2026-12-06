'use strict';
'require baseclass';
'require rpc';
'require mu300.refresh as R';

var get = rpc.declare({object: 'unisoc-sa-pacing', method: 'get', expect: {}});
var set = rpc.declare({object: 'unisoc-sa-pacing', method: 'set', params: ['enabled', 'restore_on_boot'], expect: {}});

return baseclass.extend({
    mount: function(container, options) {
        options = options || {};
        var disposed = false, busy = false, ready = false, dirty = false, epoch = 0;
        var enabled = E('input', {type: 'checkbox', disabled: true});
        var remember = E('input', {type: 'checkbox', disabled: true});
        var state = E('div', {class: 'mud-note', role: 'status'}, ['读取 SA 延迟状态…']);
        var apply = E('button', {type: 'button', class: 'mud-btn', disabled: true}, ['应用 SA 延迟设置']);
        var refresh = E('button', {type: 'button', class: 'mud-btn'}, ['刷新']);
        var cfgNote = E('div', {class: 'mud-note'});
        var root = E('div', {class: 'mud-sec'}, [
            E('h3', {}, ['SA 发送延迟（实验性）']),
            state,
            E('p', {}, [E('label', {}, [enabled, ' 启用 1 毫秒发送延迟'])]),
            E('p', {}, [E('label', {}, [remember, ' 开机自动恢复此处保存的开关状态'])]),
            cfgNote,
            E('div', {class: 'mud-ctl', style: 'max-width:420px'}, [apply, refresh]),
            E('div', {class: 'mud-note'}, ['用于已验证的 SA 下 HTTPS BAD_RECORD_MAC 规避。立即生效，无需重启蜂窝；可能降低吞吐、增加 CPU 开销。此项全局生效，不随查看的 SIM 切换；不会更改 SA/NSA 网络模式。'])
        ]);
        container.appendChild(root);
        function controls() {
            enabled.disabled = remember.disabled = !ready || busy;
            apply.disabled = !ready || busy || !dirty;
            refresh.disabled = busy;
        }
        function feedback(message, kind) { if (options.notify) options.notify(message, kind); }
        function paint(value, force) {
            if (disposed) return;
            if (!value || !value.ok) throw new Error(value && value.error || 'SA 延迟状态读取失败');
            ready = !!value.available;
            if (!ready) {
                state.textContent = value.error || '未加载 SA pacing 补丁驱动';
                cfgNote.textContent = '开关不可用；网络锁定的其他功能可继续使用。';
                controls(); return;
            }
            state.textContent = '当前：' + (value.enabled ? '已开启（' + value.gap_us + ' 微秒）' : '已关闭');
            var saved = value.config || {};
            cfgNote.textContent = saved.restore_on_boot ?
                '已保存：开机自动' + (saved.enabled ? '开启' : '关闭') + '；与网络模式的“开机自动应用”独立。' :
                '未启用开机恢复：重启后使用驱动默认关闭状态。';
            if (force || !dirty) {
                enabled.checked = !!value.enabled;
                remember.checked = !!saved.restore_on_boot;
                dirty = false;
            }
            controls();
        }
        function failure(error) {
            if (disposed) return;
            state.textContent = 'SA 延迟操作失败：' + (error && error.message || String(error));
            feedback(state.textContent, 'error'); controls();
        }
        function load(force) {
            if (disposed || busy) return Promise.resolve();
            var ticket = epoch;
            return get().then(function(value) {
                if (ticket === epoch && !busy) paint(value, force);
            }).catch(function(error) {
                if (ticket !== epoch || busy) return;
                ready = false; failure(error);
            });
        }
        enabled.addEventListener('change', function() { dirty = true; controls(); });
        remember.addEventListener('change', function() { dirty = true; controls(); });
        refresh.addEventListener('click', function() { load(true); });
        apply.addEventListener('click', function() {
            if (!ready || busy) return;
            epoch++; busy = true; controls();
            state.textContent = '正在应用 SA 延迟设置…';
            return set(enabled.checked, remember.checked).then(function(value) {
                if (disposed) return;
                paint(value, true);
                feedback('SA 延迟设置已生效', 'success');
            }).catch(failure).finally(function() {
                busy = false; controls();
                // Re-read actual runtime state even when a response was lost.
                if (!disposed) return load(false);
            });
        });
        var active = function() { return !disposed && container.isConnected; };
        load(true);
        var stop = R.poll(function() { return load(false); }, function() {}, function() { return 5000; }, null, null, active);
        return {dispose: function() { disposed = true; if (stop) stop(); }};
    }
});
