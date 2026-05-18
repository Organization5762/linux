#!/bin/sh
#
# Convert an animated GIF into 256x64 RGB frames, then publish those frames
# through the queued rp1-hub75 DMA publisher.

set -eu

gif_path="${1:?usage: $0 GIF [seconds] [interval_ms] [sram_offset] [state32|rio32] [pwm_bits]}"
seconds="${2:-600}"
interval_ms="${3:-30}"
sram_offset="${4:-0xb800}"
stream_format="${5:-state32}"
pwm_bits="${RP1_HUB75_PWM_BITS:-${6:-6}}"
mode="${RP1_HUB75_GIF_MODE:-tile4}"
tmpdir="$(mktemp -d)"

cleanup()
{
	rm -rf "$tmpdir"
}

trap cleanup EXIT HUP INT TERM

if ! command -v ffmpeg >/dev/null 2>&1; then
	echo "ffmpeg is required to publish GIFs; install ffmpeg on this totem" >&2
	exit 1
fi

case "$mode" in
tile4)
	filter="scale=64:64:flags=lanczos,split=4[a][b][c][d];[a][b][c][d]hstack=inputs=4,format=rgb24"
	;;
fill256)
	filter="scale=256:64:flags=lanczos,format=rgb24"
	;;
noscale)
	filter="format=rgb24"
	;;
*)
	echo "unsupported RP1_HUB75_GIF_MODE=$mode; expected tile4, fill256, or noscale" >&2
	exit 2
	;;
esac

frames_path="$tmpdir/frames.rgb"
ffmpeg -v error -i "$gif_path" -vf "$filter" -f rawvideo -pix_fmt rgb24 "$frames_path"

env RP1_HUB75_PWM_BITS="$pwm_bits" \
	./rp1_hub75_publish_dma_frames \
	"$frames_path" "$seconds" "$interval_ms" "$sram_offset" "$stream_format"
