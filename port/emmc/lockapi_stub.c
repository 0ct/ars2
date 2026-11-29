// SPDX-License-Identifier: GPL-2.0
/*
 * lockapi 桩实现：厂商内核的跨核硬件信号量，
 * 在主线环境用本地 spinlock 代替（保护 DBG_PORT 共享寄存器访问）。
 */
#include <linux/spinlock.h>
#include "soc/realtek/rtd129x_lockapi.h"

static DEFINE_SPINLOCK(rtk_lockapi_lock);

int _rtk_lockapi_lock2(unsigned long *pflags, char *log_msg)
{
	spin_lock_irqsave(&rtk_lockapi_lock, *pflags);
	return 0;
}

int _rtk_lockapi_unlock2(unsigned long flags, char *log_msg)
{
	spin_unlock_irqrestore(&rtk_lockapi_lock, flags);
	return 0;
}

int _rtk_lockapi_trylock2(unsigned long *pflags, char *log_msg)
{
	if (!spin_trylock_irqsave(&rtk_lockapi_lock, *pflags))
		return 1;
	return 0;
}

int _rtk_lockapi_lock(unsigned long *pflags, char *log_msg)
{
	return _rtk_lockapi_lock2(pflags, log_msg);
}

int _rtk_lockapi_unlock(unsigned long flags, char *log_msg)
{
	return _rtk_lockapi_unlock2(flags, log_msg);
}

int _rtk_lockapi_trylock(unsigned long *pflags, char *log_msg)
{
	return _rtk_lockapi_trylock2(pflags, log_msg);
}

int _rtk_lockapi_lock3(unsigned long *pflags, char *log_msg, int log_line)
{
	return _rtk_lockapi_lock2(pflags, log_msg);
}

int _rtk_lockapi_unlock3(unsigned long flags, char *log_msg, int log_line)
{
	return _rtk_lockapi_unlock2(flags, log_msg);
}

int _rtk_lockapi_trylock3(unsigned long *pflags, char *log_msg, int log_line)
{
	return _rtk_lockapi_trylock2(pflags, log_msg);
}
