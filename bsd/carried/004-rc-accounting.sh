# PL500: /etc/rc always starts process accounting; unlike the daemons,
# it has no /etc/rc.conf switch.  This adds one, accounting=, which is
# YES unless set, as before.
# Upstream: not reported.
bad='^accton /usr/adm/acct;'
if [ `grep -c "$bad" /etc/rc` = 1 ]
then
	:
else
	echo "/etc/rc's accton line changed: fixed upstream?  Remove this fix."
	exit 1
fi
sed "s#$bad\(.*\)\$#if [ \"\${accounting-YES}\" = YES ]; then accton /usr/adm/acct;\1; fi#" /etc/rc > /tmp/rc || exit 1
grep -c "$bad" /tmp/rc > /dev/null && exit 1
grep '^if \[ "${accounting-YES}" = YES \]; then accton /usr/adm/acct;.*; fi$' /tmp/rc > /dev/null || exit 1
# cp keeps the owner and mode of /etc/rc.
cp /tmp/rc /etc/rc || exit 1
rm /tmp/rc
