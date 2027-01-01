# Shared rules for the EPROM image directories.  Include it with
#   include ../romtools/rom.mk
# then add each interleaved image with
#   $(eval $(call rom_interleave,IMAGE,LOW,HIGH))

ROMTOOLS:=$(patsubst %/,%,$(dir $(lastword $(MAKEFILE_LIST))))
COMBINE:=$(ROMTOOLS)/combine
CHECKSUM:=$(ROMTOOLS)/checksum
BIN2ABS:=$(ROMTOOLS)/bin2abs
CFLAGS:=-Wall -Werror

# Built files that clean removes; each Makefile adds its own.
ROM_OUTPUTS:=

# Dumps named *_cs<hex>.bin, where <hex> is the checksum on the label.
ROM_LABELED:=$(wildcard *_cs[0-9a-f][0-9a-f][0-9a-f][0-9a-f].bin)

# $(call rom_interleave,IMAGE,LOW,HIGH): interleave the byte-wide LOW
# and HIGH dumps into the little-endian 16-bit IMAGE.
define rom_interleave
$(1): $(COMBINE) $(2) $(3)
	$(COMBINE) $(2) $(3) > $$@
ROM_OUTPUTS+=$(1)
endef

$(COMBINE) $(CHECKSUM) $(BIN2ABS): %: %.c
	$(LINK.c) $< -o $@

check: $(ROM_LABELED:%=check-%)

$(ROM_LABELED:%=check-%): check-%: % $(CHECKSUM)
	test "$$($(CHECKSUM) $<)" = $(patsubst %.bin,%,$(lastword $(subst _cs, ,$<)))

clean:
	rm -f $(ROM_OUTPUTS)

.PHONY: all check clean $(ROM_LABELED:%=check-%)

.DELETE_ON_ERROR:
