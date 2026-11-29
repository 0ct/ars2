#!/bin/sh
cd /root || exit 1
rm -rf BPI-W2-bsp
git clone --depth 1 --single-branch -b rtk1296_ow \
  --filter=blob:none --sparse \
  https://ghfast.top/https://github.com/BPI-SINOVOIP/BPI-W2-bsp.git BPI-W2-bsp 2>&1 | tail -3
cd BPI-W2-bsp || exit 1
git sparse-checkout set linux-rtk 2>&1 | tail -2
ls linux-rtk | head
echo "=== drivers ==="
ls linux-rtk/drivers/mmc/host/ 2>/dev/null | grep -i rtk
ls linux-rtk/drivers/ata/ 2>/dev/null | grep -i rtk
ls linux-rtk/drivers/net/ethernet/realtek/ 2>/dev/null
