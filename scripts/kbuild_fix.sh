#!/bin/sh
cd /root/istoreos || exit 1
export FORCE_UNSAFE_CONFIGURE=1
CFG=target/linux/armsr/armv8/config-6.12
for i in $(seq 1 30); do
  OUT=$(make target/linux/compile V=s -j16 2>&1)
  if echo "$OUT" | grep -q 'Error'; then
    SYM=$(echo "$OUT" | grep -oE '\([A-Z0-9_]+\) \[[^]]*\] \(NEW\)' | head -1 | sed -E 's/^\(([A-Z0-9_]+)\).*/\1/')
    if [ -n "$SYM" ] && [ "$SYM" != "NEW" ]; then
      echo ">> [$i] adding: $SYM"
      grep -q "CONFIG_$SYM" "$CFG" || echo "CONFIG_$SYM=n" >> "$CFG"
      # NEW 符号默认补 n（诊断后端自身除外）
      sed -i "s/^CONFIG_${SYM}=n$/CONFIG_${SYM}=n/" "$CFG"
    else
      echo ">> unrecoverable:"; echo "$OUT" | grep -B8 'Error' | head -30; exit 1
    fi
  else
    echo "COMPILE_OK after $i rounds"; break
  fi
done
KDIR=$(ls -d build_dir/target-aarch64*/linux-armsr_armv8/linux-6.12.* | head -1)
ls -la "$KDIR/arch/arm64/boot/Image" && cp "$KDIR/arch/arm64/boot/Image" bin/targets/armsr/armv8/istoreos-armsr-armv8-generic-kernel.bin
sh ${ARS2_WIN:?set ARS2_WIN to the workspace path}/scripts/make_install_img.sh 2>&1 | grep -c 'install.img$'
echo KBUILD_DONE
