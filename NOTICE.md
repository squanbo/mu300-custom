# 来源、版权与许可

- 系统基线：[kanoqwq/mu300-linux](https://github.com/kanoqwq/mu300-linux)，固定提交见project.json；项目本身源自dikeckaan/mu300-linux。
- 空闲策略参考dikeckaan/mu300-linux的mu300-power，提交833616a6c03a7c0245300c5946d98ec98b09bb94；本仓库是适配kanoqwq接口的兼容实现，不包含上游全部充电/CPU管理功能。
- 按键事件基于kanoqwq分支mu300-sysd；该文件标注事件核心来源为liuwang97/cpu-load ccf89bb6。补丁保留上下文与来源，不替换其热保护策略。
- 短信发送器、锁定页面上下文来自锁定上游；本项目只通过补丁扩展接口，复用其TLS、模板、日志、权限和AT所有权约束。
- SA问题参考[dikeckaan/mu300-linux #496](https://github.com/dikeckaan/mu300-linux/issues/496)。内核修改遵循GPL-2.0-only，完整文本在LICENSES/GPL-2.0-only.txt；其余原有代码保留原作者许可。
- 本仓库新增工具、页面和兼容代码按MIT提供；保留dikeckaan的MIT许可文本。不以squanbo署名覆盖其他作者版权。
- 不分发设备的Android厂商文件、基带固件、NV、校准、个人配置或固件备份。

构建内核对应源码的位置、版本、配置及步骤在scripts/build-ci.sh、reference/target.json与docs/BUILDING.md中。不能仅凭本项目名称推断支持所有MU300机型或所有内核。
