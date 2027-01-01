LOAD_ADDRESS:=0100000
START_ADDRESS:=0143000

all: mdrsys.abs

include ../romtools/rom.mk

mdrsys.abs: mdrsys_le16.bin $(BIN2ABS)
	$(BIN2ABS) $(LOAD_ADDRESS) $(START_ADDRESS) mdrsys_le16.bin > $@

mdrsys_le16.bin: r4_19_apr_83_le16.bin r5_19_apr_83_le16.bin r6_19_apr_83_le16.bin
	cat $^ > $@

$(eval $(call rom_interleave,r4_19_apr_83_le16.bin,r4l_19_apr_83_cs3103.bin,r4h_19_apr_83_cs89e5.bin))
$(eval $(call rom_interleave,r5_19_apr_83_le16.bin,r5l_19_apr_83_cs959c.bin,r5h_19_apr_83_cse327.bin))
$(eval $(call rom_interleave,r6_19_apr_83_le16.bin,r6l_19_apr_83_cs8009.bin,r6h_19_apr_83_cs71a1.bin))

ROM_OUTPUTS+=mdrsys_le16.bin mdrsys.abs
