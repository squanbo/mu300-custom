# 构建与发布

## 源码包

先检出project.json固定的上游（包括installer子模块），例如放在`.gpt/upstream/`，执行：

```sh
python tools/check.py
python tools/check_upstream.py --source .gpt/upstream --emit
python -m unittest discover -s tests -v
node tests/sa-ui.cjs
bash tests/mobile-power.sh
python tools/bundle.py
```

输出在`.gpt/dist/`。源码ZIP不是OTA，不应上传到路由器刷写。

## SA内核模块

GitHub → Actions → Build pinned SA module → Run workflow。工作流使用Ubuntu26.04容器的GCC15.2.0，为锁定内核构建真实导出表，再编译补丁模块；不伪造符号、不忽略modpost错误。

模块构建证据和哈希从Actions artifact下载到`.gpt/module/`。0.3.0候选版有`upstream/`与`sa-pacing/`两组，每组必须同时提供`sipa-core.ko`和`sipa_eth.ko`。`build-receipt.json`记录模块来源47a96b3、内核参考b91e2974、配置及每个模块SHA256。新模块尚未实机验证；历史验证哈希不能沿用。

内核补丁对应GPL-2.0。驱动源码来自project.json固定的上游；旧 Image 兼容构建的内核port/patches来源在reference/target.json单独记录，再配合kernel.org的6.18.54、本仓库补丁与reference配置。构建步骤在scripts/build-ci.sh。收据不证明实机加载或与source_dirty参考设备的全部ABI一致。

## 完整系统构建条件

2026-12-06检查：该fork的公开Releases为空，本地没有对应47a96b3的完整固件ZIP。Windows主机未配置可用WSL/Docker；上游完整发行入口`tools/build-release.py`要求Linux/WSL。GitHub Actions可承担独立编译，但不会自动补齐外部输入。

上游`tools/build-layout.json`和`input_check()`还要求：

- MU300原始boot/misc材料、busybox、firmware、android-subset及恢复工具运行库；这些是构建输入类别，不表示可把私人备份公开。
- logdw、bt-init、keys、atd-io等辅助程序及所要求的源码回执。
- 对应内核的Image及完整配套WCN/WLAN/蓝牙/Mali等模块。
- Wi-Fi、iwinfo、block-mount、lpac、蓝牙decoder等产物，源码指纹和校验收据。
- 当前installer子模块对应的原生安装器产物与源码指纹；完整发行还校验Android安装器及Diff Studio。

缺失输入时按官方构建器停止。准备可信材料后，用显式`--config`登记新机器的输入路径，经`plan`、`check`再构建和组包。不能伪造回执、修改旧包提交号，或用另一发行源旧固件补齐而不说明。

目前可独立完成源码迁移、回归和新版SIPA兼容性模块构建。若以旧系统测试新版驱动，交付必须明确标为驱动回移试验包；它不代表完整47a96b3系统。

## 生成OTA

在Linux环境准备可信的、完整解压的同设备系列旧发布包和目标发布包，并保留目标包内的官方OTA后端。以下路径都是本地示例，不是下载地址：

```sh
python tools/build_ota.py \
  --base-release .gpt/releases/current \
  --new-release .gpt/releases/upstream-target \
  --backend .gpt/releases/upstream-target/tools/backend \
  --module-dir .gpt/module/sa-pacing \
  --receipt .gpt/module/build-receipt.json \
  --profile sa-pacing \
  --experimental \
  --output .gpt/dist/update.ota
```

`--backend`指向实际含有engine.py及generator/的可信官方后端目录；上游包目录布局不同时应调整该参数。不要从不明来源单独下载更新器。

`--experimental`只允许生成明确标注待实机验证的候选包，不能作为稳定发布的验证替代。没有该参数时，必须已有匹配的成对实机验证哈希。

工具检查目标源码提交、内核、六个原始脚本哈希和成对模块收据，生成rootfs，并将同一对模块写入boot ramdisk后读回检查；核对原Image与诊断区域不变，再调用官方差分生成器。目标在`.gpt/ota/target-release/`，不会访问路由器或修改输入包。

当前收据对应旧参考Image，工具还要求目标包有可核验的`kernel_source_commit`与该参考一致。真正全新47a96b3内核必须独立重建并更新匹配关系，不能为让检查通过而给旧包添加虚假来源字段。上面的命令是材料齐备时的接口示例，当前没有可直接用于完整新版系统的目标包。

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
