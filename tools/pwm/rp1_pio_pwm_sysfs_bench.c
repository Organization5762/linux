// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * Benchmark duty-cycle update throughput for the RP1 PIO PWM driver
 * through the standard PWM sysfs interface.
 *
 * Build on a Raspberry Pi 5:
 *   gcc -O2 -Wall -Wextra -o rp1_pio_pwm_sysfs_bench \
 *       tools/pwm/rp1_pio_pwm_sysfs_bench.c -lm
 *
 * Example:
 *   ./rp1_pio_pwm_sysfs_bench /sys/class/pwm/pwmchip0 10000000 2
 */

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <glob.h>
#include <limits.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define DEFAULT_PERIOD_NS 10000000UL
#define DEFAULT_DURATION_SEC 2.0

static double monotonic_seconds(void)
{
	struct timespec ts;

	if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) {
		perror("clock_gettime");
		exit(1);
	}

	return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}

static int write_text_file(const char *path, const char *value)
{
	int fd = open(path, O_WRONLY | O_CLOEXEC);
	ssize_t len = (ssize_t)strlen(value);

	if (fd < 0)
		return -errno;

	if (write(fd, value, len) != len) {
		int err = (errno != 0) ? -errno : -EIO;

		close(fd);
		return err;
	}

	close(fd);
	return 0;
}

static int open_rw_file(const char *path)
{
	int fd = open(path, O_WRONLY | O_CLOEXEC);

	if (fd < 0)
		return -errno;

	return fd;
}

static int write_fd_text(int fd, const char *value)
{
	ssize_t len = (ssize_t)strlen(value);

	if (lseek(fd, 0, SEEK_SET) < 0)
		return -errno;
	if (write(fd, value, len) != len)
		return (errno != 0) ? -errno : -EIO;

	return 0;
}

static int path_exists(const char *path)
{
	struct stat st;

	return stat(path, &st) == 0;
}

static char *path_join(const char *base, const char *leaf)
{
	size_t len = strlen(base) + strlen(leaf) + 2;
	char *path = malloc(len);

	if (!path)
		return NULL;

	snprintf(path, len, "%s/%s", base, leaf);
	return path;
}

static const char *find_default_chip(void)
{
	static char match[PATH_MAX];
	glob_t globbuf;
	size_t i;

	if (glob("/sys/class/pwm/pwmchip*", 0, NULL, &globbuf) != 0)
		return NULL;

	for (i = 0; i < globbuf.gl_pathc; i++) {
		char compat_path[PATH_MAX];
		FILE *fp;
		size_t nread;
		char buf[128];

		snprintf(compat_path, sizeof(compat_path), "%s/device/of_node/compatible",
			 globbuf.gl_pathv[i]);
		fp = fopen(compat_path, "r");
		if (!fp)
			continue;

		nread = fread(buf, 1, sizeof(buf) - 1, fp);
		fclose(fp);
		buf[nread] = '\0';
		if (strstr(buf, "raspberrypi,pwm-pio-rp1")) {
			snprintf(match, sizeof(match), "%s", globbuf.gl_pathv[i]);
			globfree(&globbuf);
			return match;
		}
	}

	globfree(&globbuf);
	return NULL;
}

static int export_pwm0(const char *chip_path)
{
	char *export_path;
	char *pwm0_path;
	int ret;
	int tries;

	export_path = path_join(chip_path, "export");
	pwm0_path = path_join(chip_path, "pwm0");
	if (!export_path || !pwm0_path) {
		free(export_path);
		free(pwm0_path);
		return -ENOMEM;
	}

	if (path_exists(pwm0_path)) {
		free(export_path);
		free(pwm0_path);
		return 0;
	}

	ret = write_text_file(export_path, "0");
	if (ret < 0 && ret != -EBUSY) {
		free(export_path);
		free(pwm0_path);
		return ret;
	}

	for (tries = 0; tries < 50; tries++) {
		if (path_exists(pwm0_path))
			break;
		usleep(20000);
	}

	free(export_path);
	if (!path_exists(pwm0_path)) {
		free(pwm0_path);
		return -ETIMEDOUT;
	}
	free(pwm0_path);
	return 0;
}

