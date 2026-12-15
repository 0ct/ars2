#include <errno.h>
#include <pthread.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define __iomem
#define GFP_KERNEL 0
#define TASK_INTERRUPTIBLE 1
#define POWER_SAVEING 1
#define AHCI_FLAG_COMMON 0
#define AHCI_HFLAG_YES_FBS 1
#define ATA_PIO4 0
#define ATA_UDMA6 0
#define ATA_PFLAG_EH_IN_PROGRESS 1
#define SHOST_RUNNING 1
#define PM_SUSPEND_STANDBY 1
#define IS_ENABLED(value) (value)
#define EXPORT_SYMBOL_GPL(symbol)
#define MODULE_DEVICE_TABLE(type, name)
#define MODULE_DESCRIPTION(text)
#define MODULE_AUTHOR(text)
#define MODULE_LICENSE(text)
#define MODULE_ALIAS(text)
#define module_platform_driver(driver)
#define dev_info(dev, ...)
#define dev_dbg(dev, ...)
#define dev_err(dev, ...)
#define container_of(ptr, type, member) \
	((type *)((char *)(ptr) - offsetof(type, member)))
#define for_each_available_child_of_node(dev, child) \
	for (child = NULL; child != NULL; )
#define INIT_WORK(work, callback) \
	do { \
		(work)->func = (callback); \
		(work)->pending = false; \
		(work)->running = false; \
		(work)->disabled = 0; \
	} while (0)
#define INIT_DELAYED_WORK(delayed, callback) \
	do { \
		(delayed)->work.func = (callback); \
		(delayed)->work.pending = false; \
		(delayed)->work.running = false; \
		(delayed)->work.disabled = 0; \
	} while (0)
#define ERR_PTR(error) ((void *)(intptr_t)(error))
#define PTR_ERR(pointer) ((intptr_t)(pointer))
#define IS_ERR(pointer) (PTR_ERR(pointer) < 0)
#define IS_ERR_OR_NULL(pointer) (!(pointer) || IS_ERR(pointer))
#define AHCI_SHT(name) .dummy = 0

typedef uint32_t u32;
typedef int gfp_t;

struct work_struct;
struct delayed_work;
struct task_struct;
struct ata_host;
struct ata_port;
struct ata_link;
struct ahci_host_priv;
struct platform_device;
struct scsi_device;
struct reset_control;
struct phy;
struct device_node;

struct work_struct {
	void (*func)(struct work_struct *work);
	bool pending;
	bool running;
	unsigned int disabled;
};

struct delayed_work {
	struct work_struct work;
	unsigned long delay;
};

struct device {
	void *drvdata;
	struct device_node *of_node;
};

struct device_node {
	const char *name;
};

struct platform_device {
	struct device dev;
};

struct ata_port_info {
	unsigned long flags;
	unsigned int pio_mask;
	unsigned int udma_mask;
	const void *port_ops;
};

struct scsi_host_template {
	int dummy;
};

struct ata_port_operations {
	int dummy;
};

struct Scsi_Host {
	int shost_state;
};

struct scsi_device {
	int dummy;
};

struct ata_device {
	struct scsi_device *sdev;
};

struct ata_link {
	struct ata_port *ap;
	struct ata_device device[1];
	unsigned int sata_spd;
};

struct phy {
	int power_count;
};

struct ata_port {
	unsigned int port_no;
	struct ata_link link;
	struct Scsi_Host *scsi_host;
	unsigned long pflags;
};

struct ata_host {
	void *private_data;
	struct ata_port *ports[2];
};

struct ahci_host_priv {
	void *plat_data;
	void *mmio;
	unsigned int nports;
	struct phy *phys[2];
	unsigned long flags;
};

struct of_device_id {
	const char *compatible;
};

struct dev_pm_ops {
	int (*prepare)(struct device *dev);
	int (*suspend)(struct device *dev);
	int (*resume)(struct device *dev);
};

struct platform_driver {
	int (*probe)(struct platform_device *pdev);
	void (*remove)(struct platform_device *pdev);
	void (*shutdown)(struct platform_device *pdev);
	struct {
		const char *name;
		const struct of_device_id *of_match_table;
		const struct dev_pm_ops *pm;
	} driver;
};

struct task_struct {
	int (*fn)(void *data);
	void *data;
	pthread_t thread;
	pthread_mutex_t lock;
	pthread_cond_t wake;
	bool stop;
	bool started;
	bool exited;
};

static pthread_mutex_t work_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t work_change = PTHREAD_COND_INITIALIZER;
static bool init_block;
static bool init_entered;
static bool cancel_waiting;
static bool released;
static int callbacks_after_release;
static int host_ctrl_calls;
static int gpio_calls;
static int detach_calls;
static int gpio_count;
static int fake_mmio;
static struct ahci_host_priv fixture_hpriv;
static struct ata_host fixture_host;
static struct ata_port fixture_port;
static struct Scsi_Host fixture_scsi_host;
static struct device_node fixture_node = { .name = "sata" };

static void *dev_get_drvdata(const struct device *dev)
{
	return dev->drvdata;
}

static void dev_set_drvdata(struct device *dev, void *data)
{
	dev->drvdata = data;
}

static void *platform_get_drvdata(struct platform_device *pdev)
{
	return dev_get_drvdata(&pdev->dev);
}

static void *devm_kzalloc(struct device *dev, size_t size, gfp_t flags)
{
	return calloc(1, size);
}

static void *devm_kcalloc(struct device *dev, size_t count, size_t size,
			  gfp_t flags)
{
	return calloc(count, size);
}

static bool queue_work_locked(struct work_struct *work)
{
	if (work->disabled || work->pending)
		return false;
	work->pending = true;
	return true;
}

static bool schedule_work(struct work_struct *work)
{
	bool queued;

	pthread_mutex_lock(&work_lock);
	queued = queue_work_locked(work);
	pthread_mutex_unlock(&work_lock);
	return queued;
}

static bool schedule_delayed_work(struct delayed_work *work,
				  unsigned long delay)
{
	bool queued;

	pthread_mutex_lock(&work_lock);
	queued = queue_work_locked(&work->work);
	work->delay = delay;
	pthread_mutex_unlock(&work_lock);
	return queued;
}

static bool disable_work_sync(struct work_struct *work)
{
	bool pending;

	pthread_mutex_lock(&work_lock);
	work->disabled++;
	pending = work->pending;
	work->pending = false;
	if (work->running) {
		cancel_waiting = true;
		pthread_cond_broadcast(&work_change);
	}
	while (work->running)
		pthread_cond_wait(&work_change, &work_lock);
	pthread_mutex_unlock(&work_lock);
	return pending;
}

static bool disable_delayed_work_sync(struct delayed_work *work)
{
	return disable_work_sync(&work->work);
}

static bool cancel_delayed_work(struct delayed_work *work)
{
	bool pending = work->work.pending;

	work->work.pending = false;
	return pending;
}

static void rtk_sata_host_ctrl(struct work_struct *work);
static void rtk_sata_power_io_ctrl(struct work_struct *work);

static void run_work(struct work_struct *work)
{
	pthread_mutex_lock(&work_lock);
	if (!work->pending) {
		pthread_mutex_unlock(&work_lock);
		return;
	}
	work->pending = false;
	work->running = true;
	pthread_mutex_unlock(&work_lock);

	if (released)
		callbacks_after_release++;
	if (work->func == rtk_sata_host_ctrl)
		host_ctrl_calls++;
	else if (work->func == rtk_sata_power_io_ctrl)
		gpio_calls++;
	work->func(work);

	pthread_mutex_lock(&work_lock);
	work->running = false;
	pthread_cond_broadcast(&work_change);
	pthread_mutex_unlock(&work_lock);
}

extern struct task_struct *rtk_sata_dev_task;

static int kthread_stop(struct task_struct *task);
static void schedule(void);

static void *task_entry(void *data)
{
	struct task_struct *task = data;
	int result = task->fn(task->data);

	pthread_mutex_lock(&task->lock);
	task->exited = true;
	pthread_cond_broadcast(&task->wake);
	pthread_mutex_unlock(&task->lock);
	return (void *)(intptr_t)result;
}

static struct task_struct *kthread_run(int (*fn)(void *data), void *data,
				       const char *name)
{
	struct task_struct *task = calloc(1, sizeof(*task));

	if (!task)
		return ERR_PTR(-ENOMEM);
	task->fn = fn;
	task->data = data;
	pthread_mutex_init(&task->lock, NULL);
	pthread_cond_init(&task->wake, NULL);
	if (pthread_create(&task->thread, NULL, task_entry, task)) {
		free(task);
		return ERR_PTR(-ENOMEM);
	}
	task->started = true;
	return task;
}

static void schedule(void)
{
	struct task_struct *task = rtk_sata_dev_task;

	if (!task)
		return;
	pthread_mutex_lock(&task->lock);
	while (!task->stop)
		pthread_cond_wait(&task->wake, &task->lock);
	pthread_mutex_unlock(&task->lock);
}

static bool current_thread_should_stop(struct task_struct *task)
{
	bool stop;

	pthread_mutex_lock(&task->lock);
	stop = task->stop;
	pthread_mutex_unlock(&task->lock);
	return stop;
}

static int kthread_stop(struct task_struct *task)
{
	pthread_mutex_lock(&task->lock);
	task->stop = true;
	pthread_cond_broadcast(&task->wake);
	pthread_mutex_unlock(&task->lock);
	pthread_join(task->thread, NULL);
	return 0;
}

#define kthread_should_stop() current_thread_should_stop(rtk_sata_dev_task)

static void set_current_state(int state)
{
}

static int ahci_platform_init_host(struct platform_device *pdev,
				   struct ahci_host_priv *hpriv,
				   const struct ata_port_info *info,
				   const struct scsi_host_template *sht)
{
	pthread_mutex_lock(&work_lock);
	if (init_block) {
		init_entered = true;
		pthread_cond_broadcast(&work_change);
		while (init_block)
			pthread_cond_wait(&work_change, &work_lock);
	}
	pthread_mutex_unlock(&work_lock);
	dev_set_drvdata(&pdev->dev, &fixture_host);
	return 0;
}

static void ata_host_detach(struct ata_host *host)
{
	detach_calls++;
}

static void ata_platform_remove_one(struct platform_device *pdev)
{
	struct ata_host *host = platform_get_drvdata(pdev);

	if (host)
		ata_host_detach(host);
}

static struct ahci_host_priv *ahci_platform_get_resources(
	struct platform_device *pdev, unsigned int flags)
{
	return &fixture_hpriv;
}

static void ahci_platform_enable_clks(struct ahci_host_priv *hpriv)
{
}

static void ahci_platform_disable_clks(struct ahci_host_priv *hpriv)
{
}

static void ahci_platform_enable_resources(struct ahci_host_priv *hpriv)
{
}

static void ahci_platform_disable_resources(struct ahci_host_priv *hpriv)
{
}

static int ahci_platform_suspend_host(struct device *dev)
{
	return 0;
}

static int ahci_platform_resume_host(struct device *dev)
{
	return 0;
}

static void pm_runtime_disable(struct device *dev)
{
}

static void pm_runtime_set_active(struct device *dev)
{
}

static void pm_runtime_enable(struct device *dev)
{
}

static int phy_init(struct phy *phy)
{
	return 0;
}

static int phy_power_on(struct phy *phy)
{
	return 0;
}

static int phy_set_mode(struct phy *phy, int mode)
{
	return 0;
}

static unsigned int readl(const void *address)
{
	return 0;
}

static void writel(unsigned int value, void *address)
{
}

static void *ioremap(unsigned long address, size_t size)
{
	return &fake_mmio;
}

static void iounmap(void *address)
{
}

static void msleep(unsigned int milliseconds)
{
}

static int of_get_named_gpio(struct device_node *node, const char *name,
			     int index)
{
	if (index == 0 && gpio_count > 0)
		return 0;
	return -1;
}

static int of_property_read_u32(const struct device_node *node,
				const char *name, u32 *value)
{
	return -1;
}

static struct reset_control *of_reset_control_get_by_index(
	struct device_node *node, int index)
{
	return ERR_PTR(-EINVAL);
}

static int reset_control_deassert(struct reset_control *reset)
{
	return 0;
}

static int reset_control_assert(struct reset_control *reset)
{
	return 0;
}

static int gpio_request(int gpio, const char *name)
{
	return 0;
}

static void gpio_set_value(int gpio, int value)
{
}

static void gpio_free(int gpio)
{
}

static void ata_scsi_user_scan(struct Scsi_Host *host, unsigned int channel,
			       unsigned int id, unsigned int lun)
{
}

static void scsi_remove_device(struct scsi_device *device)
{
}

static const struct ata_port_operations ahci_platform_ops;
static int RTK_PM_STATE;

enum rtd_chip_id {
	CHIP_ID_RTD129X = 0x1290,
	CHIP_ID_RTD1619 = 0x1619,
	CHIP_ID_RTD1319 = 0x1319,
};

enum rtd_chip_revision {
	RTD_CHIP_REVISION_A = 0,
};

static enum rtd_chip_id get_rtd_chip_id(void)
{
	return CHIP_ID_RTD129X;
}

static enum rtd_chip_revision get_rtd_chip_revision(void)
{
	return RTD_CHIP_REVISION_A;
}

