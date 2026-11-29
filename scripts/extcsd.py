#!/usr/bin/env python3
# EXT_CSD 关键字段解析（hex 串来自 /sys/kernel/debug/mmc0/mmc0:0001/ext_csd）
import sys
h = sys.stdin.read().strip()
if len(h) < 1024:
    print("hex 长度不足:", len(h)); sys.exit(1)
b = bytes.fromhex(h[:1024])
def f(idx, name, notes=""):
    print(f"[{idx:3d}] {name:24s} = 0x{b[idx]:02x}  {notes}")
f(179, "PARTITION_CONFIG", "bit[2:0]启动分区: 0=user区(正常) 1=boot1 2=boot2")
f(162, "BOOT_BUS_WIDTH", "0=x1 SDR(默认)")
f(177, "BOOT_ACK")
f(185, "HS_TIMING", "0=兼容 1=HS200(易失,断电复位)")
f(183, "BUS_WIDTH", "易失")
f(226, "LIFE_TIME_EST_A", "0x01=0-10%寿命(正常)")
f(227, "LIFE_TIME_EST_B", "0x01=0-10%寿命(正常)")
f(229, "PRE_EOL_INFO", "0x01=正常 0x02=警告 0x03=紧急")
f(214, "CACHE_SIZE_hi")
