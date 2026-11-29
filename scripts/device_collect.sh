#!/bin/ash
# ARS2 25.12 真机验证采集脚本（在路由器 SSH 里执行：sh /tmp/collect.sh）
# 输出到 /tmp/ars2-report.txt，busybox 兼容
{
echo "########## 1. 基本信息 ##########"
uname -a
cat /etc/openwrt_release 2>/dev/null | head -5
uptime
cat /proc/device-tree/model 2>/dev/null; echo

echo "########## 2. CPU / 加密指令集（应含 aes sha1 sha2）##########"
grep -m1 Features /proc/cpuinfo

echo "########## 3. 内存（应约 4GB，保留洞已扣除）##########"
free -m

echo "########## 4. eMMC（应有 mmcblk0 及分区）##########"
cat /proc/partitions
echo "--- rtkemmc/mmc 内核日志 ---"
dmesg | grep -iE 'rtkemmc|mmc0|emmc' | head -40

echo "########## 5. GMAC 网口（应有 eth0 且能 link up）##########"
ip link show
echo "--- r8169soc 内核日志 ---"
dmesg | grep -iE 'r8169|rtl8169|r8168|gmac' | head -30
echo "--- 链路状态 ---"
ethtool eth0 2>/dev/null | grep -E 'Speed|Duplex|Link detected'

echo "########## 6. SATA（插盘时应有 ata 设备）##########"
dmesg | grep -iE 'ahci|ata[0-9]|sata' | head -30
lsblk 2>/dev/null

echo "########## 7. GPIO / LED / 风扇 / 按键 ##########"
ls /sys/class/leds/ 2>/dev/null
dmesg | grep -iE 'gpio-rtd|gpio-leds|gpio-fan|gpio-keys' | head -15

echo "########## 8. 中断表（USB IRQ 研究用）##########"
cat /proc/interrupts

echo "########## 9. crypto（应见 *_ce 驱动）##########"
grep -E '^(name|driver)' /proc/crypto | head -30

echo "########## 10. 内核错误汇总 ##########"
dmesg | grep -iE 'error|fail|panic|BUG|warn' | grep -viE 'regulatory|acpi' | head -40

echo "########## 11. 系统日志尾部 ##########"
logread 2>/dev/null | tail -30
} > /tmp/ars2-report.txt 2>&1

echo "采集完成：/tmp/ars2-report.txt（$(wc -l < /tmp/ars2-report.txt) 行）"
