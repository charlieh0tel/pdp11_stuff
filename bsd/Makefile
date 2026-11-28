# Builds a customized 2.11BSD disk image.  Each build step produces its own
# stage image from the previous one, so a change reruns only what it affects.

PATCHLEVEL := 457
TAPE_SHA256 := dcfb4d30228e441215d8845b2d372695f295445da8141bde308c6f425e6e19ea
DIST := 2.11BSD_patch$(PATCHLEVEL)
TAPE := $(DIST).tape0
MACHINES := pdp1153 pdp1183
machine_disk = $(DIST)-$(1).ra92
MACHINE_DISKS := $(foreach machine,$(MACHINES),$(call machine_disk,$(machine)))
RUN_MACHINES := $(addprefix run-,$(MACHINES))
RUN_LAN_MACHINES := $(addprefix run-lan-,$(MACHINES))
DEFAULT_DISK := $(DIST)-default.ra92
SMOKE_DISK := $(DIST)-smoke.ra92
SYSROOT := $(DIST)-sysroot.tar.xz
SYSROOT_SUMS := $(DIST)-sysroot.sha256
SYSROOT_DISK := $(DIST)-sysroot.ra92

# The simulator must support NAT networking, such as Open SIMH's.
NAT_SIMULATOR ?= pdp11
NAT_PORT ?= 2323

stage = $(DIST).stage$(1).ra92

BUILD_SOURCES := simh.ini bsdbuild/__main__.py bsdbuild/config.py \
	bsdbuild/console.py
BASE_SOURCES := $(BUILD_SOURCES) bsdbuild/steps.py
DEFAULT_FILES := $(addprefix defaults/,DEFAULT DEFAULT.Makefile MAKEDEV.local \
	hosts netstart)
SITE_FILES := $(addprefix custom/,MURGATROID MURGATROID.Makefile dtab rc \
	rc.local hosts hosts.allow networks netstart ntp.conf resolv.conf \
	sendmail.cf ttys)

.PHONY: all default sysroot $(MACHINES) $(RUN_MACHINES) $(RUN_LAN_MACHINES) \
	run-default release smoke check clean clean-images

all: $(MACHINES)

default: $(DEFAULT_DISK)

sysroot: $(SYSROOT) $(SYSROOT_SUMS)

$(MACHINES): %: $(call machine_disk,%)

$(TAPE):
	./fetch.sh $(PATCHLEVEL) $(TAPE_SHA256)

$(call stage,0): $(BASE_SOURCES)
$(call stage,1): $(call stage,0) $(BASE_SOURCES)
$(call stage,2): $(call stage,1) $(BASE_SOURCES)
$(call stage,3): $(call stage,2) $(BASE_SOURCES)
$(call stage,4): $(call stage,3) $(BASE_SOURCES)
$(call stage,5): $(call stage,4) $(BASE_SOURCES)
$(call stage,6): $(call stage,5) $(BASE_SOURCES) $(DEFAULT_FILES)
$(call stage,7): $(call stage,6) $(BASE_SOURCES) bsdbuild/customize.py \
	$(SITE_FILES)

$(call stage,%): | $(TAPE)
	rm -f $@.tmp
	$(if $(filter %.ra92,$^),cp --sparse=always $(filter %.ra92,$^) $@.tmp)
	uv run python -m bsdbuild $* $(TAPE) $@.tmp
	mv $@.tmp $@

$(MACHINE_DISKS): $(call machine_disk,%): $(call stage,7) $(BUILD_SOURCES) \
	bsdbuild/machine.py custom/hosts | $(TAPE)
	rm -f $@.tmp
	cp --sparse=always $(call stage,7) $@.tmp
	uv run python -m bsdbuild.machine $* $(TAPE) $@.tmp
	mv $@.tmp $@

$(DEFAULT_DISK): $(call stage,6)
	cp --sparse=always $< $@

# Exports from a copy, because booting writes to the disk.
$(SYSROOT) $(SYSROOT_SUMS) &: $(DEFAULT_DISK) $(BUILD_SOURCES) \
	bsdbuild/sysroot.py | $(TAPE)
	cp --sparse=always $(DEFAULT_DISK) $(SYSROOT_DISK)
	uv run python -m bsdbuild.sysroot $(TAPE) $(SYSROOT_DISK) $(SYSROOT) \
		$(SYSROOT_SUMS)
	rm -f $(SYSROOT_DISK)

$(RUN_MACHINES): run-%: $(call machine_disk,%)
	pdp11 simh.ini $(TAPE) $<

# A machine's address is the first field of its line in custom/hosts.
$(RUN_LAN_MACHINES): run-lan-%: $(call machine_disk,%)
	$(NAT_SIMULATOR) site.ini $< $(NAT_PORT) \
		$$(awk '$$NF == "$*" { print $$1 }' custom/hosts)

run-default: $(DEFAULT_DISK)
	pdp11 simh.ini $(TAPE) $(DEFAULT_DISK)

release: $(DEFAULT_DISK) $(SYSROOT) $(SYSROOT_SUMS)
	rm -rf release
	mkdir release
	xz --threads=0 -9 --stdout $(DEFAULT_DISK) > release/$(DEFAULT_DISK).xz
	cp nat.ini test.ini licenses/* $(SYSROOT) $(SYSROOT_SUMS) release/
	cd release && sha256sum -- * > SHA256SUMS.tmp && mv SHA256SUMS.tmp SHA256SUMS

smoke: $(DEFAULT_DISK)
	cp --sparse=always $(DEFAULT_DISK) $(SMOKE_DISK)
	uv run python -m bsdbuild.smoke $(NAT_SIMULATOR) $(SMOKE_DISK) $(NAT_PORT)
	rm -f $(SMOKE_DISK)

prlabel: prlabel.cc disklabel.h
	c++ -std=c++17 -Wall -Wpedantic -o prlabel prlabel.cc

check:
	uv run ruff format --check
	uv run ruff check
	uv run mypy --strict
	uv run pytest
	shellcheck fetch.sh

clean:
	rm -f prlabel

clean-images:
	rm -f $(MACHINE_DISKS) $(addsuffix .tmp,$(MACHINE_DISKS)) $(DEFAULT_DISK) $(SMOKE_DISK) $(DIST).stage*.ra92 $(DIST).stage*.ra92.tmp
	rm -f $(SYSROOT) $(SYSROOT_SUMS) $(SYSROOT_DISK) $(addsuffix .tmp,$(SYSROOT) $(SYSROOT_SUMS))
	rm -rf release
