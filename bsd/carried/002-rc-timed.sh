# PL500: /etc/rc's test for starting timed has a stray "]", so test(1)
# reports a syntax error and timed never starts, even with timed=YES in
# /etc/rc.conf.
# Upstream: reported to sms@2bsd.com, 2026-12-04, "PL500 /etc/rc: malformed
# test for timed".
bad='if \[ "${timed-NO}" = YES \] -a -f /usr/sbin/timed \]; then'
good='if [ "${timed-NO}" = YES -a -f /usr/sbin/timed ]; then'
if grep "$bad" /etc/rc > /dev/null
then
	:
else
	echo "/etc/rc's timed test changed: fixed upstream?  Remove this fix."
	exit 1
fi
sed "s#$bad#$good#" /etc/rc > /tmp/rc || exit 1
grep -c "$bad" /tmp/rc > /dev/null && exit 1
# cp keeps the owner and mode of /etc/rc.
cp /tmp/rc /etc/rc || exit 1
rm /tmp/rc
