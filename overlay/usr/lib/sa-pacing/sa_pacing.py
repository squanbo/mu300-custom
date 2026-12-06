#!/usr/bin/python3
"""Bounded SIPA pacing control. No AT command, module reload or radio change."""
import contextlib
import json
import os
from pathlib import Path
import sys

PARAM = Path('/sys/module/sipa_eth/parameters')
VERSION = Path('/sys/module/sipa_eth/version')
CONF = Path('/etc/mu300/sa-pacing.json')
LOCK = Path('/run/sa-pacing-control.lock')
NAMES = ('sa_gap_us', 'sa_pace_min', 'sa_pace_max', 'sa_prev_max')
DEFAULT = dict(restore_on_boot=False, enabled=False)
ON = dict(sa_gap_us=1000, sa_pace_min=128, sa_pace_max=1400, sa_prev_max=1400)


def config():
    try:
        value = json.loads(CONF.read_text())
    except FileNotFoundError:
        return DEFAULT.copy()
    if (not isinstance(value, dict) or set(value) != set(DEFAULT) or
            any(type(value[k]) is not bool for k in DEFAULT)):
        raise ValueError('SA 延迟保存设置无效')
    return value


def parameters():
    if VERSION.read_text().strip() != 'sa-pacing-0.1.0':
        raise ValueError('未加载受支持的 SA pacing 补丁驱动')
    values = {name:int((PARAM/name).read_text()) for name in NAMES}
    if not 0 <= values['sa_gap_us'] <= 1000:
        raise ValueError('SA 延迟参数超出支持范围')
    return values


def get():
    cfg = config()
    try:
        values = parameters()
    except (OSError, ValueError) as exc:
        return dict(ok=True, available=False, error='驱动不可用：' + str(exc), config=cfg)
    return dict(ok=True, available=True, enabled=values['sa_gap_us'] > 0,
                gap_us=values['sa_gap_us'], parameters=values, config=cfg, scope='global')


def write(name, value):
    with (PARAM/name).open('w') as stream:
        stream.write(str(value)+'\n')


def runtime(enabled):
    old = parameters()
    write('sa_gap_us', 0)
    if enabled:
        for name in NAMES[1:]: write(name, ON[name])
        write('sa_gap_us', ON['sa_gap_us'])
    actual = parameters()
    expected = ON if enabled else dict(old, sa_gap_us=0)
    if actual != expected:
        raise RuntimeError('驱动参数回读不一致')


def rollback(values):
    write('sa_gap_us', 0)
    for name in NAMES[1:]: write(name, values[name])
    write('sa_gap_us', values['sa_gap_us'])
    if parameters() != values:
        raise RuntimeError('原参数恢复失败，请通过 SSH 检查')


def save(value):
    CONF.parent.mkdir(parents=True, exist_ok=True)
    temp = CONF.with_name(CONF.name+'.new.'+str(os.getpid()))
    try:
        with temp.open('x') as stream:
            json.dump(value, stream, separators=(',', ':'))
            stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
        os.chmod(temp, 0o600)
        os.replace(temp, CONF)
    finally:
        temp.unlink(missing_ok=True)


@contextlib.contextmanager
def lock():
    import fcntl
    with LOCK.open('a') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def apply(enabled, restore_on_boot):
    if type(enabled) is not bool or type(restore_on_boot) is not bool:
        raise ValueError('开关值必须是布尔值')
    with lock():
        old = parameters()
        # Validate an existing configuration before altering the loaded driver.
        config()
        try:
            runtime(enabled)
            save(dict(enabled=enabled, restore_on_boot=restore_on_boot))
        except Exception as exc:
            try:
                rollback(old)
            except Exception as recovery:
                raise RuntimeError(str(exc)+'；'+str(recovery)) from exc
            raise
        return get()


def restore():
    with lock():
        cfg = config()
        if not cfg['restore_on_boot']:
            return dict(ok=True, skipped=True)
        old = parameters()
        try:
            runtime(cfg['enabled'])
        except Exception:
            rollback(old)
            raise
        return get()


def main(args):
    action = args[0] if args else 'get'
    if action == 'get': return get()
    if action == 'restore': return restore()
    if action == 'set':
        raw = sys.stdin.read(4097)
        if len(raw) > 4096: raise ValueError('请求过长')
        value = json.loads(raw)
        # rpcd adds authentication metadata to HTTP/LuCI calls. Authorization
        # belongs to rpcd/ACL; never store the token in the domain config.
        if isinstance(value, dict):
            value.pop('ubus_rpc_session', None)
        if not isinstance(value, dict) or set(value) != {'enabled', 'restore_on_boot'}:
            raise ValueError('请求字段不正确')
        return apply(value['enabled'], value['restore_on_boot'])
    raise ValueError('未知 SA 延迟操作')


if __name__ == '__main__':
    try:
        print(json.dumps(main(sys.argv[1:]), ensure_ascii=False))
    except Exception as exc:
        print(json.dumps(dict(ok=False, error=str(exc)), ensure_ascii=False))
        sys.exit(1)
