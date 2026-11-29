/*
 * rtd129x_lockapi.h — 移植自 BPI-W2-bsp linux-rtk
 * 宏定义原样保留；_rtk_lockapi_* 由本模块的 lockapi_stub.c 实现
 * （厂商内核里是跨核硬件信号量，这里用本地 spinlock 代替：
 *  单系统内只有 eMMC 驱动自己用 DBG_PORT，本地锁足够）
 */
#ifndef _RTD129x_LOCKAPI_H_
#define _RTD129x_LOCKAPI_H_

#define EN_SPINLOCK_IRQ

#define LINE2STR_DETAIL(x) #x
#define LINE2STR(x) LINE2STR_DETAIL(x)
#define _AT_(X) __FILE__ " " LINE2STR(X)
#define _at_(X) X " " LINE2STR(__LINE__)

#define rtk_lockapi_trylock(X,Y)         _rtk_lockapi_trylock(&X,Y)
#define rtk_lockapi_lock(X,Y)            _rtk_lockapi_lock(&X,Y)
#define rtk_lockapi_unlock(X,Y)          _rtk_lockapi_unlock(X,Y)

#define rtk_lockapi_trylock2(X,Y)        _rtk_lockapi_trylock2(&X,Y)
#define rtk_lockapi_lock2(X,Y)           _rtk_lockapi_lock2(&X,Y)
#define rtk_lockapi_unlock2(X,Y)         _rtk_lockapi_unlock2(X,Y)

#define rtk_lockapi_trylock3(X,Y,Z)        _rtk_lockapi_trylock3(&X,Y,Z)
#define rtk_lockapi_lock3(X,Y,Z)         _rtk_lockapi_lock3(&X,Y,Z)
#define rtk_lockapi_unlock3(X,Y,Z)       _rtk_lockapi_unlock3(X,Y,Z)

int _rtk_lockapi_trylock( unsigned long * pflags, char * log_msg );
int _rtk_lockapi_lock( unsigned long * pflags, char * log_msg );
int _rtk_lockapi_unlock( unsigned long flags, char * log_msg );

int _rtk_lockapi_trylock2( unsigned long * pflags, char * log_msg );
int _rtk_lockapi_lock2( unsigned long * pflags, char * log_msg );
int _rtk_lockapi_unlock2( unsigned long flags, char * log_msg );

int _rtk_lockapi_trylock3( unsigned long * pflags, char * log_msg, int log_line );
int _rtk_lockapi_lock3( unsigned long * pflags, char * log_msg, int log_line );
int _rtk_lockapi_unlock3( unsigned long flags, char * log_msg, int log_line );

#endif /* _RTD129x_LOCKAPI_H_ */
