#!/usr/bin/env bash
set -euo pipefail
project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
work="$project/.gpt/ci-build"
artifacts="$project/.gpt/artifacts"
mkdir -p "$work" "$artifacts"
exec > >(tee "$artifacts/build.log") 2>&1
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-
export KBUILD_BUILD_USER=sa-pacing KBUILD_BUILD_HOST=github-actions
export KBUILD_BUILD_VERSION=71
export KBUILD_BUILD_TIMESTAMP='Tue Nov 17 19:01:56 UTC 2026'
export LOCALVERSION=
jobs=${BUILD_JOBS:-$(nproc)}
kv=6.18.54
commit=47a96b3289bdbf6386fc9010ab43731bc98a7410
source="$work/mu300-linux"
kernel_ref=b91e2974ef13552c18a34e3ac6184fdfe6bb5e30
kernel_port="$work/kernel-port-reference"
kernel="$work/linux-$kv"
out="$work/kernel-out"
sdk="$project/.gpt/kernel-sdk.tar.gz"
compiler=$(${CROSS_COMPILE}gcc -dumpfullversion)
[[ "$compiler" == 15.2.0 ]] || { echo "Expected GCC 15.2.0, got $compiler" >&2; exit 1; }
${CROSS_COMPILE}gcc --version | head -n 1
${CROSS_COMPILE}ld --version | head -n 1
if [[ ! -d "$source/.git" ]]; then
    git init "$source"
    git -C "$source" remote add origin https://github.com/kanoqwq/mu300-linux.git
    git -C "$source" fetch --depth 1 origin "$commit"
    git -C "$source" checkout --detach FETCH_HEAD
fi
[[ "$(git -C "$source" rev-parse HEAD)" == "$commit" ]]
git -C "$source" diff --quiet
if [[ ! -d "$kernel_port" ]]; then
    git -C "$source" fetch --depth 1 origin "$kernel_ref"
    git -C "$source" worktree add --detach "$kernel_port" "$kernel_ref"
fi
[[ "$(git -C "$kernel_port" rev-parse HEAD)" == "$kernel_ref" ]]
# This compatibility artifact targets the installed reference Image. The
# newer SIPA source does not silently change its kernel/BTF build reference.
if [[ -f "$sdk" && ! -f "$out/.sa-pacing-sdk-ready" ]]; then
    tar -xzf "$sdk" -C "$work"
fi
if [[ ! -f "$out/.sa-pacing-sdk-ready" ]]; then
if [[ ! -d "$kernel" ]]; then
    base=https://cdn.kernel.org/pub/linux/kernel/v6.x
    curl --fail --location --retry 3 "$base/linux-$kv.tar.xz" -o "$work/kernel.tar.xz"
    curl --fail --location --retry 3 "$base/sha256sums.asc" -o "$work/kernel-sha256sums.asc"
    checksum=$(awk '$2 == "linux-6.18.54.tar.xz" {print $1}' "$work/kernel-sha256sums.asc")
    [[ "$checksum" =~ ^[0-9a-f]{64}$ ]]
    printf '%s  %s\n' "$checksum" "$work/kernel.tar.xz" | sha256sum --check
    printf '%s\n' "$checksum" > "$artifacts/kernel-archive.sha256"
    tar -xJf "$work/kernel.tar.xz" -C "$work"
