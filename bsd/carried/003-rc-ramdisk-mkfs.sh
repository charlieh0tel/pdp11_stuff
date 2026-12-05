# /etc/rc makes a ram disk's file system with "mkfs /dev/ram ${RAMSIZE} 1 2",
# the positional form that mkfs dropped in mkfs.c 2.9 (1996); mkfs takes
# "-s size special", as newfs runs it.  Unused while RAMSIZE is 0, as
# distributed.
# Upstream: reported to sms@2bsd.com, 2026-12-04, "PL500 /etc/rc: ram disk
# mkfs uses the pre-1996 arguments".
bad='mkfs /dev/ram ${RAMSIZE} 1 2'
good='mkfs -s ${RAMSIZE} /dev/ram'
if grep "$bad" /etc/rc > /dev/null
then
	:
else
	echo "/etc/rc's ram disk mkfs changed: fixed upstream?  Remove this fix."
	exit 1
fi
sed "s#$bad#$good#" /etc/rc > /tmp/rc || exit 1
grep -c "$bad" /tmp/rc > /dev/null && exit 1
# cp keeps the owner and mode of /etc/rc.
cp /tmp/rc /etc/rc || exit 1
rm /tmp/rc
