LOW:=260032-106_u4l_csfbe2.bin
HIGH:=260032-006_u3h_csf6d5.bin

all: falcon_ise_le16.bin

falcon_ise_le16.bin: combine $(LOW) $(HIGH)
	./combine $(LOW) $(HIGH) > $@

check: checksum $(LOW) $(HIGH)
	test "$$(./checksum $(LOW))" = fbe2
	test "$$(./checksum $(HIGH))" = f6d5

combine: ../mdrsys/combine.c
	cc -o $@ $^

checksum: ../mdrsys/checksum.c
	cc -o $@ $^

clean:
	rm -f falcon_ise_le16.bin combine checksum

.PHONY: all check clean

.DELETE_ON_ERROR:
