#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include <sys/mount.h>

static void mark(const char *msg, unsigned long long blk)
{
	int fd = open("/dev/mmcblk0", O_WRONLY);
	if (fd < 0)
		return;
	lseek(fd, blk * 512, SEEK_SET);
	write(fd, msg, strlen(msg));
	fsync(fd);
	close(fd);
}

int main(void)
{
	mark("STATIC_INIT_ALIVE\n", 102810);
	mount("proc", "/proc", "proc", 0, 0);
	mark("PROC_MOUNTED\n", 102811);
	mark("BEFORE_EXEC_SH\n", 102812);
	{
		char *argv[] = { "/bin/sh", "-c",
			"echo DYN_SH_RAN | dd of=/dev/mmcblk0 bs=512 seek=102813 count=1 conv=fsync 2>/dev/null",
			0 };
		char *envp[] = { "PATH=/bin:/sbin", 0 };
		execve("/bin/sh", argv, envp);
	}
	mark("EXEC_SH_FAILED\n", 102814);
	for (;;)
		pause();
	return 0;
}
