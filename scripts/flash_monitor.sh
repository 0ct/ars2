#!/bin/bash
# 触发刷写并监控设备回归（最多 8 分钟）
KEY=${ARS2_SSH_KEY:?set ARS2_SSH_KEY}
IP=${ARS2_MAIN_IP:?set ARS2_MAIN_IP}
SSHO="-i $KEY -o StrictHostKeyChecking=no -o ConnectTimeout=5"

echo "[$(date +%T)] 触发 sysupgrade..."
ssh $SSHO root@$IP 'sysupgrade -n /tmp/hybrid-v2.img' 2>&1 | grep -viE 'warning|quantum|vulnerable|openssh' | tail -4
echo "[$(date +%T)] SSH 已断开（预期）。开始监控..."

for i in $(seq 1 32); do
  sleep 15
  if ssh $SSHO root@$IP 'true' 2>/dev/null; then
    echo "[$(date +%T)] SSH 恢复（约 $((i*15)) 秒后）"
    ssh $SSHO root@$IP 'uname -a; uptime; echo ---; ls -la /overlay/install.log 2>/dev/null && head -60 /overlay/install.log' 2>/dev/null
    exit 0
  fi
  echo "[$(date +%T)] 不可达（$((i*15))s）"
done
echo "[$(date +%T)] 8 分钟未回归：25.12 黑盒运行 或 rescue 在别的网段（192.168.100.1）"
