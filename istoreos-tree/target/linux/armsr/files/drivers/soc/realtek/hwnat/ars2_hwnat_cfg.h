/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef ARS2_HWNAT_CFG_H
#define ARS2_HWNAT_CFG_H

/*
 * Intentionally empty. Kept so the -include in the built-in Makefile and the
 * mac_integrate.sh hwnat sync entry keep working.
 *
 * CONFIG_BRIDGE is no longer hidden here: rtl865x_netif.h selects
 * RTL_DRV_LAN_NETIF_NAME = "eth1" for CONFIG_RTD_1295_HWNAT before it considers
 * CONFIG_BRIDGE ("br0"), so MAC5 stays eth1 (eth0 = MAC4/WAN) and the vendor
 * bridge code remains compiled in.
 */

#endif
