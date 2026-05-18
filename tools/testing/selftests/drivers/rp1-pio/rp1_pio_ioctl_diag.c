/*
 * Minimal PIO ioctl diagnostics for selecting a harmless RP1 firmware hook.
 */

#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

#include <misc/rp1_pio_if.h>

static int open_pio(void)
{
	int fd = open("/dev/pio0", O_RDWR | O_CLOEXEC);

	if (fd < 0) {
		perror("/dev/pio0");
		exit(1);
	}

	return fd;
}

static int run_ioctl(int fd, unsigned long nr, void *arg)
{
	int ret;

	errno = 0;
	ret = ioctl(fd, nr, arg);
	printf("ret=%d errno=%d (%s)\n", ret, errno, strerror(errno));
	return ret < 0 ? 1 : 0;
}

int main(int argc, char **argv)
{
	const char *op = argc > 1 ? argv[1] : "is-claimed";
	unsigned int sm = argc > 2 ? strtoul(argv[2], NULL, 0) : 0;
	int fd = open_pio();
	int rc;

	if (!strcmp(op, "is-claimed")) {
		struct rp1_pio_sm_claim_args args = { .mask = 1U << sm };

		rc = run_ioctl(fd, PIO_IOC_SM_IS_CLAIMED, &args);
		printf("mask=0x%x claimed_ret=%d\n", args.mask, rc);
	} else if (!strcmp(op, "fifo")) {
		struct rp1_pio_sm_fifo_state_args args = { .sm = sm, .tx = true };

		rc = run_ioctl(fd, PIO_IOC_SM_FIFO_STATE, &args);
		printf("sm=%u level=%u empty=%u full=%u\n", sm, args.level,
		       args.empty, args.full);
	} else if (!strcmp(op, "clear")) {
		struct rp1_pio_sm_clear_fifos_args args = { .sm = sm };

		rc = run_ioctl(fd, PIO_IOC_SM_CLEAR_FIFOS, &args);
		printf("sm=%u\n", sm);
	} else if (!strcmp(op, "restart")) {
		struct rp1_pio_sm_restart_args args = { .mask = 1U << sm };

		rc = run_ioctl(fd, PIO_IOC_SM_RESTART, &args);
		printf("mask=0x%x\n", args.mask);
	} else {
		fprintf(stderr, "usage: %s is-claimed|fifo|clear|restart [sm]\n",
			argv[0]);
		rc = 2;
	}

	close(fd);
	return rc;
}