int main(int argc, char **argv)
{
	const char *chip_path = NULL;
	unsigned long period_ns = DEFAULT_PERIOD_NS;
	double duration_sec = DEFAULT_DURATION_SEC;
	char *pwm0_path = NULL;
	char *duty_path = NULL;
	char *period_path = NULL;
	char *enable_path = NULL;
	char duty_low[32];
	char duty_high[32];
	char period_text[32];
	unsigned long duty_low_ns;
	unsigned long duty_high_ns;
	int duty_fd;
	size_t updates = 0;
	double t0;
	double t1;
	double dt;
	int ret;

	if (argc > 1)
		chip_path = argv[1];
	else
		chip_path = find_default_chip();

	if (!chip_path) {
		fprintf(stderr, "No RP1 PIO PWM chip found\n");
		return 1;
	}

	if (argc > 2) {
		period_ns = strtoul(argv[2], NULL, 0);
		if (period_ns < 1000) {
			fprintf(stderr, "period_ns must be >= 1000\n");
			return 2;
		}
	}

	if (argc > 3) {
		duration_sec = atof(argv[3]);
		if (duration_sec <= 0) {
			fprintf(stderr, "duration_sec must be > 0\n");
			return 2;
		}
	}

	duty_low_ns = period_ns / 4;
	duty_high_ns = (period_ns * 3) / 4;

	pwm0_path = path_join(chip_path, "pwm0");
	if (!pwm0_path) {
		fprintf(stderr, "out of memory\n");
		ret = 1;
		goto out_free;
	}
	duty_path = path_join(pwm0_path, "duty_cycle");
	period_path = path_join(pwm0_path, "period");
	enable_path = path_join(pwm0_path, "enable");
	if (!duty_path || !period_path || !enable_path) {
		fprintf(stderr, "out of memory\n");
		ret = 1;
		goto out_free;
	}

	ret = export_pwm0(chip_path);
	if (ret < 0) {
		fprintf(stderr, "export pwm0 failed: %s\n", strerror(-ret));
		ret = 1;
		goto out_free;
	}

	ret = write_text_file(enable_path, "0");
	if (ret < 0 && ret != -EINVAL) {
		fprintf(stderr, "disable failed: %s\n", strerror(-ret));
		ret = 1;
		goto out_free;
	}

	snprintf(duty_low, sizeof(duty_low), "%lu", duty_low_ns);
	snprintf(duty_high, sizeof(duty_high), "%lu", duty_high_ns);
	snprintf(period_text, sizeof(period_text), "%lu", period_ns);

	/* Keep duty <= period while reconfiguring through sysfs. */
	ret = write_text_file(duty_path, "0");
	if (ret < 0) {
		fprintf(stderr, "duty reset failed: %s\n", strerror(-ret));
		ret = 1;
		goto out_free;
	}
	ret = write_text_file(period_path, duty_high);
	if (ret < 0) {
		fprintf(stderr, "period staging failed: %s\n", strerror(-ret));
		ret = 1;
		goto out_free;
	}
	ret = write_text_file(period_path, period_text);
	if (ret < 0) {
		fprintf(stderr, "period set failed: %s\n", strerror(-ret));
		ret = 1;
		goto out_free;
	}
	ret = write_text_file(duty_path, duty_low);
	if (ret < 0) {
		fprintf(stderr, "duty init failed: %s\n", strerror(-ret));
		ret = 1;
		goto out_free;
	}
	ret = write_text_file(enable_path, "1");
	if (ret < 0) {
		fprintf(stderr, "enable failed: %s\n", strerror(-ret));
		ret = 1;
		goto out_free;
	}

	duty_fd = open_rw_file(duty_path);
	if (duty_fd < 0) {
		fprintf(stderr, "open duty failed: %s\n", strerror(-duty_fd));
		ret = 1;
		goto out_free;
	}

	t0 = monotonic_seconds();
	do {
		ret = write_fd_text(duty_fd, (updates & 1) ? duty_low : duty_high);
		if (ret < 0) {
			fprintf(stderr, "duty write failed after %zu updates: %s\n",
				updates, strerror(-ret));
			close(duty_fd);
			ret = 1;
			goto out_free;
		}
		updates++;
		t1 = monotonic_seconds();
	} while ((t1 - t0) < duration_sec);

	close(duty_fd);
	(void)write_text_file(enable_path, "0");

	dt = t1 - t0;

	fprintf(stderr,
		"chip=%s period_ns=%lu duty_span=[%lu,%lu] updates=%zu seconds=%.3f rate=%.1f updates/s\n",
		chip_path, period_ns, duty_low_ns, duty_high_ns, updates, dt,
		(double)updates / dt);
	printf("{\"chip\":\"%s\",\"period_ns\":%lu,\"duty_low_ns\":%lu,"
	       "\"duty_high_ns\":%lu,\"updates\":%zu,\"seconds\":%.3f,"
	       "\"updates_per_sec\":%.3f}\n",
	       chip_path, period_ns, duty_low_ns, duty_high_ns, updates, dt,
	       (double)updates / dt);

	ret = 0;

out_free:
	free(enable_path);
	free(period_path);
	free(duty_path);
	free(pwm0_path);
	return ret;
}
