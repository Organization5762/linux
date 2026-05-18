# rp1-hub75 out-of-tree module bundle

This directory is a small remote-build wrapper for the custom `rp1-hub75`
misc-device driver while the driver is not yet installed in the running
`totem1` kernel.

Expected remote use on the Pi:

```sh
cd /tmp/rp1-hub75-module
make
sudo install -m 0644 rp1-hub75.ko /lib/modules/$(uname -r)/extra/rp1-hub75.ko
sudo depmod -a
sudo modprobe rp1-hub75
ls -l /dev/rp1-hub75
```

The build requires matching kernel headers at `/lib/modules/$(uname -r)/build`.
