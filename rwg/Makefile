# Socket pairs, in address order.
PAIRS:=0 1 2 3 4

all: rwg_le16.bin

include ../romtools/rom.mk

rwg_le16.bin: $(PAIRS:%=%_le16.bin)
	cat $^ > $@

$(foreach n,$(PAIRS),$(eval $(call rom_interleave,$(n)_le16.bin,$(n)l.bin,$(n)h.bin)))

ROM_OUTPUTS+=rwg_le16.bin
