#!/bin/sh
# A/B video benchmark: same procedure on any kernel. Usage: ab.sh <runs>
US=/userdata/rackside-test/ustreamer; DUMP=/userdata/rackside-test/ustreamer-dump; SOCK=/tmp/ab.sock
state() { curl -s --unix-socket $SOCK http://x/state 2>/dev/null; }
echo "kernel $(uname -r)"
for r in $(seq 1 ${1:-3}); do
	sleep ${IDLE:-8}  # idle between sessions
	# kvmd pre_start_cmd: wake the splitter, then wait for the source to come back
	kill -USR1 $(cat /var/run/lt86102sxe_setup.pid); w=0
	until v4l2-ctl -d /dev/v4l-subdev5 --get-subdev-fmt 0 2>/dev/null | grep -q "Width/Height *: [1-9]" || [ $w -ge 30 ]; do sleep 1; w=$((w+1)); done
	t0=$(cut -d" " -f1 /proc/uptime)
	$US --device=/dev/video0 --format=NV12 --dv-timings --subdev=/dev/v4l-subdev5 --persistent --unix=$SOCK --unix-rm \
		--no-log-colors --h264-sink=ab::h264 --h264-sink-rm --h264-bitrate=20000 --h264-gop=60 --h264-m2m-device=mpp </dev/null >/tmp/ab-us.log 2>&1 &
	P=$!
	first=""; i=0
	while [ $i -lt 150 ]; do
		state | grep -q '"online": *true' && { first=$(awk -v a=$t0 '{printf "%.2f", $1-a}' /proc/uptime); break; }
		sleep 0.1; i=$((i+1))
	done
	$DUMP --sink=ab::h264 --output=/dev/null </dev/null >/dev/null 2>&1 & D=$!
	sleep 3
	c0=$(awk '{print $14+$15}' /proc/$P/stat); n=0; sum=0
	for s in 1 2 3 4 5 6 7 8 9 10; do
		f=$(state | python3 -c 'import json,sys; print(json.load(sys.stdin)["result"]["source"]["captured_fps"])' 2>/dev/null || echo 0)
		sum=$((sum+f)); n=$((n+1)); sleep 1
	done
	c1=$(awk '{print $14+$15}' /proc/$P/stat)
	res=$(state | python3 -c 'import json,sys; r=json.load(sys.stdin)["result"]["source"]["resolution"]; print("%sx%s" % (r["width"], r["height"]))' 2>/dev/null)
	kill $D $P; wait $P 2>/dev/null
	kill -USR2 $(cat /var/run/lt86102sxe_setup.pid)  # kvmd post_stop_cmd
	echo "rodada $r: $res primeiro_quadro=${first:-nunca}s timeouts=$(grep -c 'select() timeout' /tmp/ab-us.log) fps_medio=$(awk -v s=$sum -v n=$n 'BEGIN{printf "%.1f", s/n}') cpu_ustreamer=$(awk -v a=$c0 -v b=$c1 'BEGIN{printf "%.0f%%", (b-a)/13}')"
done
