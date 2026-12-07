# ARS2 硬件移植证据核查

- 日期：2026-11-30
- 范围：HWNAT L3/L4、网口与 SATA 灯、CPU 调频与电压、G2227 poweroff。温控和 4 GiB 已修复，不在本文范围。
- 方法：只读。未连接真机，未写任何寄存器。真机数据全部来自已有采集（`backup/official-full-20261128/`、`backup/official-regs/`）。官方二进制先读符号表（`modules/kallsyms.txt`），再对 `official/x/emmc.Image` 中少数函数做只读反汇编（G2227 poweroff、MAC4 灯、`rtk_led_probe`、8211F 初始化，清单见第 6 节），其余函数未反汇编。

本文保留调查时的推理和“当前”表述，作为可复核的历史证据。后续实现与验收状态以 `PROJECT.md`、`HARDWARE.md` 和 `KNOWN-ISSUES.md` 为准。其中 LAN RTL8211F 已按官方 `0x6c11` 完成真机灯效验收；这不改变下文对官方实现的分析，也不再属于未采集项目。

## 证据等级

- **A**：ARS2 一手证据。官方 21.02.3 固件、官方 DTS、官方内核配置、真机只读采集，以及 iStoreOS 17b7b13 的 `ars2.dts`（与 `ref/ars2.dts` 同为 1976 字节，未逐字节比对）。
- **B**：仅同代参考。BPI-W2 BSP（`BPI-SINOVOIP/BPI-W2-bsp`，分支 `rtk1296_ow`，Linux 4.9.119）。ARS2 官方内核是 4.9.282，不保证同源。
- **C**：仍未知。

## 结论摘要

| 项目 | 结论 | 能否在 6.12 安全移植 |
| --- | --- | --- |
| HWNAT L3/L4 | A：官方 ARS2 内核自身只启用 L2（`CONFIG_RTL_HW_L2_ONLY=y`，L3/L4 驱动未编译）。没有 ARS2 上 L3/L4 可工作的证据。内核侧 hook 实现未找到 | 否。继续 L2 加软件 NAT |
| 网口灯 | A：ISO 27/28 官方为 `etn_led`，当前为 GPIO；ISO 29 虽被官方驱动使用，但标准 LED 实测无实物变化。8211F 位域已由数据手册确认。C：临时切换 `etn_led` 的实物效果、ASIC 直驱语义 | ISO 29 不算修复完成；LAN 8211F 候选只写官方值 `0x6c11`，WAN 不写未知位域 |
| SATA 灯 | A：`led-io` 在官方内核中无读取者；MISC 11、12 运行时是 I2C4 输入。没有软件驱动 SATA 灯的证据 | 否，无可移植对象（见第 7 节） |
| CPU 调频与电压 | A：OPP 表、电压、PMIC 拓扑、运行快照。C：SCPU PLL 编程、G2227 电压编码、ccsc 作用 | 暂不。缺主线时钟与 PMIC 驱动 |
| G2227 poweroff | A：DTS、内核配置、符号，以及官方函数的只读反汇编（只写 SYS_CONTROL 0x04 的 bit 7，与 BPI 源码相符） | 技术可行，但依赖 I2C 与 G2227 驱动；关机后需重新插拔电源，不建议默认启用 |

## 1. HWNAT L3/L4

结论：ARS2 官方内核本身只运行 L2 硬件交换。没有任何一手证据表明 L3/L4 在 ARS2 上被编译或工作过，也没有找到内核侧 hook 的实现。`hwnat` 驱动不能视为只差一步的半成品，现状应保持 L2 + 软件 NAT。

### A. ARS2 一手证据

- 官方内核配置 `backup/official-full-20261128/kernel-config.txt:3268-3306`：`CONFIG_RTL_LAYERED_DRIVER`、`CONFIG_RTL_LAYERED_ASIC_DRIVER`、`CONFIG_RTL_LAYERED_DRIVER_L2`、`CONFIG_RTL_LAYERED_DRIVER_ACL`、`CONFIG_RTL_HW_L2_ONLY` 为 `y`。`CONFIG_RTL_LAYERED_DRIVER_L3/L4`、`CONFIG_RTL_LAYERED_ASIC_DRIVER_L3/L4`、`CONFIG_RTL_HW_NAPT`、`CONFIG_RTL_HARDWARE_NAT`、`CONFIG_RTL_HW_QOS_SUPPORT` 均为 `is not set`。
- 官方 DTS `official/official-main.dts:1366` 写 `offload_enable = <0x01>`，与上面的配置同时存在，所以该属性不能当作 L3/L4 已启用的证据。
- 官方真机 `backup/official-full-20261128/hwnat-proc-status.txt:45,54`：两个 ASIC netif（VID 8、VID 9）均为 `Routing disabled`。
- 官方内核符号 `backup/official-full-20261128/modules/kallsyms.txt`：有 VLAN、netif、ACL、FDB 的 L2 符号（如 `rtl865x_addVlan`、`rtl865x_addNetif`、`rtl865x_addFDBEntry`，行 20139-20455）。NAPT 相关只有 `rtl8651_clearAsicNaptTable`（行 20282）。按 `rtl865x_(add|del)`、`_hooks`、`rtl_nat`、`fastpath` 检索，未发现 `rtl865x_addRoute`、`rtl865x_addNaptConnection`、`rtl865x_addArp` 或任何 `rtl_*_hooks`。符号表只能说明未链接，不能排除内联代码。

### B. 当前厂商源码 `repo/port/hwnat`

- `Makefile:3-15` 只编译 `rtl_nic`、`rtl865xc_swNic`、`rtl819x_swNic`、common 的 vlan/netif/eventMgr、AsicDriver 的 basic/com/L2/hs/clk，以及 `l2Driver/rtl865x_fdb`。`l3Driver/`、`l4Driver/` 源码在树里（`rtl865x_nat.c` 2055 行，`rtl865x_route.c` 1456 行，`rtl865x_arp.c` 991 行），但不在对象列表中。
- `Makefile:22` 定义 `CONFIG_RTL_HW_L2_ONLY=1`，没有定义 `CONFIG_RTL_LAYERED_DRIVER_L3/L4`、`CONFIG_RTL_HARDWARE_NAT`、`CONFIG_RTL_HW_NAPT_REFINE_KERNEL_HOOKS`。
- `rtl865x/Makefile:32-55`：L3 目录仅在 `CONFIG_RTL_LAYERED_DRIVER_L3` 或 `CONFIG_RTL_HARDWARE_MULTICAST` 下编，L4 目录仅在 `CONFIG_RTL_LAYERED_DRIVER_L4` 下编。官方配置下两者都不会编入。
- `rtl_nic.c` 中 `rtl865x_addRoute` 的调用（行 9657、17381、18241、18446、26304、27809）和 `rtl_hw_nat_init_refine()`（行 15481-15483）都在上述宏之后；行 19874 的一处未核对。
- `offload_enable` 只设置 `rtl_hwnat_enable`（`rtl_nic.c:14260-14264`）。该标志用于 `CHECK_IF_HWNAT_READY`（为假则直接返回成功）：`l4Driver/rtl865x_nat.c:420,489,560`、`l3Driver/rtl865x_ppp.c:175,511`、`common/rtl865x_netif.c:4734,4771`。

### C. 内核侧 hook 是否完整

L3/L4 offload 除 ASIC 表函数外，还需要协议栈在 conntrack 建立与销毁、NAT 变换、路由与邻居表变化、收发包处调用厂商 hook。