#include "../port/sata/ahci_rtk.c"

struct fixture {
	struct platform_device pdev;
	struct ahci_rtk_dev *ahci_dev;
};

static void fixture_init(struct fixture *fixture, bool host_present,
			 bool queue_gpio, bool block_init)
{
	memset(fixture, 0, sizeof(*fixture));
	memset(&fixture_hpriv, 0, sizeof(fixture_hpriv));
	memset(&fixture_host, 0, sizeof(fixture_host));
	memset(&fixture_port, 0, sizeof(fixture_port));
	memset(&fixture_scsi_host, 0, sizeof(fixture_scsi_host));
	rtk_sata_dev_task = NULL;
	g_hpriv = &fixture_hpriv;
	released = false;
	callbacks_after_release = 0;
	host_ctrl_calls = 0;
	gpio_calls = 0;
	detach_calls = 0;
	gpio_count = queue_gpio ? 1 : 0;
	init_block = block_init;
	init_entered = false;
	cancel_waiting = false;
	fixture_node = (struct device_node) { .name = "sata" };
	fixture->pdev.dev.of_node = &fixture_node;
	fixture->ahci_dev = devm_kzalloc(&fixture->pdev.dev,
					 sizeof(*fixture->ahci_dev), GFP_KERNEL);
	fixture->ahci_dev->dev = &fixture->pdev.dev;
	fixture->ahci_dev->hpriv = &fixture_hpriv;
	fixture->ahci_dev->state = RUNNING;
	fixture_hpriv.plat_data = fixture->ahci_dev;
	fixture_host.private_data = &fixture_hpriv;
	INIT_DELAYED_WORK(&fixture->ahci_dev->work, rtk_sata_host_ctrl);
	INIT_WORK(&fixture->ahci_dev->gpio, rtk_sata_power_io_ctrl);
	if (host_present)
		dev_set_drvdata(&fixture->pdev.dev, &fixture_host);
	schedule_delayed_work(&fixture->ahci_dev->work, 200);
	if (queue_gpio)
		schedule_work(&fixture->ahci_dev->gpio);
	rtk_sata_dev_task = kthread_run(rtk_sata_dev_fun, fixture->ahci_dev,
					"test sata");
}

static void fixture_release(struct fixture *fixture)
{
	released = true;
}

static void fixture_destroy(struct fixture *fixture)
{
	if (!IS_ERR_OR_NULL(rtk_sata_dev_task))
		kthread_stop(rtk_sata_dev_task);
	rtk_sata_dev_task = NULL;
	free(fixture->ahci_dev);
}

static int check(bool condition, const char *message, int failures)
{
	if (!condition) {
		printf("FAIL %s\n", message);
		return failures + 1;
	}
	return failures;
}

static int test_remove_after_release(void)
{
	struct fixture fixture;
	int failures = 0;
	bool thread_stopped;

	fixture_init(&fixture, true, true, false);
	ahci_rtk_driver.remove(&fixture.pdev);
	thread_stopped = rtk_sata_dev_task == NULL;
	fixture_release(&fixture);
	run_work(&fixture.ahci_dev->work.work);
	run_work(&fixture.ahci_dev->gpio);
	failures = check(thread_stopped, "thread remains active", failures);
	failures = check(callbacks_after_release == 0,
			 "callback ran after devres release", failures);
	failures = check(!fixture.ahci_dev->work.work.pending,
			 "delayed work requeued", failures);
	failures = check(!fixture.ahci_dev->gpio.pending,
			 "GPIO work requeued", failures);
	failures = check(detach_calls == 1, "host detach count", failures);
	fixture_destroy(&fixture);
	return failures;
}

static int test_queued_before_hostinit(void)
{
	struct fixture fixture;
	int failures = 0;

	fixture_init(&fixture, false, true, false);
	ahci_rtk_driver.remove(&fixture.pdev);
	fixture_release(&fixture);
	run_work(&fixture.ahci_dev->work.work);
	run_work(&fixture.ahci_dev->gpio);
	failures = check(callbacks_after_release == 0,
			 "pre-hostinit callback ran after release", failures);
	failures = check(detach_calls == 0, "NULL host was detached", failures);
	failures = check(rtk_sata_dev_task == NULL,
			 "pre-hostinit thread remains active", failures);
	fixture_destroy(&fixture);
	return failures;
}

