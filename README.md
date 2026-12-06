# mu300-custom

基于 [kanoqwq/mu300-linux](https://github.com/kanoqwq/mu300-linux) 的个人补丁项目：继续使用 **5G SA**，并提供空闲节电、休眠前通知和可配置实体按键。

本仓库保存源码补丁、LuCI 页面、构建与验证工具。系统基线来自上游；不会把整个上游源码或设备固件备份复制进仓库。公开发布包不包含密码、Token、收件人、短信或个人配置。

## 功能

| 功能 | 内容 |
| --- | --- |
| SA TLS 规避补丁 | SIPA TX pacing，默认关闭；网络锁定页可开关并选择开机恢复。用于特定 5G SA 下 TLS BAD_RECORD_MAC 的发送时序问题，不代表已修复基带固件 |
| 空闲节电 | 没有 Wi-Fi 客户端和 USB 电脑连接时按供电策略关闭热点/蜂窝；恢复自己关闭的接口，保留用户原有权限和设置 |
| 休眠前通知 | 关闭网络前复用短信转发渠道；等待最多25秒，失败不无限阻塞，不自动重发；发送后重新检查活动，必要时取消休眠 |
| 按键设置 | 自选电源单击/长按、Wi-Fi 单击/双击/长按动作；Wi-Fi 单击默认只亮灯，双击默认切频 |
| 唤醒修复 | 接入当前固件真正运行的 mu300-sysd；节电中先唤醒，不同时执行 Wi-Fi 切频/热点开关；保留守护进程异常后的独立恢复路径 |

## 当前适用范围

- 上游源码：`b91e2974ef13552c18a34e3ac6184fdfe6bb5e30`，以 `project.json` 为准。
- 参考系统：MU300/U30 Air 系列的 OpenWrt 25.12.5，ARM64，内核 **6.18.54**。实机验证来自一台 U30 Air；其他机型未完成同等验收。
- SA 模块：`sa-pacing-0.1.0`。构建配置、源码哈希及已验证模块哈希在 `reference/target.json`。
- 上游参考镜像有 `source_dirty=true`：相同内核版本号和 vermagic 不能单独证明 ABI 兼容。
- 射频节电采用 kanoqwq 分支现有 AT/锁/权限接口，不接管充电、CPU、SA/NSA 或 SIM 策略。双卡双待等不确定状态跳过自动休眠。

**不要将当前模块或旧 OTA 直接用于任意新版内核。** 基线校验不通过时先迁移源码补丁，再重新编译和验证。

## 获取与使用

从本仓库 [Releases](https://github.com/squanbo/mu300-custom/releases) 获取适用于自己起始版本的 OTA，并核对 SHA256。

1. 备份配置，保持稳定供电及 USB 连接。
2. 在 LuCI「系统 → 系统补丁」导入 `.ota`，核对机型、起始版本、目标版本、变更和空间检查。
3. 应用后按页面提示重启。不要使用普通 OpenWrt 的 `sysupgrade`。
4. 检查 SA HTTPS、短信转发、节电与物理按键唤醒。配置保留不等于修改过的系统代码永远保留。

源码 ZIP 和 Actions 的 source artifact **不是可刷入固件**；它们不带 SA 内核模块。OTA 必须由匹配的完整发布包和验证过的模块生成。

页面：

- 网络锁定/SA 开关：`/cgi-bin/luci/admin/modem/locks`
- 空闲节电/通知：`/cgi-bin/luci/admin/system/mu300-power`
- 按键设置：`/cgi-bin/luci/admin/system/mu300-buttons`

公开默认配置关闭自动节电和 SA pacing，通知选项默认开启但仍要求短信转发渠道本身已启用。升级保留已有配置，不把某台设备的策略作为公共默认。

## 按键与通知

Wi-Fi 单击只亮灯，双击切换2.4/5GHz，长按约3秒切换热点开关；电源单击亮灯，长按默认关机。可在页面更改，保存不立即执行动作，下一次按键生效。双击间隔250–1000ms，默认500ms，单击等待此间隔后确认。

节电中，电源短按、Wi-Fi短按/长按始终先唤醒；电源长按按配置处理。切频/热点开关会断开Wi-Fi，关机需要重新开机。不要把“关机”与本项目的无线电节电混为一谈。

休眠通知使用已配置的短信转发目标；共享模式走共享配置，分卡模式走当前数据SIM对应配置。可以是Webhook/Telegram、钉钉、邮件或原转发器支持的短信渠道。没有单独硬编码收件人或机器人Token，沿用原TLS和服务响应校验。短信渠道仍受原适配器长度限制。

通知是“即将休眠”提示；发送后有人接入会取消休眠，所以收到通知不代表一定已经休眠。测试按钮明确发送测试消息，不实际关闭无线电。关闭蜂窝后远程请求不能唤醒，请保留按键或USB恢复条件。

## 本地验证

需要 Python 3.12+、Node.js、Bash；不需要路由器凭据。

```sh
python tools/check.py
python -m unittest discover -s tests -v
node tests/sa-ui.cjs
bash tests/mobile-power.sh
python tools/bundle.py
```

临时文件和构建输出全部位于 `.gpt/`。检查包含源码语法、配置白名单、通知顺序/超时、活动取消休眠、接口恢复、按键配置、精确补丁应用与常见凭据模式。模式扫描不能代替发布前人工审阅。

## GitHub Actions

- **Validate public source**：提交/PR运行检查、测试并上传源码包。
- **Build pinned SA module**：手动运行，为当前锁定的6.18.54配置构建内核导出及SIPA模块，保存编译证据。首次构建较久，后续使用SDK缓存；不是任意新内核的通用编译器。

没有自动刷机、自动合并上游或自动发布未验证驱动。模块产物需检查ABI并完成实机验证后才能更新验证哈希与生成OTA。

详细流程：[更新与迁移](docs/UPDATING.md) · [构建OTA](docs/BUILDING.md) · [验证边界](docs/VALIDATION.md) · [来源与许可](NOTICE.md)。
