CC ?= gcc
CFLAGS ?= -O2 -Wall -Wextra
CPPFLAGS ?=
LDFLAGS ?=

PIO_CFLAGS :=
PIO_LDLIBS := -lpio -lm
PKG_CONFIG_OK := $(shell command -v pkg-config >/dev/null 2>&1 && pkg-config --silence-errors --exists libpio && echo y)

ifneq ($(PKG_CONFIG_OK),)
PIO_CFLAGS += $(shell pkg-config --cflags libpio)
PIO_LDLIBS := $(shell pkg-config --libs libpio) -lm
endif

ifneq ($(findstring -I/usr/include/piolib,$(PIO_CFLAGS)),-I/usr/include/piolib)
PIO_CFLAGS += -I/usr/include/piolib
endif

PROGS := rp1_pio_dma_bench rp1_pio_dma_sweep rp1_pio_mailbox_bench rp1_pio_mailbox_ping rp1_pio_xfer_batch_bench rp1_pio_stream_write_bench

.PHONY: all clean

all: $(PROGS)

rp1_pio_dma_bench: rp1_pio_dma_bench.c
	$(CC) $(CPPFLAGS) $(CFLAGS) $(PIO_CFLAGS) -o $@ $< $(LDFLAGS) $(PIO_LDLIBS)

rp1_pio_dma_sweep: rp1_pio_dma_sweep.c
	$(CC) $(CPPFLAGS) $(CFLAGS) $(PIO_CFLAGS) -o $@ $< $(LDFLAGS) $(PIO_LDLIBS)

rp1_pio_mailbox_bench: rp1_pio_mailbox_bench.c
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ $< $(LDFLAGS)

rp1_pio_mailbox_ping: rp1_pio_mailbox_ping.c
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ $< $(LDFLAGS)

rp1_pio_xfer_batch_bench: rp1_pio_xfer_batch_bench.c
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ $< $(LDFLAGS) -lm

rp1_pio_stream_write_bench: rp1_pio_stream_write_bench.c
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ $< $(LDFLAGS) -lm

clean:
	rm -f $(PROGS)
