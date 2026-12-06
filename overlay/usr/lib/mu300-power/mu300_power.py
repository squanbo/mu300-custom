#!/usr/bin/python3
"""MU300 idle-radio compatibility port, MIT.

Policy follows dikeckaan/mu300-linux mu300-power at 833616a6c03a7c0245300c5946d98ec98b09bb94.
Uses the installed kanoqwq platform control; does not manage charging, CPU, RAT or SIM policy.
"""
import contextlib
import glob
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

VERSION = '0.3.0-rc1'
CONF = Path('/etc/mu300/power-idle.json')
RUN = Path('/run/mu300-power')
DEFAULT = dict(enabled=False, battery_minutes=10, saver_minutes=5, saver_below=20,
               plugged_minutes=0, radio_off=True, notify_before_sleep=True)
NOTIFIER = '/usr/libexec/unisoc-modem/power-sleep-notify'
BUTTON_CONF = Path('/etc/mu300/button-actions.json')
BUTTON_DEFAULT = dict(power_short='led', power_long='poweroff', wifi_short='led',
                      wifi_double='band', wifi_long='hotspot', double_ms=500)
NOTICE_RESULTS = {'sent', 'disabled', 'forward_busy', 'forward_test_wait', 'duplicate',
                  'invalid_config', 'storage_failed', 'source_unavailable', 'invalid_forward_config',
                  'invalid_destination', 'delivery_failed', 'smtp_auth_failed', 'service_rejected',
                  'service_answer_missing', 'message_too_long', 'self_forward_blocked'}


def atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.new.' + str(os.getpid()))
    try:
        with temp.open('x', encoding='utf-8') as f:
            json.dump(value, f, ensure_ascii=False, separators=(',', ':'))
            f.write('\n'); f.flush(); os.fsync(f.fileno())
        os.chmod(temp, 0o600)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def load(path, fallback):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return fallback.copy()


def validate(value):
    if not isinstance(value, dict) or set(value) - set(DEFAULT):
        raise ValueError('未知配置字段')
    cfg = dict(DEFAULT, **value)
    for key in ('enabled', 'radio_off', 'notify_before_sleep'):
        if type(cfg[key]) is not bool:
            raise ValueError(key + ' 必须是布尔值')
    for key in ('battery_minutes', 'saver_minutes', 'plugged_minutes'):
        if type(cfg[key]) is not int or not 0 <= cfg[key] <= 1440:
            raise ValueError(key + ' 必须在 0–1440 分钟之间')
    if type(cfg['saver_below']) is not int or not 0 <= cfg['saver_below'] <= 100:
        raise ValueError('低电量阈值必须在 0–100 之间')
    return cfg


def config():
    return validate(load(CONF, DEFAULT))


def validate_buttons(value):
    if not isinstance(value, dict) or set(value)-set(BUTTON_DEFAULT):
        raise ValueError('未知按键配置字段')
    cfg = dict(BUTTON_DEFAULT, **value)
    for key in ('power_short', 'power_long', 'wifi_short', 'wifi_double', 'wifi_long'):
        allowed = ('none', 'led', 'band', 'hotspot', 'poweroff') if key == 'power_long' else ('none', 'led', 'band', 'hotspot')
        if cfg[key] not in allowed: raise ValueError('无效按键动作: ' + key)
    if type(cfg['double_ms']) is not int or not 250 <= cfg['double_ms'] <= 1000:
        raise ValueError('双击间隔必须在 250–1000 毫秒之间')
    return cfg


def execute(args, timeout=8, check=True, env=None):
    # Kill the complete command process group on timeout, not only its wrapper.
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            start_new_session=True, env=env)
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.communicate()
        raise RuntimeError('命令超时: ' + args[0])
    if check and proc.returncode:
        # Never include command arguments, AT replies or subscriber data in UI errors.
        raise RuntimeError('命令失败: ' + args[0] + ' (' + str(proc.returncode) + ')')
    return out.decode(errors='replace') if proc.returncode == 0 else None


def uci(name):
    return (execute(['/sbin/uci', '-q', 'get', name], check=False) or '').strip()


def supply():
    plugged = False; capacity = None; found = False
    for directory in Path('/sys/class/power_supply').glob('*'):
        try:
            kind = (directory/'type').read_text().strip()
            if kind == 'Battery':
                found = True
                capacity = int((directory/'capacity').read_text())
                plugged |= (directory/'status').read_text().strip() == 'Charging'
            elif kind in ('USB', 'Mains'):
                plugged |= (directory/'online').read_text().strip() == '1'
        except (OSError, ValueError):
            continue
    # Missing/unreadable battery is treated as externally powered (safe direction).
    return plugged or not found or capacity is None, capacity


def usb_host():
    try:
        return any(Path(p).read_text().strip() == 'configured' for p in glob.glob('/sys/class/udc/*/state'))
    except OSError:
        return True


def clients():
    if not Path('/sys/class/net/wlan0').exists():
        return 0
    text = execute(['/usr/sbin/iw', 'dev', 'wlan0', 'station', 'dump'], check=False)
    return None if text is None else sum(line.startswith('Station ') for line in text.splitlines())


def busy_platform():
    return any(Path(p).exists() for p in (
        '/run/mu300/sim-switching', '/run/mu300/sim-active-unknown',
        '/run/mu300/sim-sequence', '/run/mu300/sim-active-unknown',
        '/run/unisoc-data-sim-switch', '/run/mu300-wifi-client.active',
        '/run/mu300-wifi-scan-mode'))


def wifi_up():
    return execute(['/bin/ubus', 'call', 'hostapd.wlan0', 'get_status'], check=False) is not None


def wan_status():
    return json.loads(execute(['/bin/ubus', 'call', 'network.interface.wan', 'status']))


def service_running():
    try:
        pid = int(json.loads((RUN/'daemon.pid').read_text()))
        args = (Path('/proc')/str(pid)/'cmdline').read_bytes().split(b'\0')
        return b'daemon' in args and any(b'mu300_power.py' in a for a in args)
    except (OSError, ValueError, TypeError):
        return False


def policy(cfg, plugged, capacity):
    if plugged:
        return 'plugged', cfg['plugged_minutes']
    if capacity is not None and cfg['saver_below'] and capacity < cfg['saver_below']:
        return 'saver', cfg['saver_minutes']
    return 'battery', cfg['battery_minutes']


def sleep_notice(radio_off, slot, test=False):
    """Wait for the configured sender BEFORE changing any network interface."""
    started = time.monotonic()
    request = dict(id=os.urandom(16).hex(), slot=int(slot), radio_off=int(radio_off), test=int(test))
    result = dict(time=int(time.time()), test=test, result='delivery_failed')
    try:
        if not Path(NOTIFIER).is_file():
            result['result'] = 'forward_unavailable'
        else:
            # The shared execute helper has no stdin API; this call needs only
            # fixed event metadata, never a credential or a shell command.
            proc = subprocess.Popen([NOTIFIER], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, start_new_session=True)
            try:
                out, _ = proc.communicate(json.dumps(request).encode(), timeout=25)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(ProcessLookupError): os.killpg(proc.pid, signal.SIGKILL)
                proc.communicate()
                result['result'] = 'timeout'
            else:
                reply = json.loads(out.decode()) if proc.returncode == 0 else {}
                if not isinstance(reply, dict): raise ValueError('invalid sender reply')
                code = reply.get('result', 'delivery_failed')
                result['result'] = code if code in NOTICE_RESULTS else 'delivery_failed'
                result['sent'] = result['result'] == 'sent' and bool(reply.get('ok'))
    except (OSError, ValueError):
        result['result'] = 'delivery_failed'
    result['sent'] = bool(result.get('sent'))
    result['elapsed_ms'] = round((time.monotonic()-started)*1000)
    atomic(RUN/'last-sleep-notice.json', result)
    return result


@contextlib.contextmanager
def lock(name, nonblock=False):
    import fcntl
    RUN.mkdir(parents=True, exist_ok=True)
    with (RUN/name).open('a') as f:
        fcntl.flock(f, fcntl.LOCK_EX | (fcntl.LOCK_NB if nonblock else 0))
        yield


class Controller:
    def __init__(self):
        self.state = load(RUN/'state.json', dict(state='active', since=time.monotonic()))
        self.last_activity = time.monotonic()
        self.last_plugged = None
        self.stopping = False
        self.retry_at = 0

    def save(self):
        atomic(RUN/'state.json', self.state)

    def inputs(self):
        plugged, capacity = supply()
        usb = usb_host()
        count = None if usb else clients()
        active = usb or count is None or count > 0 or busy_platform()
        return dict(plugged=plugged, capacity=capacity, stations=count, usb=usb, active=active)

    def restore(self, reason):
        if self.state['state'] == 'active':
            self.last_activity = time.monotonic()
            return
        self.state.update(state='waking', reason=reason)
        self.save()
        errors = []
        if self.state.get('wifi_restore'):
            try:
                if not wifi_up():
                    execute(['/sbin/wifi', 'up'], 40)
                    deadline = time.monotonic() + 20
                    while not wifi_up():
                        if time.monotonic() >= deadline:
                            raise RuntimeError('Wi-Fi 未恢复，请通过 USB 检查')
                        time.sleep(1)
                self.state['wifi_restore'] = False
                self.save()
            except Exception as exc:
                errors.append(str(exc))
        if self.state.get('radio_restore'):
            try:
                env = os.environ.copy()
                env['MU300_SIM_SLOT'] = str(self.state['sim_slot'])
                # Child's explicit slot is passed through env, never a shell string.
                execute(['/opt/mu300/bin/mobile-data', 'power-resume'], 100, env=env)
                self.state['radio_restore'] = False
                self.save()
            except Exception as exc:
                errors.append(str(exc))
        if not self.state.get('radio_restore') and self.state.get('wan_restore'):
            try:
                execute(['/sbin/ifup', 'wan'], 20)
                self.state['wan_restore'] = False
                self.save()
            except Exception as exc:
                errors.append(str(exc))
        if errors:
            self.state['error'] = '; '.join(errors)
            self.retry_at = time.monotonic() + 30
        else:
            self.state = dict(state='active', reason=reason, since=time.monotonic())
            self.last_activity = time.monotonic()
        self.save()

    def enter(self, cfg):
        # Recheck immediately before changes. Unknown client/SIM state prevents sleep.
        initial_input = self.inputs()
        if initial_input['active']:
            self.last_activity = time.monotonic(); return
        if uci('unisoc_modem.main.dual_standby') == '1':
            raise RuntimeError('兼容版暂不休眠双卡双待，保持网络开启')
        slot = uci('unisoc_modem.main.data_sim') or '0'
        if slot not in ('0', '1'):
            raise RuntimeError('数据 SIM 不明确，保持网络开启')
        wan = wan_status()
        if wan.get('pending'):
            raise RuntimeError('蜂窝拨号中，稍后再判断空闲')
        if cfg['notify_before_sleep']:
            initial_cfg = cfg.copy()
            # No restoration ownership yet: the radios are still untouched.
            self.state = dict(state='notifying', reason='正在发送即将休眠通知', since=time.monotonic())
            self.save()
            sleep_notice(cfg['radio_off'], slot)
            # A key, USB/client, new policy or SIM transaction may arrive while
            # the network send is waiting. Never disconnect such a new client.
            cfg = config()
            fresh = self.inputs()
            _, minutes = policy(cfg, fresh['plugged'], fresh['capacity'])
            changed_slot = (uci('unisoc_modem.main.data_sim') or '0') != slot
            wan = wan_status()
            if (self.stopping or cfg != initial_cfg or fresh['plugged'] != initial_input['plugged'] or
                    not cfg['enabled'] or fresh['active'] or
                    (RUN/'wake').exists() or not minutes or
                    time.monotonic()-self.last_activity < minutes*60 or changed_slot or
                    uci('unisoc_modem.main.dual_standby') == '1' or wan.get('pending')):
                self.state = dict(state='active', reason='通知后活动或策略有变化，已取消休眠', since=time.monotonic())
                self.last_activity = time.monotonic()
                (RUN/'wake').unlink(missing_ok=True)
                self.save()
                return
        self.state = dict(state='entering', reason='无客户端，进入空闲', since=time.monotonic(),
                          wifi_restore=wifi_up(), radio_restore=False,
                          wan_restore=False, sim_slot=int(slot))
        self.save()
        try:
            if self.state['wifi_restore']:
                execute(['/sbin/wifi', 'down'], 40)
            if cfg['radio_off']:
                self.state['wan_restore'] = bool(wan.get('up') or wan.get('autostart'))
                self.save()
                if self.state['wan_restore']:
                    execute(['/sbin/ifdown', 'wan'], 40)
                # Mark restoration BEFORE RF mutation, including interrupted entry.
                self.state['radio_restore'] = True
                self.save()
                env = dict(os.environ, MU300_SIM_SLOT=slot)
                execute(['/opt/mu300/bin/mobile-data', 'power-suspend'], 60, env=env)
            self.state.update(state='idle', reason='空闲节电，按键或 USB 唤醒')
            self.save()
        except Exception:
            self.restore('进入休眠未完成，恢复网络')
            raise

    def tick(self):
        # A standalone wake may have completed while the daemon was restarting.
        latest = load(RUN/'state.json', self.state)
        if latest['state'] == 'active' and self.state['state'] != 'active':
            self.last_activity = time.monotonic()
        self.state = latest
        try:
            cfg = config()
        except Exception:
            self.restore('配置无效，恢复网络')
            raise
        if not cfg['enabled'] and self.state['state'] == 'active':
            self.state.update(profile='disabled', idle_seconds=0)
            self.last_activity = time.monotonic()
            (RUN/'wake').unlink(missing_ok=True)
            self.save()
            return
        inp = self.inputs(); now = time.monotonic()
        profile, minutes = policy(cfg, inp['plugged'], inp['capacity'])
        wake = (RUN/'wake').exists()
        plugged_edge = self.last_plugged is False and inp['plugged']
        self.last_plugged = inp['plugged']
        if self.state['state'] != 'active':
            reason = None
            if not cfg['enabled']: reason = '已禁用，恢复网络'
            elif minutes == 0: reason = '当前策略不休眠，恢复网络'
            elif wake: reason = '按键或手动唤醒'
            elif inp['active']: reason = 'USB 或客户端唤醒'
            elif plugged_edge: reason = '接入外部电源唤醒'
            elif self.state['state'] in ('notifying', 'entering', 'waking'): reason = '继续恢复网络'
            if reason and now >= self.retry_at:
                self.restore(reason)
                if self.state['state'] == 'active': (RUN/'wake').unlink(missing_ok=True)
            return
        if wake or inp['active']:
            self.last_activity = now
            (RUN/'wake').unlink(missing_ok=True)
        if cfg['enabled'] and minutes and not inp['active'] and now-self.last_activity >= minutes*60:
            self.enter(cfg)
        self.state.update(profile=profile, idle_seconds=max(0, int(time.monotonic()-self.last_activity)))
        self.save()

    def daemon(self):
        with lock('daemon.lock', nonblock=True):
            atomic(RUN/'daemon.pid', os.getpid())
            def stop(*_): self.stopping = True
            signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop)
            try:
                while not self.stopping:
                    try:
                        with lock('operation.lock'): self.tick()
                    except Exception as exc:
                        self.state['error'] = str(exc); self.save()
                    for _ in range(10):
                        if self.stopping: break
                        time.sleep(1)
            finally:
                if not (RUN/'shutdown').exists() and not Path('/run/procd_shutdown').exists():
                    with lock('operation.lock'): self.restore('服务停止，恢复网络')
                (RUN/'daemon.pid').unlink(missing_ok=True)


