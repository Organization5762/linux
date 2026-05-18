/*
 * Minimal PIO READ_HW ioctl diagnostic.
 */

#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

#include <misc/rp1_pio_if.h>

int main(int argc, char **argv)
{
	struct rp1_access_hw_args args;
	uint32_t addr = 0xf0000000;
	uint32_t len = sizeof(uint32_t);
	uint32_t data[32] = {};
	int ret;
	int fd;

	if (argc > 1)
		addr = strtoul(argv[1], NULL, 0);
	if (argc > 2)
		len = strtoul(argv[2], NULL, 0);
	if (!len || len > sizeof(data)) {
		fprintf(stderr, "len must be 1..%zu\n", sizeof(data));
		return 2;
	}

	fd = open("/dev/pio0", O_RDWR | O_CLOEXEC);
	if (fd < 0) {
		perror("/dev/pio0");
		return 1;
	}

	args.addr = addr;
	args.len = len;
	args.data = data;
	errno = 0;
	ret = ioctl(fd, PIO_IOC_READ_HW, &args);
	printf("ret=%d errno=%d (%s) addr=0x%08x len=%u", ret, errno,
	       strerror(errno), addr, len);
	for (uint32_t i = 0; i < (len + 3) / 4; i++)
		printf(" data[%u]=0x%08x", i, data[i]);
	printf("\n");

	close(fd);
	return ret < 0 ? 1 : 0;
}
