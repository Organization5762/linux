/*
 * RP1 PIO baseline throughput benchmark.
 *
 * This intentionally does not configure a PIO program. Configure the program,
 * pins and SM separately through the existing rp1-pio/PIOLib path, then run
 * this benchmark against the already-consuming TX FIFO.
 */

#define _GNU_SOURCE

#include <errno.h>
#include <fcntl.h>
#include <getopt.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

#include <misc/rp1_pio_if.h>

#define DEFAULT_PIO_DEV		"/dev/pio0"
#define DEFAULT_SECONDS		5.0
#define DEFAULT_XFER_SIZE	(1024 * 1024)
#define NSEC_PER_SEC		1000000000ULL

enum bench_mode {
	MODE_PIO,
};

struct options {
	enum bench_mode mode;
	const char *pio_dev;
	unsigned int sm;
	double seconds;
	size_t xfer_size;
};

static uint64_t nsec_now(void)
{
	struct timespec ts;

	if (clock_gettime(CLOCK_MONOTONIC_RAW, &ts)) {
		perror("clock_gettime");
		exit(1);
	}

	return (uint64_t)ts.tv_sec * NSEC_PER_SEC + ts.tv_nsec;
}

static double nsec_to_sec(uint64_t nsec)
{
	return (double)nsec / (double)NSEC_PER_SEC;
}

static double mbps(uint64_t bytes, uint64_t nsec)
{
	return ((double)bytes / (1024.0 * 1024.0)) / nsec_to_sec(nsec);
}

static void fill_pattern32(uint32_t *buf, size_t words, uint32_t seed)
{
	size_t i;

	for (i = 0; i < words; i++)
		buf[i] = seed + i * 0x01010101U;
}

static void usage(const char *argv0)
{
	fprintf(stderr,
		"Usage: %s [options]\n"
		"\n"
		"  --mode pio              Legacy transport to benchmark (default: pio)\n"
		"  --pio-dev PATH          Legacy PIO device (default: /dev/pio0)\n"
		"  --sm N                  PIO state machine, 0..3 (default: 0)\n"
		"  --seconds S             Benchmark duration (default: 5)\n"
		"  --xfer-size BYTES       Legacy ioctl block size (default: 1MiB)\n"
		"  --help                  Show this help\n",
		argv0);
}

static int parse_mode(const char *s, enum bench_mode *mode)
{
	if (!strcmp(s, "pio")) {
		*mode = MODE_PIO;
		return 0;
	}
	return -1;
}

static size_t parse_size(const char *s)
{
	char *end;
	unsigned long long value;

	errno = 0;
	value = strtoull(s, &end, 0);
	if (errno || end == s)
		goto err;

	if (!strcasecmp(end, "k") || !strcasecmp(end, "kb"))
		value *= 1024ULL;
	else if (!strcasecmp(end, "m") || !strcasecmp(end, "mb"))
		value *= 1024ULL * 1024ULL;
	else if (*end)
		goto err;

	if (!value || value > SIZE_MAX)
		goto err;

	return (size_t)value;

err:
	fprintf(stderr, "invalid size: %s\n", s);
	exit(2);
}

static void parse_args(int argc, char **argv, struct options *opts)
{
	static const struct option long_opts[] = {
		{ "mode", required_argument, NULL, 'm' },
		{ "pio-dev", required_argument, NULL, 'p' },
		{ "sm", required_argument, NULL, 's' },
		{ "seconds", required_argument, NULL, 't' },
		{ "xfer-size", required_argument, NULL, 'x' },
		{ "help", no_argument, NULL, 'h' },
		{}
	};
	int c;

	while ((c = getopt_long(argc, argv, "", long_opts, NULL)) != -1) {
		switch (c) {
		case 'm':
			if (parse_mode(optarg, &opts->mode)) {
				fprintf(stderr, "invalid mode: %s\n", optarg);
				exit(2);
			}
			break;
		case 'p':
			opts->pio_dev = optarg;
			break;
		case 's':
			opts->sm = strtoul(optarg, NULL, 0);
			break;
		case 't':
			opts->seconds = strtod(optarg, NULL);
			break;
		case 'x':
			opts->xfer_size = parse_size(optarg);
			break;
		case 'h':
			usage(argv[0]);
			exit(0);
		default:
			usage(argv[0]);
			exit(2);
		}
	}

	if (opts->sm > 3 || opts->seconds <= 0.0) {
		usage(argv[0]);
		exit(2);
	}
}

static int bench_pio(const struct options *opts)
{
	struct rp1_pio_sm_config_xfer32_args cfg = {
		.sm = opts->sm,
		.dir = RP1_PIO_DIR_TO_SM,
		.buf_size = opts->xfer_size,
		.buf_count = 4,
	};
	struct rp1_pio_sm_xfer_data32_args xfer = {
		.sm = opts->sm,
		.dir = RP1_PIO_DIR_TO_SM,
		.data_bytes = opts->xfer_size,
	};
	uint64_t start, now, deadline, bytes = 0, calls = 0;
	void *buf;
	int fd;

	if (posix_memalign(&buf, 64, opts->xfer_size)) {
		perror("posix_memalign");
		return 1;
	}
	fill_pattern32(buf, opts->xfer_size / sizeof(uint32_t), 0x5a000000);
	xfer.data = buf;

	fd = open(opts->pio_dev, O_RDWR | O_CLOEXEC);
	if (fd < 0) {
		perror(opts->pio_dev);
		free(buf);
		return 1;
	}

	if (ioctl(fd, PIO_IOC_SM_CONFIG_XFER32, &cfg)) {
		perror("PIO_IOC_SM_CONFIG_XFER32");
		close(fd);
		free(buf);
		return 1;
	}

	start = nsec_now();
	deadline = start + (uint64_t)(opts->seconds * NSEC_PER_SEC);
	do {
		if (ioctl(fd, PIO_IOC_SM_XFER_DATA32, &xfer)) {
			perror("PIO_IOC_SM_XFER_DATA32");
			break;
		}

		bytes += opts->xfer_size;
		calls++;
		now = nsec_now();
	} while (now < deadline);

	now = nsec_now();
	printf("mode=pio sm=%u", opts->sm);
	printf(" bytes=%llu", (unsigned long long)bytes);
	printf(" calls=%llu", (unsigned long long)calls);
	printf(" seconds=%.6f", nsec_to_sec(now - start));
	printf(" mib_per_sec=%.3f", mbps(bytes, now - start));
	printf(" xfer_size=%zu\n", opts->xfer_size);

	close(fd);
	free(buf);

	return 0;
}

int main(int argc, char **argv)
{
	struct options opts = {
		.mode = MODE_PIO,
		.pio_dev = DEFAULT_PIO_DEV,
		.sm = 0,
		.seconds = DEFAULT_SECONDS,
		.xfer_size = DEFAULT_XFER_SIZE,
	};

	parse_args(argc, argv, &opts);

	return bench_pio(&opts);
}
