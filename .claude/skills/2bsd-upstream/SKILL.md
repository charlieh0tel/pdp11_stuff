---
name: 2bsd-upstream
description: Check ftp://ftp.2bsd.com/2.11BSD/, the official 2.11BSD patch and tape site, for patches and install tapes newer than the PATCHLEVEL in bsd/Makefile.  Use when asked about new 2.11BSD patches, patch levels or upstream updates.
---

# Check 2.11BSD upstream

The official site is `ftp://ftp.2bsd.com/2.11BSD/`, maintained by
Steven Schultz.  Each patch is a file named by its number (`499`,
`500`); older ones are also bundled as `<first>-<last>.tar.bz2`
(`448-459.tar.bz2`), so a patch missing from the list is in a bundle.
Use the listing's dates, not a mirror's commit dates.  A full install
tape is `PL<N>.tap.bz2`, with
`PL<N>readme.txt` and `PL<N>setup.pdf`.  Mirrors such as TUHS and
retro11.de can lag, so check this site.

1. Read the build's level:

   ```sh
   sed -n 's/^PATCHLEVEL := //p' bsd/Makefile
   ```

2. List the site:

   ```sh
   curl --silent --show-error --max-time 30 ftp://ftp.2bsd.com/2.11BSD/
   ```

3. For each numbered file above PATCHLEVEL, print its subject line and
   date.  Download only the header, since some patches are megabytes:

   ```sh
   curl --silent --max-time 60 --range 0-2047 \
     ftp://ftp.2bsd.com/2.11BSD/<N> | sed -n '1,3p'
   ```

   For a bundle covering patches above PATCHLEVEL, list its members
   and read their subjects the same way after extracting to a scratch
   directory.

4. For any `PL<N>.tap.bz2` with N above PATCHLEVEL, show its size and
   date and read `PL<N>readme.txt`.
   The build fetches tapes from the TUHS mirror, since GitHub runners
   cannot reach ftp.2bsd.com: say whether
   `https://www.tuhs.org/Archive/Distributions/UCB/2BSD/2.11BSD_patch<N>/PL<N>.tap.bz2`
   exists yet.

5. Report one table: patch, date, size, subject.  Then name the newest
   install tape and say whether the build could start from it instead
   of applying patches.  Change nothing; downloading a tape, or changing
   `PATCHLEVEL` or `TAPE_SHA256`, needs the user's go-ahead.
