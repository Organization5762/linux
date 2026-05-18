/*
 * Host -> RP1 shared-SRAM write bandwidth benchmark.
 *
 * This is intentionally a transfer benchmark, not a pattern-generation
 * benchmark.  The source buffer is built once, then repeatedly published into
 * the selected SRAM window.
 */

#define _GNU_SOURCE

#include <errno.h>
#include <fcntl.h>
#include <getopt.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#define RP1_SRAM_HOST_BASE	0x1f00400000ULL
#define RP1_SRAM_MAP_SIZE	0x10000
#define DEFAULT_OFFSET		0xc000
#define DEFAULT_BYTES		8192
#define DEFAULT_SECONDS		2.0
#define SAFE_OFFSET_MIN		0xc000
#define SAFE_OFFSET_END		0xf000
#define NSEC_PER_SEC		1000000000ULL

enum bench_method {
	METHOD_WORD32,
	METHOD_MEMCPY,
};

struct options {
	unsigned int offset;
	unsigned int bytes;
	unsigned int passes;
	double seconds;
	enum bench_method method;
};

struct bench_result {
	uint64_t frames;
	double elapsed;
	double mib_s;
	double mb_s;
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

static const char *method_name(enum bench_method method)
{
	switch (method) {
	case METHOD_WORD32:
		return "word32";
	case METHOD_MEMCPY:
		return "memcpy";
	}

	return "unknown";
}

static enum bench_method parse_method(const char *s)
{
	if (!strcmp(s, "word32"))
		return METHOD_WORD32;
	if (!strcmp(s, "memcpy"))
		return METHOD_MEMCPY;