def status():
    state = load(RUN/'state.json', dict(state='not-running'))
    return dict(ok=True, version=VERSION, config=config(), status=state, running=service_running(),
                notice=load(RUN/'last-sleep-notice.json', dict(result='never', sent=False)),
                wake_method='短按电源/Wi-Fi键、USB电脑或接入电源；最长约10秒开始恢复',
                scope='空闲关闭无线电；不涉及系统挂起、充电、CPU或制式设置')


def main(args):
    cmd = args[0] if args else 'status'
    if cmd == 'status': return status()
    if cmd == 'version': return dict(ok=True, version=VERSION)
    if cmd == 'buttons-get':
        saved = BUTTON_CONF
        if not saved.exists():
            archives = sorted(saved.parent.glob('button-actions.saved.*.json'),
                              key=lambda p:p.stat().st_mtime, reverse=True)
            if archives: saved = archives[0]
        return dict(ok=True, mode='custom' if BUTTON_CONF.exists() else 'upstream',
                    config=validate_buttons(load(saved, BUTTON_DEFAULT)))
    if cmd == 'buttons-use-upstream':
        with lock('buttons-config.lock'):
            if BUTTON_CONF.exists():
                archive = BUTTON_CONF.with_name('button-actions.saved.'+str(int(time.time()))+'.'+os.urandom(4).hex()+'.json')
                os.replace(BUTTON_CONF, archive)
        return dict(ok=True, mode='upstream')
    if cmd == 'buttons-configure':
        value = json.loads(sys.stdin.read(8193))
        if isinstance(value, dict): value.pop('ubus_rpc_session', None)
        cfg = validate_buttons(value)
        with lock('buttons-config.lock'): atomic(BUTTON_CONF, cfg)
        return dict(ok=True, config=cfg)
    if cmd == 'notice-test':
        slot = uci('unisoc_modem.main.data_sim') or '0'
        if slot not in ('0', '1'): raise ValueError('数据 SIM 不明确')
        result = sleep_notice(config()['radio_off'], slot, test=True)
        return dict(ok=result['sent'], notice=result)
    if cmd in ('request-wake', 'wake'):
        RUN.mkdir(parents=True, exist_ok=True); (RUN/'wake').touch()
        if not service_running():
            if cmd == 'request-wake':
                subprocess.Popen([sys.executable, str(Path(__file__).resolve()), 'wake'],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
            else:
                with lock('operation.lock'):
                    controller = Controller()
                    controller.restore('独立唤醒，恢复网络')
                    if controller.state['state'] == 'active': (RUN/'wake').unlink(missing_ok=True)
                return status()
        return dict(ok=True, pending=True)
    if cmd == 'configure':
        value = json.loads(sys.stdin.read(8193))
        # HTTP/LuCI calls carry rpcd's authenticated-session metadata. Keep
        # configuration validation strict after removing only this known key.
        if isinstance(value, dict):
            value.pop('ubus_rpc_session', None)
        cfg = validate(value)
        with lock('config.lock'): atomic(CONF, cfg)
        if not cfg['enabled']: (RUN/'wake').touch()
        return dict(ok=True, config=cfg)
    if cmd == 'daemon': Controller().daemon(); return dict(ok=True)
    raise ValueError('用法: mu300-power status|wake|configure|notice-test|daemon|version')


if __name__ == '__main__':
    try:
        print(json.dumps(main(sys.argv[1:]), ensure_ascii=False))
    except Exception as exc:
        print(json.dumps(dict(ok=False, error=str(exc)), ensure_ascii=False))
        sys.exit(1)
