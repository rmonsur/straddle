# Runs in the machine that moves: stress-ng, a program of others that writes
# memory and reads back what it wrote. It ends by itself, and only then says
# whether all of it was right.
echo "boot $(cat /proc/sys/kernel/random/boot_id)"
until [ -e /tmp/go ]; do sleep 0.01; done
echo began
stress-ng --vm 4 --vm-bytes 4g --vm-keep --vm-populate --vm-method "$METHOD" --verify --timeout "$SECONDS_LONG" --metrics-brief --seed "$SEED" 2>&1
echo "exit $?"
echo "boot $(cat /proc/sys/kernel/random/boot_id)"
sleep infinity