static int test_repeated_remove(void)
{
	struct fixture fixture;
	int failures = 0;

	fixture_init(&fixture, true, true, false);
	ahci_rtk_driver.remove(&fixture.pdev);
	ahci_rtk_driver.remove(&fixture.pdev);
	fixture_release(&fixture);
	run_work(&fixture.ahci_dev->work.work);
	run_work(&fixture.ahci_dev->gpio);
	failures = check(detach_calls == 1, "repeated remove detached twice", failures);
	failures = check(callbacks_after_release == 0,
			 "repeated remove reactivated work", failures);
	failures = check(rtk_sata_dev_task == NULL,
			 "repeated remove left thread active", failures);
	fixture_destroy(&fixture);
	return failures;
}

struct remove_thread {
	struct fixture *fixture;
	bool done;
};

static void *work_entry(void *data)
{
	run_work(data);
	return NULL;
}

static void *remove_entry(void *data)
{
	struct remove_thread *remove = data;

	ahci_rtk_driver.remove(&remove->fixture->pdev);
	pthread_mutex_lock(&work_lock);
	remove->done = true;
	pthread_cond_broadcast(&work_change);
	pthread_mutex_unlock(&work_lock);
	return NULL;
}

static int test_running_before_remove(void)
{
	struct fixture fixture;
	struct remove_thread remove = { .fixture = &fixture };
	pthread_t work_thread;
	pthread_t remove_tid;
	struct work_struct *work;
	int failures = 0;
	bool returned_early;

	fixture_init(&fixture, false, false, true);
	work = &fixture.ahci_dev->work.work;
	pthread_create(&work_thread, NULL, work_entry, work);
	pthread_mutex_lock(&work_lock);
	while (!init_entered)
		pthread_cond_wait(&work_change, &work_lock);
	pthread_mutex_unlock(&work_lock);
	pthread_create(&remove_tid, NULL, remove_entry, &remove);
	pthread_mutex_lock(&work_lock);
	while (!remove.done && !cancel_waiting)
		pthread_cond_wait(&work_change, &work_lock);
	returned_early = remove.done;
	pthread_mutex_unlock(&work_lock);
	if (returned_early)
		fixture_release(&fixture);
	pthread_mutex_lock(&work_lock);
	init_block = false;
	pthread_cond_broadcast(&work_change);
	pthread_mutex_unlock(&work_lock);
	pthread_join(work_thread, NULL);
	pthread_join(remove_tid, NULL);
	if (!released)
		fixture_release(&fixture);
	run_work(work);
	failures = check(!returned_early,
			 "remove returned while callback was running", failures);
	failures = check(callbacks_after_release == 0,
			 "running callback resumed after release", failures);
	failures = check(!work->pending,
			 "running callback requeued after remove", failures);
	failures = check(detach_calls == 1,
			 "initialized host was not detached once", failures);
	fixture_destroy(&fixture);
	return failures;
}

static int test_normal_operation(void)
{
	struct fixture fixture;
	int failures = 0;

	fixture_init(&fixture, true, true, false);
	run_work(&fixture.ahci_dev->work.work);
	run_work(&fixture.ahci_dev->gpio);
	failures = check(host_ctrl_calls == 1, "normal host work did not run", failures);
	failures = check(gpio_calls == 1, "normal GPIO work did not run", failures);
	failures = check(fixture.ahci_dev->work.work.pending,
			 "normal host work did not requeue", failures);
	failures = check(fixture.ahci_dev->gpio.pending,
			 "normal GPIO work did not requeue", failures);
	failures = check(rtk_sata_dev_task != NULL,
			 "normal operation stopped thread", failures);
	failures = check(detach_calls == 0,
			 "normal operation detached host", failures);
	fixture_destroy(&fixture);
	return failures;
}

int main(int argc, char **argv)
{
	int failures;

	if (argc != 2) {
		fprintf(stderr, "usage: %s SCENARIO\n", argv[0]);
		return 2;
	}
	if (!strcmp(argv[1], "remove_after_release"))
		failures = test_remove_after_release();
	else if (!strcmp(argv[1], "queued_before_hostinit"))
		failures = test_queued_before_hostinit();
	else if (!strcmp(argv[1], "repeated_remove"))
		failures = test_repeated_remove();
	else if (!strcmp(argv[1], "running_before_remove"))
		failures = test_running_before_remove();
	else if (!strcmp(argv[1], "normal_operation"))
		failures = test_normal_operation();
	else {
		fprintf(stderr, "unknown scenario: %s\n", argv[1]);
		return 2;
	}
	printf("%s %s\n", argv[1], failures ? "FAIL" : "PASS");
	return failures ? 1 : 0;
}
