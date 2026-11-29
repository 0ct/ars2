#ifndef ARS2_HWNAT_COMPAT_H
#define ARS2_HWNAT_COMPAT_H

#include <linux/errno.h>
#include <linux/fs.h>
#include <linux/io.h>
#include <linux/kobject.h>
#include <linux/module.h>
#include <linux/netdevice.h>
#include <linux/proc_fs.h>
#include <linux/reboot.h>
#include <linux/reset.h>
#include <linux/skbuff.h>
#include <linux/slab.h>
#include <linux/types.h>

#define reset_control_get devm_reset_control_get
#define __iounmap iounmap
#define PDE_DATA(inode) pde_data(inode)

/* machine_restart() is no longer exported; kernel_restart() is the
 * exported equivalent for a driver-initiated reboot. */
#define machine_restart(cmd) kernel_restart(cmd)

/* driver-internal link event states, not kobject_uevent() actions */
#define KOBJ_LINKDOWN 2
#define KOBJ_LINKUP 3
#define KOBJ_MAX 4

#define RTK_PM_STATE PM_SUSPEND_ON

/*
 * The vendor tree patched struct sk_buff with srcVlanId/srcPort members.
 * Keep the same values in the last two words of skb->cb (48 bytes) and use
 * typed accessors: a plain "cb[40]" byte slot would truncate the 12-bit
 * VLAN id and the 0xFFFF "no port" sentinel.
 */
#define ARS2_SKB_SRC_VLAN_OFF 40
#define ARS2_SKB_SRC_PORT_OFF 44

static inline u32 ars2_skb_src_vlan(const struct sk_buff *skb)
{
	u32 vid;

	memcpy(&vid, &skb->cb[ARS2_SKB_SRC_VLAN_OFF], sizeof(vid));
	return vid;
}

static inline void ars2_skb_set_src_vlan(struct sk_buff *skb, u32 vid)
{
	memcpy(&skb->cb[ARS2_SKB_SRC_VLAN_OFF], &vid, sizeof(vid));
}

static inline u32 ars2_skb_src_port(const struct sk_buff *skb)
{
	u32 pid;

	memcpy(&pid, &skb->cb[ARS2_SKB_SRC_PORT_OFF], sizeof(pid));
	return pid;
}

static inline void ars2_skb_set_src_port(struct sk_buff *skb, u32 pid)
{
	memcpy(&skb->cb[ARS2_SKB_SRC_PORT_OFF], &pid, sizeof(pid));
}

static inline struct proc_dir_entry *ars2_proc_create_data(const char *name,
	umode_t mode, struct proc_dir_entry *parent,
	const struct file_operations *fops, void *data)
{
	struct proc_ops *ops;
	struct proc_dir_entry *entry;

	ops = kzalloc(sizeof(*ops), GFP_KERNEL);
	if (!ops)
		return NULL;
	ops->proc_open = fops->open;
	ops->proc_read = fops->read;
	ops->proc_write = fops->write;
	ops->proc_lseek = fops->llseek;
	ops->proc_release = fops->release;
	ops->proc_poll = fops->poll;
	ops->proc_ioctl = fops->unlocked_ioctl;
#ifdef CONFIG_COMPAT
	ops->proc_compat_ioctl = fops->compat_ioctl;
#endif
	ops->proc_mmap = fops->mmap;
	ops->proc_get_unmapped_area = fops->get_unmapped_area;
	entry = proc_create_data(name, mode, parent, ops, data);
	if (!entry)
		kfree(ops);
	return entry;
}

#endif