- `include/net/rtl/features/rtl_ps_hooks.h` 只有声明：conntrack/NAT（行 70-77）、FIB（81-87）、dev 收发（99-101）、neighbour（110-121）。
- 在 `port/hwnat/*.c` 中搜索 `rtl_nf_conntrack_in_hooks`、`rtl_nat_init_hooks`、`rtl_fn_hash_insert_hooks`、`rtl_neigh_update_hooks`、`rtl_nf_nat_packet_hooks`、`rtl_tcp_packet_hooks`、`rtl_nf_conntrack_confirm_hooks`，没有定义。整个 repo 对其中四个名称的搜索只命中这个头文件。
- `backup/BPI-W2-bsp/linux-rtk` 没有 `net/` 目录，本地无法确认 4.9 内核补丁是否调用这些 hook。上游 `net/core/` 目录存在（[目录](https://github.com/BPI-SINOVOIP/BPI-W2-bsp/tree/rtk1296_ow/linux-rtk/net/core)），其内容未读取。
- iStoreOS 17b7b13 的 `target/linux/realtek` 只有 `config-4.9`、`dts-4.9`、`image`、`modules.mk`、`rtd129x` 等，没有 `patches-*` 或 `files-*`（[目录](https://api.github.com/repos/istoreos/istoreos/contents/target/linux/realtek?ref=17b7b13984454be9ccae46d7862af37504a3a98a)）。ARS2 内核源码与补丁不在该提交里。

判定：hook 实现仍未知（C）。已有的是表操作层加原型声明，不是完整的 L3/L4 hook。

### D. 6.12 可移植性

不建议移植。

1. ARS2 上没有 L3/L4 能工作的证据。
2. 缺少内核侧 hook 的来源，只能自行把 4.9 的 conntrack、NAT、neigh、FIB 改动回灌到 6.12。两者协议栈差异大，这是工程判断，不是证据。
3. 若要对接 6.12 的 flowtable offload，需要 ASIC NAPT 与 L3 表项格式的可验证资料，目前只有未经 ARS2 验证的同代源码。

`offload_enable=1` 在官方运行样本里与 L2-only 并存，但它对 L2 路径的影响（见 B 节 `CHECK_IF_HWNAT_READY` 位置）未审计，也没有收益证据。保持 `offload_enable=0`。

## 2. 网口灯

结论：官方 DTS 和真机给出了 LED 软件参数，以及一个被官方驱动占用的 GPIO。物理灯与引脚的对应、实际灯效和引脚复用没有一手证据。当前仓库驱动读错了引脚，不能直接启用。

### A. ARS2 一手证据

- 官方 DTS `official/official-main.dts:1379-1391`（hwnat 节点）：`led_mode=4`、`gpio_link_led_enable=1`、`gpios=<0x2d 0x1b 1 0>`、`led-gpios=<0x2d 0x1d 1 1>`、`gpio_link_led_pattern=<0 1 1 1>`、`phy_8211f_led_mode=0x6c11`。phandle 0x2d 是 ISO GPIO 控制器（`backup/official-full-20261128/official-running.dts:1240-1247`，reg 0x98007000/0x98007100），所以 `gpios` 为 ISO 27，`led-gpios` 为 ISO 29（输出、低有效，与 iStoreOS 源码一致）。该节点没有 pinctrl 属性。
- 官方 DTS 定义了 pinctrl 组 `etn_led_pins`（etn_led_link、etn_led_rxtx）和 `nat_led_pins`（nat_led_0、nat_led_2）（`official-main.dts:511-520`）。官方运行时的 pinmux 快照显示 `etn_led` 被选用，`nat_led` 未被选用，见 2.E。
- 官方真机 `backup/official-full-20261128/led-final-verification.txt:10-11`：gpio-130（ISO 29，ISO 基址 101）为 out lo，label 是 `led`。ISO 27（gpio-128）未被占用。
- 官方内核符号（`modules/kallsyms.txt`）：`rtd129x_mac4_led`（19913）、`rtd129x_mac4_led_timer_handler`（19927）、`rtd129x_phy_8211f_init`（20427）。
- 只读反汇编（`official/x/emmc.Image`，文件偏移 = 虚拟地址 − 0xffffff8008280000，已用四个函数序言验证偏移）：
  - `rtd129x_mac4_led(state)` 对一组 GPIO 描述符逐位计算 `(pattern[state] >> i) & 1`，再批量置位。参数非零时 state 取全局变量的当前值。
  - 定时器处理函数交替调用 `mac4_led(1)` 和 `mac4_led(0)`，重装间隔约 40 ms 和 10 ms。
  - 这与 `gpio_link_led_pattern` 的形式相符。以上是对反汇编的推断，没有在真机上验证。
- iStoreOS 17b7b13 的 ARS2 构建源码 [rtd1296-base.dtsi](https://raw.githubusercontent.com/istoreos/istoreos/17b7b13984454be9ccae46d7862af37504a3a98a/target/linux/realtek/dts-4.9/rtd1296-base.dtsi) 的 hwnat 节点与官方 DTS 一致。注释写明 `0x6C11: LED2 both link and active, 0xAE11: LED2 link, LED1 active`。`ars2.dts` 到该文件的 include 链未逐级核对。

### B. 当前仓库源码与同代源码

- `repo/port/hwnat/rtl_nic.c:14355-14370`：读取 `led_mode`、`gpio_link_led_enable`，用 `of_get_named_gpio` 取 `gpios` 第 0 项。按官方 DTS 这是 ISO 27，不是官方真机占用的 ISO 29。
- `rtl_nic.c:7465-7473`：只在 eth0 链路变化时 `gpio_set_value` 为 1 或 0。不处理极性、pattern 和活动闪烁。
- `AsicDriver/rtl865x_asicL2.c:72,7394-7395`：`hwnat_led_mode` 写入 ASIC 的 LED 模式字段。
- 仓库没有任何代码引用 `led-gpios`、`gpio_link_led_pattern`、`phy_8211f_led_mode`、`rtd129x_mac4_led`。BPI-W2 的 `rtl_nic.c:7443-7451,14158-14163` 同样只有 `gpio_link_led` 的简化版本。官方 4.9.282 的实现比两份可见源码新，其源码仍未找到。
- `repo/rtd1296-ars2.dts:304-305`：`led_mode=4`、`gpio_link_led_enable=0`。当前网口灯不由软件驱动。

### C. 仍未知

- 前面板每个灯分别接 ASIC 直驱脚、ISO 29，还是 8211F 的 LED 脚。
- ISO 27（`gpios`）在官方里的用途：第 7.1 节已确认官方 `re865x_probe` 不读 `gpios`，ISO 27 是 `etn_led_link` 复用输入。剩余未知是该复用信号对应的灯。
- `etn_led` 复用（ISO 27、28）接到哪个灯，以及 ASIC 是否经它驱动灯。快照只证明复用被选用。
- `phy_8211f_led_mode=0x6c11` 的写入目标已由第 7.3 节确认（PHY 地址 1，页 0xd04，寄存器 16）；位域含义也已由 RTL8211F 数据手册确认。

### D. 6.12 可移植性

- 不要在现有驱动上直接设 `gpio_link_led_enable=1`。它会驱动 ISO 27，而官方用的是 ISO 29。
- 风险最低的方向：在 DTS 用标准 gpio-leds 描述 ISO 29（低有效），挂 netdev trigger。这不改驱动、不写寄存器。官方 pinmux 快照已确认 ISO 29 是普通 GPIO（见 2.E、7.1）；仍需人工观察确认它对应哪个灯。
- 8211F 写入目标和位域均已确认（见 7.3），候选只复现官方原值；ASIC LED 直驱的其他位域不改。

## 2.E 补充：pinmux 快照（修正 2.A 的一处表述）

- `backup/official-regs/pinmux-pins.txt:131-132`、`pinctrl-handles.txt:86-89`：pin 128（`etn_led_link`）和 pin 129（`etn_led_rxtx`）被 `9801a000.pinctrl` 以 HOG 方式选为 `etn_led` 功能，GPIO 未被占用。ISO GPIO 对应 pin 101+n（`official-running.dts:1243` 的 `gpio-ranges`），所以这两个引脚就是 ISO 27、28。据此，2.A 已更正：官方运行时选用了 `etn_led` 复用（pin 128、129），`nat_led` 未选用。
- 同文件 133 行：pin 130（`nat_led_0`，即 ISO 29）为 `MUX UNCLAIMED`，GPIO 被 `rtk_iso_gpio:130` 占用。ISO 29 作为普通 GPIO 使用，与 `led-gpios` 一致。
- 推断：`gpios`（ISO 27）在官方里是 `etn_led_link` 的复用脚。若在 6.12 把它当 GPIO 请求并驱动，会与该复用冲突。官方真机的 gpiolib 也没有占用它（`led-final-verification.txt`）。
- `repo/rtd1296-ars2.dts` 没有 pinctrl 节点，这些引脚在 6.12 下保持 bootcode 设定的状态。该状态未知，网口灯目前的实际行为没有采集。

## 3. SATA 灯

结论：官方 DTS 为两个 SATA 口各声明了 `led-io`（MISC GPIO 11、12），但第 7.2 节已确认官方内核没有任何代码读取它，且这两个引脚运行时是 I2C4 输入。没有软件驱动 SATA 灯的证据，不要在 6.12 驱动这两个引脚。

### A. ARS2 一手证据

- 官方 DTS `official/official-main.dts:1050,1058`：`sata-port@0` 的 `led-io = <0x41 0x0b 0x01 0x00>`，`sata-port@1` 的 `led-io = <0x41 0x0c 0x01 0x00>`。phandle 0x41 是 MISC GPIO 控制器（`official-running.dts:1224-1229`，reg 0x9801b000/0x9801b100，`gpio-ranges` 覆盖 0..100），所以是 MISC GPIO 11、12。格式与同 DTS 的 `leds` 节点相同（`<&gpio 号 方向 极性>`），第三项 1 为输出，第四项 0 为 `GPIO_ACTIVE_HIGH`。但 `led-io` 的消费者未知，不能假定它按这个极性解释。
- iStoreOS 17b7b13 的 [ars2.dts](https://raw.githubusercontent.com/istoreos/istoreos/17b7b13984454be9ccae46d7862af37504a3a98a/target/linux/realtek/dts-4.9/ars2.dts) 同样写 `led-io = <&rtk_misc_gpio 11/12 RTK_GPIO_DIROUT 0>`，并删除了 `gpios`（注释：ARS2 的 SATA 电源没有分配给 GPIO）。
- 官方内核配置：`CONFIG_LEDS_RTK=y`（`kernel-config.txt:2921`）、`CONFIG_ATA_LEDS=y`（1503）、`CONFIG_LEDS_TRIGGER_DISK=y`（2929）。符号表有 `rtk_led_probe`、`rtk_leds_driver_init`、`ledtrig_disk_activity`（`kallsyms.txt:30506,39703,30523`），以及标准 AHCI 灯函数 `ahci_led_store`、`ahci_activity_store`、`ahci_transmit_led_message`、`ahci_sw_activity_blink`。
- 官方启动日志 `system-full-clean.txt:1025`：AHCI 能力字含 `led`。这是控制器的标准能力位，不表示 ARS2 的灯接在 AHCI 灯信号上。
- 官方真机 GPIO 列表（`led-final-verification.txt:3-7`）里 MISC GPIO 只有 15、97、98、100 被占用，没有 11、12。但 `rtk_led` 可能不经 gpiolib，所以这不能证明 11、12 未被使用。

### B. 同代与仓库

- 在本地 BPI-W2 `linux-rtk/drivers` 中搜索 `led-io`、`led_io`，没有命中。`ahci_rtk.c`（[源码](https://raw.githubusercontent.com/BPI-SINOVOIP/BPI-W2-bsp/rtk1296_ow/linux-rtk/drivers/ata/ahci_rtk.c)）只处理电源 GPIO，没有灯。`rtk_led` 的源码未找到。
- `repo/port/sata` 没有任何灯代码，`repo/rtd1296-ars2.dts` 的 sata-port 节点也没有 `led-io`。

### C. 仍未知

- `led-io` 的消费者、灯的极性与闪烁方式。
- MISC GPIO 11、12 在外壳上对应的灯，以及它们是否与其他功能复用。
- `rtk_led` 与 `ledtrig_disk_activity` 的连接：第 7.2 节已确认 `rtk_led_probe` 在官方 ARS2 上没有执行，`/sys/class/leds` 只有红绿两个灯（`sysfs-debugfs-full-clean.txt:82-84`）。

### D. 6.12 可移植性

不建议。要驱动它，至少要人工确认灯位与极性，并确认 MISC 11、12 没有其他用途。第 7 节已补采 `/sys/class/leds` 列表和 GPIO 寄存器状态：官方没有 SATA 灯设备，MISC 11、12 是 I2C4 输入。不应合入任何针对这两个引脚的 `gpio-leds` 配置。

## 4. CPU 调频与电压

结论：官方用标准的 cpufreq-dt、OPP 表和 regulator 调频调压，调压硬件是 PMIC G2227 的 DC2（`cpudvs`）。OPP 频率、电压和稳压器范围有 ARS2 一手证据。6.12 上缺三块基础驱动：RTD129x 的 `pll_scpu` 时钟驱动、I2C 控制器驱动（0x98007d00）、G2227 稳压器驱动，repo 里一个都没有。补齐并验证之前不应启用 cpufreq：有 OPP 表却没有可用的稳压器，等于只改频率不调电压。

### A. ARS2 一手证据

- 官方 DTS `official/official-main.dts:1098-1156`：四个 Cortex-A53 都写 `clocks=<0x44 0x00>`、`cpu-supply=<0x45>`、`operating-points-v2=<0x46>`。phandle 0x44 是 `clock-controller@98000000`（`official-running.dts:243-249`）。索引 0 即 `pll_scpu` 是推断（官方 debugfs 的时钟树里确有 `pll_scpu`）。
- OPP 表 `official-main.dts:2061-2150`，`clock-latency-ns=150000`，1400 MHz 标 `opp-suspend`，400 MHz 为 `disabled`：

| 频率 MHz | 电压 µV | 来源 |
| --- | --- | --- |
| 300、500 | 800000 | DTS 中 dtc 反编译成字符串，字节为 00 0c 35 00，按单个 cell 解读为 0x000c3500 |
| 600 | 825000 | 0xc96a8 |
| 700 | 850000 | 0xcf850 |
| 800 | 875000 | 0xd59f8 |
| 900 | 900000 | 0xdbba0 |
| 1000 | 925000 | 0xe1d48 |
| 1100 | 962500 | 0xeafc4 |
| 1200 | 1012500 | 0xf7314 |
| 1300 | 1062500 | 0x103664 |
| 1400 | 1100000 | 0x10c8e0 |

- 真机 `backup/official-full-20261128/sysfs-debugfs-full-clean.txt`：OPP 目录有 300、500 到 1400 MHz 共 11 档（10347-10365），1000 MHz 档 `u_volt_target=925000`（10499-10527），与表一致。
- 同文件 10313-10325 的 `regulator_summary`：`cpudvs` 当前 1100 mV，范围 800 到 1187 mV，消费者为 `cpu0`；`ldo3` 900 mV。同文件 7972-7976：`pll_scpu` 当前 1400000000 Hz。即采集时 CPU 在最高档 1400 MHz、1.1 V。
- 同文件 7949-7967 的 `pll_scpu clk_pll_conf`：频率到寄存器值的表（1000 MHz 为 0001104b，1400 MHz 为 000186d1，另有 1500、1600、1800 MHz 等未被 OPP 使用的项）和三项分频表。
- G2227 稳压器约束 `official-main.dts:1608-1710`：`dc2` 即 `cpudvs`，min 字节为 00 0c 35 00（800000 µV），max 0x121eac（1187500 µV）；`ldo3` 范围 800000 到 1200000 µV。启动日志 `system-full-clean.txt:515-517`：`g2227 rev219`，稳压器初始化成功。
- 官方内核配置 `kernel-config.txt`：`CONFIG_CPUFREQ_DT=y`（601），默认 governor 为 ondemand（586），`CONFIG_COMMON_CLK_RTD129X=y`（3152），`CONFIG_REGULATOR_G2227=y`（2484），`CONFIG_I2C_RTK=y`（1989），`CONFIG_RTK_CPU_CACHE_SUPPLY_COORDINATOR=y`、`CONFIG_RTK_CPU_VOLT_SEL=y`（3224-3226）。符号表有 `dt_cpufreq_probe`（`kallsyms.txt:29862`）、`rtk_ccsc_probe`（20606）、`cpu_volt_sel_cb`（20609）。
- 官方用户态：`rootfs-off/etc/config/cpufreq` 的选项全部被注释，`etc/init.d/cpufreq` 只在配置了 governor 时才写 sysfs。所以官方行为取决于内核默认的 ondemand。
- 官方启动日志 `system-full-clean.txt:929-930`：`rtk-ccsc` probe 失败，错误值 -107790464 明显不是正常 errno。这条记录同时表明采集样本里 `ldo3` 没有被 ccsc 调整（保持 900 mV，而 cpudvs 为 1100 mV）。
- iStoreOS 17b7b13 的 [rtd-129x-cpu-dvfs.dtsi](https://raw.githubusercontent.com/istoreos/istoreos/17b7b13984454be9ccae46d7862af37504a3a98a/target/linux/realtek/dts-4.9/rtd-129x-cpu-dvfs.dtsi) 与 [rtd-129x-g2227-regulator.dtsi](https://raw.githubusercontent.com/istoreos/istoreos/17b7b13984454be9ccae46d7862af37504a3a98a/target/linux/realtek/dts-4.9/rtd-129x-g2227-regulator.dtsi) 的各档电压和稳压器范围都与官方运行样本一致。

### B. 仅同代参考

- BPI-W2 `drivers/regulator/g2227-regulator.c`（[源码](https://raw.githubusercontent.com/BPI-SINOVOIP/BPI-W2-bsp/rtk1296_ow/linux-rtk/drivers/regulator/g2227-regulator.c)）与 `include/linux/mfd/g2227.h`（[头文件](https://raw.githubusercontent.com/BPI-SINOVOIP/BPI-W2-bsp/rtk1296_ow/linux-rtk/include/linux/mfd/g2227.h)）：DC2 的电压寄存器是 `G2227_REG_DC2_NRMVOLT=0x10`，掩码 0x1f；32 档电压表从 800000 µV 起每档 12500 µV，到 1187500 µV，与官方稳压器范围吻合。这些源码和官方 4.9.282 内核不保证逐字节同源。
- BPI `drivers/soc/realtek/common/dvfs/cpu-volt-sel.c`：按芯片版本或 DSS 读数给 OPP 选择 `ss`、`tt` 属性名。Kconfig 里 `CHIP_REV` 只对 RTD139x 默认开启，`DSS` 只对 RTD16xx 默认开启，所以 RTD129x 上该函数返回 -EINVAL，不会选属性名。这是读源码的推论，官方 ARS2 内核是否同样未用未验证。
- BPI `cpu-cache-supp-coord.c`（rtk-ccsc）：在 `cpudvs` 变压前的通知里，按请求电压把 `ldo3` 设为 1.0、0.95 或 0.9 V。官方 ARS2 样本里它 probe 失败，`ldo3` 一直是 0.9 V，所以官方在该样本中并未执行这套协调。
- 补充只读电压路径审计：厂商 [I2C 寄存器状态机](https://github.com/BPI-SINOVOIP/BPI-W2-bsp/blob/rtk1296_ow/linux-rtk/drivers/i2c/busses/i2c-rtk-priv.c) 使用 DesignWare 兼容寄存器，因此应优先复用主线 `i2c-designware-master`，而不是整套移植厂商驱动。官方 I2C0 中断经过私有 `mux_intc`，当前需 ARS2 专用轮询模式；控制器初始化会写 MMIO，不能把“只读电压”误解为整个 I2C 控制器零写入。
- [G2227 MFD](https://github.com/BPI-SINOVOIP/BPI-W2-bsp/blob/rtk1296_ow/linux-rtk/drivers/mfd/g2227-i2c.c) 带 `REGCACHE_FLAT` 默认值、子设备和 poweroff，不适合原样用于只读探测。[寄存器头文件](https://github.com/BPI-SINOVOIP/BPI-W2-bsp/blob/rtk1296_ow/linux-rtk/include/linux/mfd/g2227.h) 确认 DC2_NRMVOLT=0x10、mask=0x1f；[32 档电压表](https://github.com/BPI-SINOVOIP/BPI-W2-bsp/blob/rtk1296_ow/linux-rtk/drivers/regulator/g2227-regulator.c) 从 800000 µV 起每档 12500 µV。安全实现应无缓存、无子设备、无 set_voltage，只读 VERSION 和 DC2 电压。
- 当前真机只读前置采样：reset=0x1f80、clock=0x701，I2C0 reset_n=1、clock_en=1；DesignWare comp_type=0x44570140、comp_version=0x3131342a（1.14a），证明主线 IP 匹配。当前 `0x98007310=0x1400`，SCL/SDA mux 都为 0；官方为 0x15555401，两者都为 1。当前与官方 PFUNC 的 I2C0 上下拉、施密特和驱动字段一致，XOR=0x20002 只涉及其他引脚，因此候选只更新 mux bit22/24，不覆盖整段 PFUNC。探针已卸载，没有进行 I2C 总线传输。
- BPI `info-pll.c:90` 说明 `pll_scpu` 的寄存器基址是 0x9801D700，`crt_sys_reg.h` 有 `SYS_PLL_SCPU0/1` 位域和 `scpu_freq_sel`、`scpu_sclk_sel`。但 `info-pll.c:54,66` 的读频率函数会先写寄存器，不能当作只读探针。
- 本地 BPI 副本里含 `pll_scpu` 的只有 `rtd129x_suspend.c`、`cpu-volt-sel.c`、`info-pll.c`、`crt_sys_reg.h`，没有定义该时钟的 CCF 驱动。
- 补充核查在线完整树后，上一句只适用于本地不完整副本：[BPI `cc-rtd129x.c`](https://github.com/BPI-SINOVOIP/BPI-W2-bsp/blob/rtk1296_ow/linux-rtk/drivers/clk/realtek/cc-rtd129x.c) 实际注册了 `pll_scpu`，包含频率表、分频表和 `CLK_PLL_DIV_WORKAROUND`；[通用 `clk-pll.c`](https://github.com/BPI-SINOVOIP/BPI-W2-bsp/blob/rtk1296_ow/linux-rtk/drivers/clk/realtek/clk-pll.c) 提供读回、SSC 更新、ready 轮询和分频切换顺序。因此当前状态是“存在同代 CCF 参考实现”，不再是“CCF 源码未找到”。
- 该发现不证明 BPI 与 ARS2 官方 4.9.282 同源，也不证明可以直接启用。通用实现中 `clk_pll_set_rate()` 在 ready 超时后只打印警告并返回 0，移植时必须修正错误传播，并先审计只读 rate recalc，再考虑任何 set_rate。
- 进一步源码审计确认了只读映射：[RTD129x 寄存器头](https://raw.githubusercontent.com/BPI-SINOVOIP/BPI-W2-bsp/rtk1296_ow/linux-rtk/drivers/clk/realtek/include/rtd129x/clk_regmap.h) 的 `PLL_SSC_DIG_SCPU1=0x504`、`PLL_DIV=0x030`，对应 ARS2 已读取的 `0x98000504` 和 `0x98000030`；SCPU_FREQ_SEL 位于 bits 8:7，编码 0/2/3 分别是 1/2/4 分频。当前 `0x1c213` 命中 1600 MHz 表项，分频编码 2 命中二分频，读回链条与实测 800 MHz 完全一致。因此可按这两个寄存器实现无写操作的动态 `recalc_rate`，不需要移植 `info-pll.c` 的先写后读方法。
- 同代写路径不能直接移植：`clk_pll_set_rate()` 在 SSC ready 轮询 `-ETIME` 后仍返回 0，外层 `clk_pll_div_set_rate()` 又忽略其返回值；`rtk_clk_rate` debugfs 文件为 0644，可直接触发 set_rate。写序列是在 `0x500` 的 low bits 做 4→5 切换、写 `0x504` 的 19 位频率字段，再轮询 `0x51c` bit20；分频在增大时先切换、减小时后切换，进入或离开一分频还会经过 1 GHz workaround。这些步骤必须与已验证的 G2227 调压时序共同审查，不能在当前固件开放任何写入口。

### C. 仍未知

- `pll_scpu` 的 ARS2 官方编程序列仍未确认。BPI 同代 CCF 已提供 SSC、ready 轮询、分频和 workaround 参考，但其 lock、分频与旁路切换以及与调压的先后顺序仍需对照 ARS2 证据审计，不能把同代代码当作官方实现。
- 当前 6.12 已通过一次性只读模块取得 bootcode 留下的实际频率：`0x98000504=0x0001c213`，对应 PLL 1600 MHz；`0x98000030` 的 `SCPU_FREQ_SEL=2`，对应二分频，因此 CPU 为 **800 MHz**。空闲和约 936 Mbit/s 吞吐负载下读数相同。探针只执行 `ioremap/readl/iounmap`，已卸载并从设备删除；没有写寄存器。
- 当前 6.12 已通过 G2227 只读客户端实测 `cpudvs=1000000 µV`（VERSION=0xdb、DC2 selector=16，100 次读取一致）；这只是当前 bootcode 配置下的读数，不能反推其他频率的电压，也未进行任何调压写入。
- 6.12 `cpufreq-dt` 通过 `dev_pm_opp_set_rate()` 进入 OPP 核心：[上游 `_set_opp()`](https://github.com/torvalds/linux/blob/v6.12/drivers/opp/core.c) 在升频时先调压再 `clk_set_rate()`，降频时先改时钟再降压。调压失败不会改频；升压后改频失败会保留较高电压，降频后降压失败会保留较低频率，单路 CPU supply 的失败组合因此仍偏安全，但驱动必须真实返回错误，不能沿用厂商 SCPU 的吞错行为。
- 官方 DC2 节点明确带 `regulator-boot-on`、`regulator-always-on`，范围 800000–1187500 µV，且没有 `regulator-ramp-delay`；不能从 gpudvs 的 ramp-delay 推断 cpudvs。当前 bootcode 的 800 MHz/1000 mV 高于官方 800 MHz/875000 µV OPP，说明存在潜在功耗优化空间，但也要求第一次测试限定在已确认的官方档位并逐次读回，不能直接写 0x10 尝试降压。
- 受限 DVFS 候选已完成真机验收：cpufreq-dt + userspace governor，首次 800→900 MHz 时读回 900 MHz/900 mV，回到 800 MHz 时为 875 mV；额外 20 次往返与 25 个并发网关 ping 全部通过，SATA CRC=0、Jellyfin healthy、无严重内核日志。该结果只覆盖 800/900 MHz 且保持二分频，不能外推到跨分频或 1400 MHz 档位。
- 官方运行时的 governor 与频率分布：sysfs 采集里没有 `scaling_*`、`cpuinfo_*`，所以不知道空闲时是否降频。
- 官方 ARS2 内核的 ccsc 是否必要。同一样本里 1400 MHz 配 900 mV 的 `ldo3` 没有观察到问题，但只有一次采样，不能据此判定安全。
- DC2 变压的爬升延迟：官方 DTS 里 `dc2` 没有 `regulator-ramp-delay`（`gpudvs` 有 0x271）。

### D. 6.12 可移植性

暂不移植。

1. 需要的驱动有三块：RTD129x I2C 控制器、G2227 MFD 与稳压器（BPI 有 GPL 源码可参考，但需移植到 6.12 的 regmap 与 regulator 接口）、`pll_scpu` 时钟驱动。BPI 在线树已有同代 CCF 参考，但需要移植、修正错误传播并审计时序，不能直接启用。repo 现状见 `repo/rtd1296-ars2.dts:223-229` 的注释和 `HARDWARE.md:56`；当前 6.12 真机没有 cpufreq policy、CPU regulator 或 `scpu` 时钟读回接口。
2. 不要单独加 OPP 表。没有可用的 `cpu-supply` 时 cpufreq-dt 只会改频率，不会调压，高频档可能电压不足。
3. 只要按 PMIC 数据手册之外的猜测写 I2C 寄存器就违背本次约束。在没有时钟序列的一手资料之前，不要写任何 `pll_scpu` 寄存器。
4. 对路由与 NAS 用途，固定在 bootcode 频率运行是可接受的基线（工程判断）。收益与风险应由实测后的发热和功耗数据决定。

## 5. G2227 poweroff

结论：官方 ARS2 内核的关机路径已由一手证据确认，只写 PMIC 的一个寄存器位。移植的前提是 I2C 控制器和 G2227 regmap（同第 4 节），而且关机后需要重新插拔电源才能再启动，所以不建议默认启用。

### A. ARS2 一手证据

- 官方 DTS `official/official-main.dts:1578-1606`：`i2c@0x98007D00`（`realtek,rtk-i2c`）下有 `g2227@12`（reg 0x12）。其子节点 `poweroff` 为 `gmt,g22xx-poweroff`，`status=okay`，带 `system-power-controller`。`powerkey` 子节点为 disabled（1597-1600）。
- 同 DTS `1918-1928` 的 `power-management@0` 没有 `system-power-controller` 属性（该属性在全文件只出现在 1605 行）。它的 `wakeup-gpio-list` 是 ISO 5 和 ISO 33，`wakeup-flags=0x04`。
- 官方内核配置 `kernel-config.txt`：`CONFIG_POWER_RESET_G22XX_POWEROFF=y`（2126）、`CONFIG_MFD_G22XX=y` 和 `CONFIG_MFD_G2227_I2C=y`（2442-2443）、`CONFIG_REGULATOR_G2227=y`（2484）；`CONFIG_INPUT_G22XX_POWERKEY` 为 not set（1847）。
- 官方启动日志 `system-full-clean.txt:515-517,794`：`g2227 rev219` 初始化成功，`g22xx-poweroff: initialized`。
- 官方符号 `modules/kallsyms.txt`：`g22xx_poweroff_remove`、`g22xx_pm_power_off`、`g22xx_poweroff_probe`（27169-27171），`g2227_i2c_probe`（22662），`g2227_regulator_shutdown`（20902），`ahci_rtk_shutdown`（24300）。
- 只读反汇编 `official/x/emmc.Image`（文件偏移 = 虚拟地址 − 0xffffff8008280000；`g22xx_pm_power_off` 从 0x695390 起 0x48 字节，`g22xx_poweroff_probe` 从 0x6953d8 起 0x1a0 字节）：
  - `g22xx_pm_power_off`：先 `dev_emerg` 打印一条消息，再用参数 `(field, mask=-1, val=1, change=NULL, async=0, force=0)` 调用一个函数，随后 `b .` 自旋。两个 `bl` 目标没有按符号解析。按参数形状推断后者是 `regmap_field_update_bits_base`，即向 field 写 1。
  - `g22xx_poweroff_probe`：在栈上构造的 `reg_field` 为 reg=4、lsb=7、msb=7、id_size=id_offset=0，即 SYS_CONTROL（0x04）的 bit 7；节点不可用时返回 -ENODEV，没有父设备时返回 -EINVAL，缺 `system-power-controller` 时仅返回 0 且不挂接，`pm_power_off` 已被占用时返回 -EINVAL；成功后把 `pm_power_off` 指向 `g22xx_pm_power_off`。
  - 以上控制流与 BPI 的 `g22xx-poweroff.c` 和 `g2227.h`（`G2227_REG_SYS_CONTROL=0x04`，`G2227_SOFTOFF_SHIFT=7`）逐项相符。
- iStoreOS 17b7b13 的 [ars2.dts](https://raw.githubusercontent.com/istoreos/istoreos/17b7b13984454be9ccae46d7862af37504a3a98a/target/linux/realtek/dts-4.9/ars2.dts) 包含 `rtd1296-pmic-off.dtsi`。

### B. 仅同代参考与上游构建源码

- BPI `drivers/power/reset/g22xx-poweroff.c`（[源码](https://raw.githubusercontent.com/BPI-SINOVOIP/BPI-W2-bsp/rtk1296_ow/linux-rtk/drivers/power/reset/g22xx-poweroff.c)）：回调里 `regmap_field_write(off, 1)` 后无限循环。
- iStoreOS [rtd1296-pmic-off.dtsi](https://raw.githubusercontent.com/istoreos/istoreos/17b7b13984454be9ccae46d7862af37504a3a98a/target/linux/realtek/dts-4.9/rtd1296-pmic-off.dtsi)：头部注释写明关机后必须重新插拔电源才能再启动，电源键不再工作。该文件给 `poweroff` 加 `system-power-controller`，并删除 `power-management` 的同名属性。
- iStoreOS [rtd-129x-g2227-regulator.dtsi](https://raw.githubusercontent.com/istoreos/istoreos/17b7b13984454be9ccae46d7862af37504a3a98a/target/linux/realtek/dts-4.9/rtd-129x-g2227-regulator.dtsi)：`poweroff` 默认 disabled，`system-power-controller` 被注释。
- BPI `g2227-regulator.c` 的 `g2227_regulator_shutdown` 对每路稳压器调用 `g22xx_prepare_suspend_state` 后再 `regulator_suspend_prepare(PM_SUSPEND_MEM)`。官方 ARS2 有同名符号，具体行为未反汇编。

### C. 仍未知

- SOFTOFF 之后 PMIC 实际切断了哪些电源轨。只有 iStoreOS 注释，没有 ARS2 实测，本次也未触碰真机。
- 官方在 poweroff 前是否还有其他步骤，例如 SATA 断电或通知协处理器。`ahci_rtk_shutdown` 的行为只有 BPI 源码，没有 ARS2 反汇编。
- SYS_CONTROL（0x04）其余位的含义。头文件只定义了 SOFTOFF，所以任何实现都只能用字段级读改写，不能写整字节。
- 6.12 当前关机时磁盘是否被正确 flush 与 standby：没有采集。

### D. 6.12 可移植性

技术上可行，但不应默认启用。

1. 前置条件：RTD129x I2C 控制器驱动和 G2227 的 regmap（同第 4 节）。没有它们，poweroff 无法实现。
2. poweroff 本身很小：对 reg 0x04 的 bit 7 做字段写。6.12 的新代码应通过 sys-off handler（`SYS_OFF_MODE_POWER_OFF`）注册，而不是直接赋值 `pm_power_off`（工程判断，未对照 6.12 源码核对）。
3. 关机后必须拔插电源、电源键失效，对普通路由与 NAS 用户体验差。`KNOWN-ISSUES.md` KI-08「不采用官方 G2227 poweroff 路径」的决定与证据一致，建议保持。
4. 若将来实现，应作为显式可选项，并在有人值守的真机上先验证：SATA 先 flush，再断电，之后拔插电源重启。验证不在本次只读范围内。

## 6. 边界与后续只读采集

### 本次未覆盖

- Fireblossom：网络搜索没有得到可核查的 RTD1296 源码仓库，本文未引用，也不据此下结论。
- 官方 4.9.282 内核源码和补丁没有找到。iStoreOS 17b7b13 的 `target/linux/realtek` 里没有内核补丁目录。BPI 4.9.119 副本缺 `net/`、`drivers/i2c`、`drivers/leds`，这些内容只能看上游在线目录，其中 `net/core` 只列了文件名，没有读内容。
- 官方二进制已反汇编 `g22xx_pm_power_off`、`g22xx_poweroff_probe`、`rtd129x_mac4_led`、`rtd129x_mac4_led_timer_handler`、`rtk_led_probe`、`rtd129x_phy_8211f_init`、`set_ext_phy`/`get_ext_phy`，并扫描了 `re865x_probe` 的属性读取。`rtd129x_hwnat_clk_init` 只做了调用点定位，`ahci_rtk_shutdown` 和 `dt_cpufreq_probe` 没有反汇编。
- 第 1 节提到的 `rtl_nic.c:19874` 一处 `rtl865x_addRoute` 调用没有核对宏条件。

### 后续只读工作

LED 寄存器快照、`rtk_led_probe`、`rtd129x_phy_8211f_init` 和官方 `/sys/class/leds` 已在第 7 节完成。剩余工作为：

1. 在官方固件上补采 `/sys/devices/system/cpu/cpufreq/policy*/` 的 `scaling_*`、`cpuinfo_*`，以及空闲与负载下的 `pll_scpu` 频率。
2. 向 LinkEase 或 Realtek 索取官方 4.9.282 内核的 GPL 对应源码，用于确认 L3/L4 hook 和 `pll_scpu` 编程序列。

## 7. LED 寄存器快照与官方函数反汇编

本节依据补充证据，取代第 2.C、2.D、3、6 节中与之冲突的表述。方法同前：只读 `official/x/emmc.Image`（文件偏移 = 虚拟地址 − 0xffffff8008280000）和 `backup/` 里已有采集，未连接真机。

结论：

1. 8211F：写入目标已确认，是 PHY 地址 1 的 MDIO 页 0xd04、寄存器 16，值 0x6c11，真机 dmesg 证明确实执行过。数据手册的位域定义见 7.3。
2. `led-io`：官方内核里没有任何读取者，`rtk_led_probe` 在 ARS2 上没有设备可绑，也没有执行。没有软件驱动 SATA 灯的证据。
3. 快照：MISC 11、12 在官方运行时是 I2C4 复用的输入；ISO 29 是输出，值与红绿灯无关；ISO 27 不是 GPIO 输出。

### 7.1 寄存器快照解码

- 数据：`backup/official-full-20261128/registers-led-{00,01,10,11,restore}.txt`，每份取 MISC 0x9801b100–0x9801b13f 和 ISO 0x98007100–0x9800713f。ISO 寄存器名取自 `repo/port/hwnat/AsicDriver/iso_reg.h:6406-6523`（GPDIR 0x98007100、GPDATO 0x98007104、GPDATI 0x98007108）。没有找到 MISC 的头文件，MISC 布局（0x9801b100 起 DIR，0x9801b110 起 DATO）是从数值推断的：0x9801b11c 在 00/01/10/11 四个状态下依次为 0/4/2/6，正好是 GPIO 98 为 bit2、GPIO 97 为 bit1，与 gpiolib 一致。
- MISC 11、12：DIR 字 0x9801b100 在五份快照里都是 0x00008040，bit 11、12 为 0，即输入；DATO 字 0x9801b110 的 bit 11、12 也为 0。`backup/official-regs/pinmux-pins.txt:14-15`：pin 11 为 `i2c_scl_4`、pin 12 为 `i2c_sda_4`，由 `9801ba00.i2c` 以 i2c4 功能占用。BPI `pinctrl-rtd129x.h:56-57,333-334` 同样把 P_MISC_BASE+11、+12 定义为这两个信号。采集时 ata1 有盘且链路 up（`system-full-clean.txt:1037-1038`），两个引脚仍无输出。结论：官方运行时 MISC 11、12 不是 LED 输出。
- ISO 27：DIR 字 0x98007100 为 0xa0000006，bit 27 为 0，是输入；`pinmux-pins.txt:131` 显示它是 `etn_led_link` 复用。不是 GPIO 灯输出。
- ISO 29：DIR bit 29 为 1，是输出（bit 1、2、31 也是输出）。DATO 字 0x98007104 的 bit 29 在 restore、00、01 里为 1，在 10、11 里为 0，与红绿灯取值不对应。gpiolib 的 gpio-130 在 restore 为 hi、其余为 lo，且在 00、01 两份里与同一份快照的寄存器位相反。这与官方 `rtd129x_mac4_led_timer_handler`（交替调用 `rtd129x_mac4_led`）在两次读取之间翻转 ISO 29 相符，但只有五个样本，不能当作定量证明。`led-gpios` 的第四个 cell 为 1，按同一 DTS 中 `leds` 节点的写法是 ACTIVE_LOW。函数名含 mac4（eth0，WAN），仓库 `rtl_nic.c:7465-7473` 也只在 eth0 上操作这个 GPIO。
- 官方 `re865x_probe` 用 `devm_gpiod_get_array`（+0xbb8，con_id 为 `led`，即 DT 属性 `led-gpios`）取灯 GPIO，再读 `gpio_link_led_pattern` 的 4 个 u32（+0xbe8）。在它的字符串操作数里没有看到 `gpios`。仓库驱动用 `gpios` 取到 ISO 27，与官方不一致，官方对应的是 ISO 29。

### 7.2 rtk_led_probe 与 led-io

- 反汇编 `rtk_led_probe`（0xffffff80089eaac0，0x5b8 字节）：先读 `led-num`；对每个 i 用 sprintf 生成 `led%d`、`led%d-trigger`、`led%d-active-low`，用 `of_get_named_gpio_flags` 取 GPIO，经 `devm_gpio_request`、`gpiod_direction_output_raw` 后 `led_classdev_register`。平台驱动名 `rtk-leds`，兼容串 `Realtek,rtk-leds`（Image 文件偏移 0xa75be0、0xbc6e70）。
- 它不读 `led-io`。整个 `emmc.Image` 里没有 `led-io`、`led_io` 字符串（`led-gpios` 由 con_id 拼出，不在镜像里是预期的）。`ahci_rtk_probe` 引用的属性字符串只有 `hostinit-mode`、`gpios`、`reg`，也不读 `led-io`。
- 官方 DTS 没有 `led-num` 和 `rtk-leds` 节点（`official-main.dts`、`official-running.dts` 检索无命中）。`led-io` 只出现在两个 sata-port 子节点（`official-running.dts:1055,1063`）。
- 官方 dmesg 没有 `rtk_led_probe`：该函数的第一条 printk 会输出自己的函数名，而 `system-full-clean.txt` 从 `Booting Linux`（行 169）起完整，检索不到。`/sys/class/leds` 只有 `green:router`、`red:router`，均在 `platform/leds` 下（`sysfs-debugfs-full-clean.txt:82-84`）。`ata1`、`ata2` 只是 libata 的 LED trigger 名（`registers-led-restore.txt:6`），不是 LED 设备。
- 结论：`led-io` 在 ARS2 官方内核里没有读取者，MISC 11、12 实际是 I2C4，所以它是遗留属性，不能用来推断 SATA 灯的 GPIO 或极性。没有任何一手证据表明 ARS2 有软件驱动的 SATA 灯。

### 7.3 phy_8211f_led_mode 的写入目标

- 官方 `rtd129x_phy_8211f_init`（0xffffff800878e5c8，0x22c 字节）由 `rtd129x_hwnat_clk_init` 内五处调用（+0x5f8、+0x980、+0xa0c、+0xab0、+0xb88）。入口读 PHY 寄存器 2、3 作 ID：ID1=0x1c 且 ID2 为 0xc916 或 0xc859，或 ID1=0x937c 且 (ID2 & 0xffe0)=0x4020 时继续，否则跳过。
- 继续后先做与仓库源码相同的 CLK_OUT 关闭、SSC（页 0xa43 寄存器 25；页 0xc44 寄存器 19=0x5f00、23=0x4f00）和 PHY 复位。随后读全局变量 0xffffff8008fbe60c（初值 -1），该变量在 `re865x_probe+0xc64` 处于读到 DT 属性 `phy_8211f_led_mode`（+0x2bc）时赋值。不是 -1 就打印 `Setting LED mode of RTL8211F (phyid %d) to 0x%x`，并调用 `set_ext_phy(phyid, 0xd04, 16, 全局值)`。
- `set_ext_phy`（0xffffff800878e570）汇编：向 PHY 寄存器 31 写页号，写目标寄存器，再把寄存器 31 写回 0。全部经 `rtl8651_setAsicEthernetPHYReg`，即 HWNAT 自己的 MDIO。
- 真机证据：`system-full-clean.txt:489`：`[    4.972005] Setting LED mode of RTL8211F (phyid 1) to 0x6c11`。所以官方运行时确实向 PHY 地址 1（HWNAT MAC5，外置 8211F，LAN）的页 0xd04 寄存器 16 写了 0x6c11。没有 phyid 4 的同类行（嵌入式 GPHY 的 ID 不满足条件）。
- 写入目标是外置 PHY 的内部寄存器，不是 SoC 寄存器。[RTL8211F 数据手册第 7.14 节](https://www.alldatasheet.com/html-pdf/1131976/REALTEK/RTL8211F-CG/11642/33/RTL8211F-CG.html) 给出了位域：LED0 的 active/10M/100M/1000M 分别使用 bit 0/1/3/4；LED1 使用 bit 5/6/8/9；LED2 使用 bit 10/11/13/14。
- `0x6c11` 置位 bit 0、4、10、11、13、14，即 LED0=1000M link+active，LED2=10/100/1000M link+active，LED1 不启用。数据手册同时要求写完后把页选择寄存器 31 恢复为 0；仓库 `set_ext_phy` 已这样做。物理灯颜色与 LED0/2 的对应关系仍需实物确认。
- 候选前的仓库基线只匹配 ID2=0xc916，没有 0xc859，也没有 0xd04 写入；DTS 没有 `phy_8211f_led_mode`，所以 LAN 口 PHY 的 LED 寄存器保持上电或 bootcode 状态。候选实现见 7.6。
- 复现边界：只原样写官方值 0x6c11，并利用现有 `set_ext_phy` 恢复页 0；不尝试其他 LED 组合。

### 7.4 仍然阻塞

1. 前面板每个灯对应哪个信号：没有一手证据，需要人工观察灯或原理图。
2. ISO 27（`etn_led_link`）和 ISO 28（`etn_led_rxtx`）由 ASIC 驱动灯的语义：只确认了复用被选用。
3. SATA 灯：官方没有软件消费者，是否存在硬件直驱灯无法从现有资料判断。

### 7.5 当前 6.12 的只读寄存器对照与实物结果

- 通过一次性内核模块使用 `ioremap` 读取，不写寄存器：当前 `0x98007310=0x00001400`、`0x98007314=0x00000000`；官方五份快照均为 `0x15555401`、`0x40005800`。
- 按 BPI-W2 `pinctrl-rtd129x.h` 的字段布局，ISO 27/28 在 `0x98007310` 的 bit 26/28。官方值对应 `etn_led`，当前为 `gpio`。ISO 29 在 `0x98007314` 的 bit 16/17，当前与官方均为 `gpio`。
- 因此，当前 ISO 29 的标准 `gpio-leds/netdev` 能改变 GPIO 状态，但 WAN 灯没有实物变化；不能把 ISO 29 当作已完成的 WAN 修复。
- 临时测试模块只对 ISO 27/28 执行字段级读改写：`0x00001400 -> 0x14001400`。没有取得实物有效证据，已卸载并确认 `restored=00001400`，不能据此宣称灯已修复。
- 同一只读模块确认 ASIC `LEDCR0=0x00200000`，即 `LEDMODE_DIRECT` 已启用；官方五份快照在该地址也为 `0x00200000`。当前证据把 WAN 灯问题限制在引脚复用、物理灯位或硬件连接，而不是缺少 ASIC DIRECT 配置。

### 7.6 RTL8211F 候选实现与验收方法

- 按 7.3 的官方反汇编结果，在 `rtl_nic.c` 读取可选 `phy_8211f_led_mode`，限制为 16 位；在 `rtd129x_clk.c` 的 8211F 初始化末尾写入页 `0xd04`、寄存器 16。ARS2 DTS 使用官方原值 `0x6c11`，不试写其他位域。
- 候选源码已通过 `make verify`、ShellCheck 和增量内核编译，编译日志没有 warning/error；编译后的 DTB 已回读确认 `phy_8211f_led_mode = <0x6c11>`。
- 本地完整同步后生成 `.img`，SHA-256 为 `ce57bc818646ebe2478f599ff2ab99107ed87e09474e61e4148bafcc6b0a3d11`；包内 kernel、root、DTB 均已按 manifest 独立重算哈希通过。本机没有发布私钥，真机 `sysupgrade -T` 正确报告 `Image signature not present`；未使用 `-F` 绕过，临时镜像已删除。
- CI run `46707013321`（提交 `5eb13aa`）完整通过，只有一个 artifact 且没有 Node.js 弃用告警。其签名 `.img` SHA-256 为 `ba6a78003572a8088ed9989c77aab267aad5075abd2075c5c0d7c1e8dc6f671c`；下载后本地/真机哈希一致，真机 `sysupgrade -T` 全部返回 `OK`，临时文件已删除。该结果只证明镜像和签名有效，不代表灯效已验收。
- 真机验收必须分别记录：启动日志出现 PHY 1 写入 `0x6c11`；LAN 链路仍为 1000 Mb/s 全双工；iperf3 单流/四流吞吐不劣于 `ars2.7` 的已有结果；SATA、Docker 和 SSH 正常；最后由实物观察确认 LAN 指示灯及插拔联动。没有这些证据前仍是候选，不发布为稳定版本。
- 第二轮本地增量构建在 2 分 40 秒内完成，使用独立本地测试签名，镜像 SHA-256 为 `fdd8a0ecb440812610fd19fef16bf29420033dcc76b742bb7463baa548c56058`。真机 `sysupgrade -T`、保留配置升级、kernel/fw table 回读和临时公钥清理均通过。
- 正式 CI run `47530364317` 的 artifact SHA-256 为 `fbf55c7a1e6920bff87e859a1b891b89b0152568d2cafc7acc14384096a471db`；CONTROL、kernel、DTB、root 内部哈希及真机 `sysupgrade -T` 均通过。该旧候选未再次刷写，最终发布使用包含后续修复的新 CI 候选。
- 启动日志确认 `Setting LED mode of RTL8211F (phyid 1) to 0x6c11`。实物确认绿色链路灯、活动闪烁、拔线熄灭和重新插入恢复。6 轮 50 Mbit/s UDP 间歇测试每轮接收约 19.35 MiB，活动时闪烁/变化，停止 3 秒后稳定绿灯。LAN 闪烁频率约为 WAN 的 6–10 倍且亮度较低，属于不同灯控硬件路径和电气特性的实测差异，不修改官方功能位。
- 第二轮网络回归：单流三轮中位数 939.995 Mbit/s，四流 941.144 Mbit/s；15 分钟 LAN+SATA+Docker 平均 936.097 Mbit/s，结束温度 82.27°C，SATA 6.0 Gbps、SMART/CRC 为 0、Jellyfin healthy，无新增 ATA/I/O 或内核异常。

### 7.7 当前 CI 的 WAN 灯实物闭环

- 当前候选不再依赖历史 ISO 29 试验来推断灯效。只读状态为 `green:wan` 使用 netdev trigger，GPIO 为低有效输出。
- 链路空闲时，WAN 口右侧绿灯常亮，偶发背景活动闪烁。
- 60 秒真实 WAN 四流测试中，右侧绿灯与上游交换机同步连续活动闪烁；流量停止后恢复常亮。
- 拔线时实物右侧绿灯熄灭，日志同时记录 `Link detected: no` 和 `brightness=0`；插回后实物恢复常亮，日志恢复 `yes/1`。
- 全程未写 LED GPIO、pinmux 或 ASIC。原始用户观察、流量 JSON 和链路日志位于 `backup/wan-led-20261207/`。
- 因此 R1.1 已完成。历史 ISO 27/28/29 资料用于解释硬件路径，不再作为当前灯效缺陷或重复实验依据。
