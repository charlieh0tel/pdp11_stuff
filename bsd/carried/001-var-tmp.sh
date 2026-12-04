# PL500: tmpnam(3) makes names in P_tmpdir, "/var/tmp/" in stdio.h, but the
# distribution has no /var/tmp, so tmpnam returns NULL.  Links it to /usr/tmp,
# which tmpnam used before patch 499, and which is on /usr, not the small
# root.
# Upstream: reported to sms@2bsd.com, 2026-12-04, "PL500: tmpnam() returns
# NULL, as P_tmpdir /var/tmp is not on the tape".
if [ -d /var/tmp -o -h /var/tmp ]
then
	echo "/var/tmp exists: fixed upstream?  Remove this fix."
	exit 1
fi
ln -s /usr/tmp /var/tmp