	fprintf(stderr, "unknown method: %s\n", s);
	exit(2);
}

static void usage(const char *argv0)
{
	fprintf(stderr,
		"Usage: %s [options] [offset bytes seconds]\n"
		"\n"
		"  --offset N       SRAM BAR offset (default: 0xc000)\n"
		"  --bytes N        Bytes per publish (default: 8192)\n"
		"  --seconds S      Benchmark duration (default: 2)\n"
		"  --passes N       Repeat passes and print a best/mean summary\n"
		"  --method M       word32|memcpy (default: word32)\n"
		"  --help           Show this help\n"
		"\n"
		"Positional arguments are retained for compatibility with the old\n"
		"rp1_sram_write_bench [offset] [bytes] [seconds] form.\n",
		argv0);
}

static void parse_args(int argc, char **argv, struct options *opts)
{
	static const struct option long_opts[] = {
		{ "offset", required_argument, NULL, 'o' },
		{ "bytes", required_argument, NULL, 'b' },
		{ "seconds", required_argument, NULL, 's' },
		{ "passes", required_argument, NULL, 'p' },
		{ "method", required_argument, NULL, 'm' },
		{ "help", no_argument, NULL, 'h' },
		{}
	};
	int c;

	while ((c = getopt_long(argc, argv, "", long_opts, NULL)) != -1) {
		switch (c) {
		case 'o':
			opts->offset = strtoul(optarg, NULL, 0);
			break;
		case 'b':
			opts->bytes = strtoul(optarg, NULL, 0);
			break;
		case 's':
			opts->seconds = strtod(optarg, NULL);
			break;
		case 'p':
			opts->passes = strtoul(optarg, NULL, 0);
			break;
		case 'm':
			opts->method = parse_method(optarg);
			break;
		case 'h':
			usage(argv[0]);
			exit(0);
		default:
			usage(argv[0]);
			exit(2);
		}
	}

	if (optind < argc)
		opts->offset = strtoul(argv[optind++], NULL, 0);
	if (optind < argc)
		opts->bytes = strtoul(argv[optind++], NULL, 0);
	if (optind < argc)
		opts->seconds = strtod(argv[optind++], NULL);
	if (optind < argc) {
		usage(argv[0]);
		exit(2);
	}
}

static void publish_word32(volatile uint32_t *dst, const uint32_t *src,
			   unsigned int words, uint64_t seq)
{
	for (unsigned int i = 0; i < words; i++)
		dst[i] = src[i] + (uint32_t)seq;
}

static void publish_memcpy(volatile void *dst, const void *src,
			   unsigned int bytes)
{
	memcpy((void *)dst, src, bytes);
}

static struct bench_result run_pass(volatile uint8_t *dst, const uint32_t *src,
				    const struct options *opts)
{
	uint64_t start, now, deadline;
	uint64_t frames = 0;
	unsigned int words = opts->bytes / sizeof(uint32_t);
	struct bench_result result;

	start = nsec_now();
	deadline = start + (uint64_t)(opts->seconds * NSEC_PER_SEC);
	do {
		switch (opts->method) {
		case METHOD_WORD32:
			publish_word32((volatile uint32_t *)dst, src, words,
				       frames);
			break;
		case METHOD_MEMCPY:
			publish_memcpy(dst, src, opts->bytes);
			break;
		}
		__sync_synchronize();
		frames++;
		now = nsec_now();
	} while (now < deadline);

	result.frames = frames;
	result.elapsed = nsec_to_sec(now - start);
	result.mib_s = ((double)frames * opts->bytes / (1024.0 * 1024.0)) /
		       result.elapsed;
	result.mb_s = ((double)frames * opts->bytes / 1000000.0) /
		      result.elapsed;

	return result;
}

int main(int argc, char **argv)
{
	struct options opts = {
		.offset = DEFAULT_OFFSET,
		.bytes = DEFAULT_BYTES,
		.passes = 1,
		.seconds = DEFAULT_SECONDS,
		.method = METHOD_WORD32,
	};
	volatile uint8_t *dst;
	uint32_t *src;
	unsigned int words;
	double best_mib_s = 0.0;
	double best_mb_s = 0.0;
	double total_mib_s = 0.0;
	double total_mb_s = 0.0;
	void *map;
	int fd;

	parse_args(argc, argv, &opts);

	if (opts.bytes % sizeof(uint32_t) ||
	    opts.offset + opts.bytes > RP1_SRAM_MAP_SIZE ||
	    opts.seconds <= 0.0 || !opts.passes) {
		fprintf(stderr,
			"invalid args: offset=0x%x bytes=%u seconds=%.3f passes=%u\n",
			opts.offset, opts.bytes, opts.seconds, opts.passes);
		fprintf(stderr,
			"offset+bytes must fit inside the 64 KiB RP1 SRAM BAR and bytes must be 32-bit aligned\n");
		return 2;
	}
	if ((opts.offset < SAFE_OFFSET_MIN ||
	     opts.offset + opts.bytes > SAFE_OFFSET_END) &&
	    !getenv("RP1_HUB75_ALLOW_UNSAFE_SRAM_BENCH")) {
		fprintf(stderr,
			"refusing SRAM write outside prototype-safe 0x%x..0x%x window: offset=0x%x bytes=%u\n",
			SAFE_OFFSET_MIN, SAFE_OFFSET_END, opts.offset,
			opts.bytes);
		fprintf(stderr,
			"set RP1_HUB75_ALLOW_UNSAFE_SRAM_BENCH=1 to override on an owned manually power-cycled test boot\n");
		return 2;
	}

	words = opts.bytes / sizeof(uint32_t);
	if (posix_memalign((void **)&src, 64, opts.bytes)) {
		src = NULL;
		errno = ENOMEM;
		perror("posix_memalign");
		return 1;
	}
	for (unsigned int i = 0; i < words; i++)
		src[i] = 0xa5000000U | i;

	fd = open("/dev/mem", O_RDWR | O_SYNC);
	if (fd < 0) {
		perror("/dev/mem");
		free(src);
		return 1;
	}

	map = mmap(NULL, RP1_SRAM_MAP_SIZE, PROT_READ | PROT_WRITE, MAP_SHARED,
		   fd, RP1_SRAM_HOST_BASE);
	close(fd);
	if (map == MAP_FAILED) {
		perror("mmap");
		free(src);
		return 1;
	}

	dst = (volatile uint8_t *)map + opts.offset;
	for (unsigned int pass = 0; pass < opts.passes; pass++) {
		struct bench_result result = run_pass(dst, src, &opts);

		if (result.mib_s > best_mib_s) {
			best_mib_s = result.mib_s;
			best_mb_s = result.mb_s;
		}
		total_mib_s += result.mib_s;
		total_mb_s += result.mb_s;

		printf("mode=sram-write method=%s pass=%u/%u offset=0x%x bytes=%u frames=%llu seconds=%.6f fps=%.3f MiB_s=%.3f MB_s=%.3f\n",
		       method_name(opts.method), pass + 1, opts.passes,
		       opts.offset, opts.bytes, (unsigned long long)result.frames,
		       result.elapsed, (double)result.frames / result.elapsed,
		       result.mib_s, result.mb_s);
	}

	munmap(map, RP1_SRAM_MAP_SIZE);
	free(src);

	if (opts.passes > 1)
		printf("mode=sram-write-summary method=%s offset=0x%x bytes=%u passes=%u best_MiB_s=%.3f best_MB_s=%.3f mean_MiB_s=%.3f mean_MB_s=%.3f\n",
		       method_name(opts.method), opts.offset, opts.bytes,
		       opts.passes, best_mib_s, best_mb_s,
		       total_mib_s / opts.passes, total_mb_s / opts.passes);

	return 0;
}
