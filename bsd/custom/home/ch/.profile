umask 22
PATH=/sbin:/usr/sbin:/bin:/usr/bin:/usr/ucb:/usr/new:/usr/local:/usr/games
export PATH
EDITOR=jove
export EDITOR
if [ $TERM = xterm-256color ]; then TERM=vt102; fi
export TERM; TERM=`tset - -nQ`
stty dec -tabs; stty stop undef
PS1="[`hostname`] $ "
