/*
 * RP1 HUB75 frame packing benchmark.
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
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#include <misc/rp1_hub75_if.h>

#define DEFAULT_DEV	"/dev/" RP1H_DEVICE_NAME
#define DEFAULT_COLS	64
#define DEFAULT_ROWS	64
#define DEFAULT_PWM_BITS 11
#define DEFAULT_SECONDS	3.0
#define NSEC_PER_SEC	1000000000ULL

struct options {
	const char *dev;
	unsigned int cols;
	unsigned int rows;
	unsigned int pwm_bits;
	int pwm_bits_set;
	unsigned int stream_format;
	unsigned int panels;
	double seconds;
	unsigned int queue_mode;
	unsigned int external_vsync;
	unsigned int replace_pending;
	int force;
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

static double mib_per_sec(uint64_t bytes, uint64_t nsec)
{
	return ((double)bytes / (1024.0 * 1024.0)) / nsec_to_sec(nsec);
}

static void usage(const char *argv0)
{
	fprintf(stderr,
		"Usage: %s [options]\n"
		"\n"
		"  --dev PATH          Device path (default: /dev/" RP1H_DEVICE_NAME ")\n"
		"  --cols N            Matrix columns (default: 64)\n"
		"  --rows N            Matrix rows (default: 64)\n"
		"  --pwm-bits N        PWM bitplanes, 1..11 (default: 11, rgb333: 3)\n"
		"  --stream rio32|state32|rgb6|rgb6byte|rgb333 Select packed stream\n"
		"  --panels N          Parallel independent panels for rgb6 (default: 1)\n"
		"  --seconds S         Benchmark duration (default: 3)\n"
		"  --queue             Use RP1H_QUEUE_FRAME with slot_count=2\n"
		"  --external-vsync    In queue mode, do not self-issue RP1H_SIGNAL_VSYNC\n"
		"  --replace-pending   In queue mode, allow overwriting the pending slot\n"
		"  --force             Allow without RP1_HUB75=1\n"
		"  --help              Show this help\n",
		argv0);
}

static int parse_stream_format(const char *s)
{
	if (!strcmp(s, "rio32"))
		return RP1H_STREAM_RIO32;
	if (!strcmp(s, "state32"))
		return RP1H_STREAM_STATE32;
	if (!strcmp(s, "rgb6"))
		return RP1H_STREAM_RGB6_PACKED;
	if (!strcmp(s, "rgb6byte"))
		return RP1H_STREAM_RGB6_BYTE;
	if (!strcmp(s, "rgb333"))
		return RP1H_STREAM_RGB333_WORD;
	return -1;
}

static const char *stream_name(unsigned int stream_format)
{
	switch (stream_format) {
	case RP1H_STREAM_RIO32:
		return "rio32";
	case RP1H_STREAM_STATE32:
		return "state32";
	case RP1H_STREAM_RGB6_PACKED:
		return "rgb6";
	case RP1H_STREAM_RGB6_BYTE:
		return "rgb6byte";
	case RP1H_STREAM_RGB333_WORD:
		return "rgb333";
	default:
		return "unknown";
	}
}

static void parse_args(int argc, char **argv, struct options *opts)
{
	static const struct option long_opts[] = {
		{ "dev", required_argument, NULL, 'd' },
		{ "cols", required_argument, NULL, 'c' },
		{ "rows", required_argument, NULL, 'r' },
		{ "pwm-bits", required_argument, NULL, 'p' },
		{ "stream", required_argument, NULL, 't' },
		{ "panels", required_argument, NULL, 'n' },
		{ "seconds", required_argument, NULL, 's' },
		{ "queue", no_argument, NULL, 'q' },
		{ "external-vsync", no_argument, NULL, 'v' },
		{ "replace-pending", no_argument, NULL, 'R' },
		{ "force", no_argument, NULL, 'f' },
		{ "help", no_argument, NULL, 'h' },
		{}
	};
	int c;

	while ((c = getopt_long(argc, argv, "", long_opts, NULL)) != -1) {
		switch (c) {
		case 'd':
			opts->dev = optarg;
			break;
		case 'c':
			opts->cols = strtoul(optarg, NULL, 0);
			break;
		case 'r':
			opts->rows = strtoul(optarg, NULL, 0);
			break;
		case 'p':
			opts->pwm_bits = strtoul(optarg, NULL, 0);
			opts->pwm_bits_set = 1;
			break;
		case 't':
		{
			int fmt = parse_stream_format(optarg);

			if (fmt < 0) {
				fprintf(stderr, "unknown stream format: %s\n",
					optarg);
				exit(2);
			}
			opts->stream_format = fmt;
			break;
		}
		case 'n':
			opts->panels = strtoul(optarg, NULL, 0);
			break;
		case 's':
			opts->seconds = strtod(optarg, NULL);
			break;
		case 'q':
			opts->queue_mode = 1;
			break;
		case 'v':
			opts->external_vsync = 1;
			break;
		case 'R':
			opts->replace_pending = 1;
			break;
		case 'f':
			opts->force = 1;
			break;
		case 'h':
			usage(argv[0]);
			exit(0);
		default:
			usage(argv[0]);
			exit(2);
		}
	}
}

static void fill_frame(uint8_t *frame, unsigned int cols, unsigned int rows,
		       unsigned int seq)
{
	unsigned int x, y;

	for (y = 0; y < rows; y++) {
		for (x = 0; x < cols; x++) {
			uint8_t *p = frame + (y * cols + x) * 3;

			p[0] = (x * 4 + seq) & 0xff;
			p[1] = (y * 4 + seq * 3) & 0xff;
			p[2] = ((x ^ y) * 4 + seq * 7) & 0xff;
		}
	}
}

int main(int argc, char **argv)
{
	struct options opts = {
		.dev = DEFAULT_DEV,
		.cols = DEFAULT_COLS,
		.rows = DEFAULT_ROWS,
		.pwm_bits = DEFAULT_PWM_BITS,
		.seconds = DEFAULT_SECONDS,
		.stream_format = RP1H_STREAM_RIO32,
		.panels = 1,
	};
	struct rp1h_config cfg = {
		.size = sizeof(cfg),
		.mapping = RP1H_MAPPING_ADAFRUIT_HAT_PWM,
		.format = RP1H_FORMAT_RGB888,
		.flags = RP1H_F_E_LINE_PRESENT,
	};
	struct rp1h_pack_frame pack = { .size = sizeof(pack) };
	struct rp1h_queue_frame queue = { .size = sizeof(queue) };
	struct rp1h_vsync vsync = { .size = sizeof(vsync) };
	struct rp1h_stats stats = { .size = sizeof(stats) };
	struct rp1h_present_stats present_stats = { .size = sizeof(present_stats) };
	struct rp1h_worker_control worker_ctl = {
		.size = sizeof(worker_ctl),
		.flags = RP1H_WORKER_F_EXTERNAL_VSYNC,
	};
	struct rp1h_worker_status worker_status = { .size = sizeof(worker_status) };
	struct rp1h_mmap_header *hdr;
	uint64_t start, now, deadline;
	uint64_t frames = 0;
	uint8_t *frame;
	void *map;
	int fd;

	parse_args(argc, argv, &opts);
	if (!opts.pwm_bits_set && opts.stream_format == RP1H_STREAM_RGB333_WORD)
		opts.pwm_bits = 3;

	if (!opts.queue_mode && (opts.external_vsync || opts.replace_pending)) {
		fprintf(stderr,
			"--external-vsync and --replace-pending require --queue\n");
		return 2;
	}

	if (!opts.force && !getenv("RP1_HUB75")) {
		fprintf(stderr,
			"rp1_hub75_pack requires RP1_HUB75=1 or --force\n");
		return 2;
	}

	cfg.cols = opts.cols;
	cfg.rows = opts.rows;
	cfg.pwm_bits = opts.pwm_bits;
	cfg.stream_format = opts.stream_format;
	cfg.panel_count = opts.panels;
	cfg.lane_count = opts.panels;
	cfg.chain_length = 1;
	cfg.slot_count = opts.queue_mode ? 2 : 0;
	if (cfg.rows < 64)
		cfg.flags = 0;

	fd = open(opts.dev, O_RDWR | O_CLOEXEC);
	if (fd < 0) {
		perror(opts.dev);
		return 1;
	}

	if (ioctl(fd, RP1H_CONFIG, &cfg)) {
		perror("RP1H_CONFIG");
		close(fd);
		return 1;
	}
	if (opts.queue_mode && ioctl(fd, RP1H_START_WORKER, &worker_ctl)) {
		perror("RP1H_START_WORKER");
		close(fd);
		return 1;
	}

	frame = malloc(cfg.frame_bytes);
	if (!frame) {
		perror("malloc");
		close(fd);
		return 1;
	}

	map = mmap(NULL, cfg.mmap_size, PROT_READ, MAP_SHARED, fd, 0);
	if (map == MAP_FAILED) {
		perror("mmap");
		free(frame);
		close(fd);
		return 1;
	}
	hdr = map;

	pack.length = cfg.frame_bytes;
	pack.data = (uintptr_t)frame;
	queue.length = cfg.frame_bytes;
	queue.data = (uintptr_t)frame;
	if (opts.replace_pending)
		queue.flags |= RP1H_QUEUE_F_REPLACE_PENDING;

	start = nsec_now();
	deadline = start + (uint64_t)(opts.seconds * NSEC_PER_SEC);
	do {
		fill_frame(frame, cfg.cols, cfg.rows, frames);
		if (opts.queue_mode) {
			if (ioctl(fd, RP1H_QUEUE_FRAME, &queue)) {
				perror("RP1H_QUEUE_FRAME");
				break;
			}
			if (!opts.external_vsync &&
			    ioctl(fd, RP1H_SIGNAL_VSYNC, &vsync)) {
				perror("RP1H_SIGNAL_VSYNC");
				break;
			}
		} else {
			if (ioctl(fd, RP1H_PACK_FRAME, &pack)) {
				perror("RP1H_PACK_FRAME");
				break;
			}
		}
		frames++;
		now = nsec_now();
	} while (now < deadline);
	now = nsec_now();

	if (ioctl(fd, RP1H_GET_STATS, &stats))
		memset(&stats, 0, sizeof(stats));
	if (opts.queue_mode && ioctl(fd, RP1H_GET_PRESENT_STATS, &present_stats))
		memset(&present_stats, 0, sizeof(present_stats));
	if (opts.queue_mode && ioctl(fd, RP1H_GET_WORKER_STATUS, &worker_status))
		memset(&worker_status, 0, sizeof(worker_status));

	printf("mode=hub75-pack path=%s stream=%s cols=%u rows=%u pwm_bits=%u",
	       opts.queue_mode ? "queue" : "pack",
	       stream_name(cfg.stream_format), cfg.cols, cfg.rows,
	       cfg.pwm_bits);
	printf(" panels=%u lanes=%u chains=%u addr_lines=%u",
	       cfg.panel_count, cfg.lane_count, cfg.chain_length,
	       cfg.addr_line_count);
	printf(" frames=%llu seconds=%.6f fps=%.3f",
	       (unsigned long long)frames, nsec_to_sec(now - start),
	       (double)frames / nsec_to_sec(now - start));
	printf(" input_mib_per_sec=%.3f",
	       mib_per_sec(frames * (uint64_t)cfg.frame_bytes, now - start));
	printf(" words_per_frame=%u mmap_size=%u words_offset=%u",
	       cfg.words_per_frame, cfg.mmap_size, cfg.words_offset);
	printf(" words_per_row_plane=%u bytes_per_row_plane=%u",
	       cfg.words_per_row_plane, cfg.bytes_per_row_plane);
	printf(" words_per_row_plane_aligned=%u bytes_per_row_plane_aligned=%u",
	       cfg.words_per_row_plane_aligned,
	       cfg.bytes_per_row_plane_aligned);
	printf(" bits_per_pixel=%u stream_mib_per_sec=%.3f",
	       cfg.bits_per_pixel,
	       mib_per_sec(frames * (uint64_t)cfg.words_per_frame * sizeof(uint32_t),
			   now - start));
	if (opts.queue_mode) {
		printf(" slot_count=%u slot_stride_bytes=%u",
		       cfg.slot_count, cfg.slot_stride_bytes);
		printf(" producer_head=%u consumer_tail=%u",
		       hdr->producer_head, hdr->consumer_tail);
		printf(" queued=%u presented=%u dropped=%u vsyncs=%u",
		       present_stats.frames_queued,
		       present_stats.frames_presented,
		       present_stats.frames_dropped,
		       present_stats.vsync_count);
		printf(" displayed_slot=%u pending_slot=%u",
		       present_stats.displayed_slot,
		       present_stats.pending_slot);
		printf(" worker_state=%u worker_seq=%u worker_vsyncs=%u worker_last_vsync_ns=%llu",
		       worker_status.state, worker_status.worker_seq,
		       worker_status.vsync_count,
		       (unsigned long long)worker_status.last_vsync_ns);
	}
	printf(" header_magic=0x%08x frame_seq=%u stats_frames=%u\n",
	       hdr->magic, hdr->frame_seq, stats.frames_packed);

	munmap(map, cfg.mmap_size);
	free(frame);
	close(fd);

	return 0;
}
