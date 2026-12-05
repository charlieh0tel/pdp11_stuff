# PL500: stdio.h's P_tmpdir is "/var/tmp/", but the distribution has no
# /var/tmp, so tmpnam(3) returns NULL and tempnam(3) falls back to /tmp.
# Sets P_tmpdir to "/usr/tmp/", which tmpnam used before patch 499, and
# rebuilds libc's only users of it, tmpnam.o and tempnam.o, as stdio's
# Makefile builds them.  No program on the tape calls either.
# Upstream: reported to sms@2bsd.com, 2026-12-04, "PL500: tmpnam() returns
# NULL, as P_tmpdir /var/tmp is not on the tape"; fixed the same way in the
# 501 master.
if grep 'P_tmpdir.*"/var/tmp/"' /usr/include/stdio.h > /dev/null
then
	:
else
	echo "stdio.h's P_tmpdir changed: fixed upstream?  Remove this fix."
	exit 1
fi
sed '/P_tmpdir/s#"/var/tmp/"#"/usr/tmp/"#' /usr/include/stdio.h > /tmp/stdio.h || exit 1
grep 'P_tmpdir.*"/usr/tmp/"' /tmp/stdio.h > /dev/null || exit 1
# cp keeps the owner and mode of stdio.h.
cp /tmp/stdio.h /usr/include/stdio.h || exit 1
rm /tmp/stdio.h

cd /usr/src/lib/libc/stdio || exit 1
make tmpnam.o tempnam.o || exit 1
ar r /lib/libc.a tmpnam.o tempnam.o || exit 1
ranlib /lib/libc.a || exit 1
cd profiled || exit 1
ar r /usr/lib/libc_p.a tmpnam.o tempnam.o || exit 1
ranlib /usr/lib/libc_p.a || exit 1
rm tmpnam.o tempnam.o ../tmpnam.o ../tempnam.o
