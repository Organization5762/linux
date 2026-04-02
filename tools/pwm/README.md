# RP1 PIO PWM Benchmark

Build the PWM benchmark on the Pi 5 with:

```sh
make -C tools/pwm
```

Then either run the raw benchmark directly:

```sh
sudo tools/pwm/rp1_pio_pwm_sysfs_bench /sys/class/pwm/pwmchip0 10000000 1.0
```

or use the comparison runner in [tools/pio/README.md](/Users/lampe/code/linux/tools/pio/README.md):

```sh
python3 tools/pio/rp1_benchmark_suite.py pwm --gpio 4
```
