CC ?= gcc
CFLAGS ?= -O2 -Wall -Wextra
CPPFLAGS ?=
LDFLAGS ?=

PROGS := rp1_pio_pwm_sysfs_bench

.PHONY: all clean

all: $(PROGS)

rp1_pio_pwm_sysfs_bench: rp1_pio_pwm_sysfs_bench.c
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ $< $(LDFLAGS) -lm

clean:
	rm -f $(PROGS)