fi
python3 "$kernel_port/upstream/port/install.py" "$kernel"
for patchfile in "$kernel_port"/upstream/patches/*.patch "$kernel_port"/upstream/patches/6.18/*.patch; do
    [[ -f "$patchfile" ]] || continue
    # Match the pinned upstream build.sh default (up to two context lines).
    # Our SIPA patch below still uses strict git apply with no fuzz.
    patch -d "$kernel" -p1 --fuzz=2 --batch --forward < "$patchfile"
done
mkdir -p "$out"
cp "$project/reference/kernel-6.18.54.config" "$out/.config"
make -C "$kernel" O="$out" olddefconfig
python3 "$project/scripts/verify-config.py" "$project/reference/kernel-6.18.54.config" "$out/.config"
[[ "$(make --no-print-directory -s -C "$kernel" O="$out" kernelrelease)" == "$kv" ]]
# Build the real vmlinux export table; do not suppress modpost errors or fabricate symbols.
make -C "$kernel" O="$out" -j"$jobs" vmlinux
test -s "$out/vmlinux.symvers"
cp "$out/vmlinux.symvers" "$out/Module.symvers"
# vmlinux does not prepare scripts/module.lds. External-module final link
# needs modules_prepare even when the whole built-in kernel was just built.
make -C "$kernel" O="$out" modules_prepare
test -s "$out/scripts/module.lds"
touch "$out/.sa-pacing-sdk-ready"
# Cache the usable build SDK, without kernel object/archive/DWARF files.
# vmlinux keeps its BTF base and symbol table for external-module BTF.
tar -czf "$sdk" -C "$work" \
    --exclude='*.o' --exclude='*.a' --exclude='*.o.cmd' --exclude='*.a.cmd' \
    --exclude='vmlinux.unstripped' --exclude='.tmp_*' --exclude='*.log' \
    "linux-$kv" kernel-out
fi
python3 "$project/scripts/verify-config.py" "$project/reference/kernel-6.18.54.config" "$out/.config"
test -s "$out/vmlinux.symvers"
make -C "$kernel" O="$out" modules_prepare
test -s "$out/scripts/module.lds"
# Run the upstream packet ownership/DMA fixtures before adding optional pacing.
(cd "$source" && TMPDIR="$work" python3 -m unittest discover -s tests -p 'test_sipa*.py' -v)
(cd "$source" && TMPDIR="$work" python3 tests/test_sipa_flow_order.py)
TMPDIR="$work" python3 "$project/tools/check_paced_retry.py" --source "$source"
modem="$source/upstream/modules/sprd_modem"
make -C "$out" M="$modem" -j"$jobs" modules
mkdir -p "$artifacts/upstream" "$artifacts/sa-pacing"
cp "$modem/sipa_v3/sipa-core.ko" "$artifacts/upstream/"
cp "$modem/sipa_v3/sipa_eth.ko" "$artifacts/upstream/"
python3 "$project/scripts/verify-source.py" "$source"
git -C "$source" apply --check "$project/patches/kernel/0001-sipa-eth-sa-tx-pacing.patch"
git -C "$source" apply "$project/patches/kernel/0001-sipa-eth-sa-tx-pacing.patch"
make -C "$out" M="$modem" -j"$jobs" modules
cp "$modem/sipa_v3/sipa-core.ko" "$artifacts/sa-pacing/"
cp "$modem/sipa_v3/sipa_eth.ko" "$artifacts/sa-pacing/"
cp "$modem/sipa_v3/sipa_eth.ko" "$artifacts/sipa_eth.ko"
cp "$out/.config" "$artifacts/kernel.config"
cp "$modem/Module.symvers" "$artifacts/modem.Module.symvers"
cp "$project/patches/kernel/0001-sipa-eth-sa-tx-pacing.patch" "$artifacts/"
cp "$project/reference/target.json" "$artifacts/"
cp "$project/README.md" "$artifacts/README.md"
cp "$project/scripts/runtime-control.sh" "$artifacts/"
${CROSS_COMPILE}strip --strip-debug "$artifacts/sipa_eth.ko" "$artifacts"/upstream/*.ko "$artifacts"/sa-pacing/*.ko
modinfo "$artifacts/sipa_eth.ko" | tee "$artifacts/modinfo.txt"
[[ "$(modinfo -F vermagic "$artifacts/sipa_eth.ko")" == '6.18.54 SMP mod_unload aarch64' ]]
[[ "$(modinfo -F version "$artifacts/sipa_eth.ko")" == 'sa-pacing-0.1.0' ]]
${CROSS_COMPILE}readelf -h "$artifacts/sipa_eth.ko" | tee "$artifacts/elf-header.txt"
grep -q 'AArch64' "$artifacts/elf-header.txt"
${CROSS_COMPILE}readelf -SW "$artifacts/sipa_eth.ko" > "$artifacts/elf-sections.txt"
grep -Eq '\.BTF[[:space:]]+PROGBITS' "$artifacts/elf-sections.txt"
git -C "$source" diff --check
printf 'source_commit=%s\ncompiler=%s\nvalidated_on_device=no\n' "$commit" "$compiler" > "$artifacts/build-info.txt"
(cd "$artifacts" && sha256sum sipa_eth*.ko upstream/*.ko sa-pacing/*.ko kernel.config *.patch > SHA256SUMS)
python3 - "$artifacts" "$commit" "$compiler" "$kernel_ref" <<'PY'
from pathlib import Path
import hashlib,json,sys
p=Path(sys.argv[1]);digest=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
r=dict(source_commit=sys.argv[2],kernel_source_commit=sys.argv[4],compiler=sys.argv[3],kernel_release='6.18.54',config_sha256=digest(p/'kernel.config'),device_validated=False,
       profiles={n:{f.name:digest(f) for f in sorted((p/n).glob('*.ko'))} for n in ('upstream','sa-pacing')})
(p/'build-receipt.json').write_text(json.dumps(r,indent=2)+'\n')
PY
echo 'BUILD PASSED: experimental artifact; device A/B validation is still required.'
