# 构建与发布

## 源码包

```sh
python tools/check.py
python -m unittest discover -s tests -v
node tests/sa-ui.cjs
bash tests/mobile-power.sh
python tools/bundle.py
```

输出在`.gpt/dist/`。源码ZIP不是OTA，不应上传到路由器刷写。

## SA内核模块

GitHub → Actions → Build pinned SA module → Run workflow。工作流使用Ubuntu26.04容器的GCC15.2.0，为锁定内核构建真实导出表，再编译补丁模块；不伪造符号、不忽略modpost错误。

模块构建证据和哈希从Actions artifact下载到`.gpt/module/`。当前验证过的SHA256在reference/target.json。新构建如果哈希变化，需要解释差异并重新检查ABI与实机行为，不能直接放宽校验。

内核补丁对应GPL-2.0。完整对应源码来自project.json固定的上游、kernel.org的6.18.54源码、本仓库内核补丁及reference内核配置；构建步骤保留在scripts/build-ci.sh。

## 生成OTA

在Linux环境准备可信的、完整解压的同设备系列旧发布包和目标发布包，并保留目标包内的官方OTA后端。以下路径都是本地示例，不是下载地址：

```sh
python tools/build_ota.py \
  --base-release .gpt/releases/current \
  --new-release .gpt/releases/upstream-target \
  --backend .gpt/releases/upstream-target/tools/backend \
  --module .gpt/module/sipa_eth.ko \
  --output .gpt/dist/update.ota
```

`--backend`指向实际含有engine.py及generator/的可信官方后端目录；上游包目录布局不同时应调整该参数。不要从不明来源单独下载更新器。

工具检查目标源码提交、内核、四个原始脚本哈希和验证模块哈希，生成包含overlay、init自启动链接和定制版本标记的新rootfs，再调用官方差分生成器。目标是`.gpt/ota/target-release/`，不会访问路由器或修改输入完整包。

重复生成前先审阅上次结果，给`.gpt/ota/`换一个任务目录或移走旧暂存目录；工具不会静默覆盖它。`--without-module`只出现在rootfs准备器，用于测试，不是可发布SA构建选项。

新默认配置置于完整目标rootfs，差分生成器按上游保护规则保留已有配置；不要把真实设备的/etc拷入公共rootfs。

新版本迁移步骤见[UPDATING.md](UPDATING.md)。任一校验失败时应修正源码或基线，不要跳过检查。

## 隔离设备测试

在含有ucode、uloop、socket、fs及jshn的测试OpenWrt环境：

```sh
python tests/device_fixtures.py --rootfs .gpt/prepared-rootfs
```

该rootfs需事先通过tools/rootfs.py准备。输入、LED、radio和sender均替换为桩，结果写在.gpt/device-fixtures/，不实际休眠或发送消息。真实发送和物理按键全链路另行验收。

## 发布检查

1. 更新project版本、CHANGELOG和适用基线，完成源码检查及人工隐私审阅。
2. 等待Actions CI通过；记录模块构建和实机验证边界。
3. 设备端用官方引擎inspect检查OTA，确认起始版本、冲突与空间。
4. 创建GitHub Release，附OTA、SHA256及源码包，写明base_version、target_version和内核。
5. 不将设备日志、备份、配置、厂商固件/NV或连接凭据作为Release附件。

当前CI会生成源码artifact，内核工作流可手动运行；没有自动联网下载任意固件并发布OTA的工作流，OTA发布前仍需按上述流程生成和验证。
