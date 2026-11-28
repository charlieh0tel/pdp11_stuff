echo ''
echo "Welcome to 2.11BSD on `hostname`."
echo ''

umask 22

set path=(/usr/ucb /sbin /usr/sbin /bin /usr/bin /usr/bin /usr/new /usr/local /usr/games)

setenv EDITOR jove

if ( "$TERM" == xterm-256color ) setenv TERM vt102
setenv TERM `tset - -nQ`
stty dec -decctlq -tabs stop undef start undef

