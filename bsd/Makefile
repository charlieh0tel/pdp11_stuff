# Builds a customized 2.11BSD disk image.  Each build step produces its own
# stage image from the previous one, so a change reruns only what it affects.

PATCHLEVEL := 500
# ftp.2bsd.com is the official site, but GitHub runners cannot reach it.
TAPE_URL := https://www.tuhs.org/Archive/Distributions/UCB/2BSD/2.11BSD_patch$(PATCHLEVEL)/PL$(PATCHLEVEL).tap.bz2
# The decompressed tape's SHA-256.
TAPE_SHA256 := abdb342bbf94e15b4fc8a44d0e0292493585fbab216aa29ee8a4aa284c0fd36f
DIST := 2.11BSD_patch$(PATCHLEVEL)
# Downloads, kept by every clean.
DL := dl
# Everything built.
BUILD := build
TAPE := $(DL)/$(DIST).tape0
MACHINES := pdp1153 pdp1183
# Each machine's system disk and home disk.
machine_disk = $(BUILD)/$(DIST)-$(1).ra92
machine_home = $(BUILD)/$(DIST)-$(1)-home.ra92
RUN_MACHINES := $(addprefix run-,$(MACHINES))
RUN_LAN_MACHINES := $(addprefix run-lan-,$(MACHINES))
DEFAULT_DISK := $(BUILD)/$(DIST)-default.ra92
SMOKE_DISK := $(BUILD)/$(DIST)-smoke.ra92
# The site machine that make smoke checks, and copies of its disks.
SMOKE_MACHINE := pdp1153
SMOKE_SITE_DISK := $(BUILD)/$(DIST)-smoke-site.ra92
SMOKE_SITE_HOME := $(BUILD)/$(DIST)-smoke-site-home.ra92
SYSROOT := $(BUILD)/$(DIST)-sysroot.tar.xz
SYSROOT_SUMS := $(BUILD)/$(DIST)-sysroot.sha256
SYSROOT_DISK := $(BUILD)/$(DIST)-sysroot.ra92
SYSROOT_TRANSFER := $(BUILD)/$(DIST)-sysroot-transfer.ra92
# The sysroot tarball's SHA-256.  Programs are built against this tarball, so
# a change to it must be deliberate: update this with the change.
SYSROOT_SHA256 := 2cbe11de94f13608ce0fda14c9225244c6ea93ba86bb9a0774ff723e9e94e2dd
RELEASE := $(BUILD)/release
# The release name from git describe: r3 at tag bsd-pl500-r3, r3-4-gHASH four
# commits later, the abbreviated commit HASH with no such tag, each ending
# -dirty with uncommitted changes.  Set only when used.
RELEASE_TAG_PREFIX := bsd-pl$(PATCHLEVEL)-
RELEASE_VERSION = $(patsubst $(RELEASE_TAG_PREFIX)%,%,$(shell git describe \
	--tags --match '$(RELEASE_TAG_PREFIX)r*' --dirty --always))
PRLABEL := $(BUILD)/prlabel

# Open SIMH: fetched at this commit into $(DL) and built into a directory
# named for the commit, so a new commit rebuilds it.
OPEN_SIMH_COMMIT := 87eb7d5e96f9ce0ee6ac183e20160e5c486b0712
OPEN_SIMH_DIR := $(DL)/open-simh
OPEN_SIMH := $(BUILD)/open-simh-$(OPEN_SIMH_COMMIT)/pdp11

# SIMH's pdp11, for every build and run; run-lan-* and smoke need its NAT
# networking.  Make builds the default.
SIMULATOR ?= $(OPEN_SIMH)
NAT_PORT ?= 2323
# Open SIMH, if SIMULATOR is it, so that make builds it first.
SIMULATOR_DEPENDENCIES := $(filter $(OPEN_SIMH),$(SIMULATOR))

stage = $(BUILD)/stages/$(DIST).stage$(1).ra92
# The stages that the default image and the site machines come from, as
# numbered in bsdbuild/__main__.py.
DEFAULT_STAGE := 7
SITE_STAGE := 8
# The site step's blank /home, which each machine's home disk starts from.
SITE_HOME := $(BUILD)/stages/$(DIST).home.ra92

BUILD_SOURCES := build.ini bsdbuild/__main__.py bsdbuild/config.py \
	bsdbuild/console.py
BASE_SOURCES := $(BUILD_SOURCES) bsdbuild/steps.py
# Read before the first multiuser boot.
BOOT_FILES := defaults/rc.conf
DEFAULT_FILES := $(addprefix defaults/,DEFAULT DEFAULT.Makefile MAKEDEV.local \
	hosts)
SITE_FILES := $(addprefix custom/,MURGATROID MURGATROID.Makefile dtab rc \
	rc.local rc.conf hosts hosts.allow networks ntp.conf resolv.conf \
	pacific sendmail.cf ttys)
DOT_FILES := $(addprefix custom/home/ch/,.login .plan .profile .tcshrc)
CARRIED_FILES := $(wildcard carried/*.sh)

.PHONY: all default sysroot simh $(MACHINES) $(RUN_MACHINES) $(RUN_LAN_MACHINES) \
	run-default release smoke prlabel check clean distclean

all: $(MACHINES)

default: $(DEFAULT_DISK)

sysroot: $(SYSROOT) $(SYSROOT_SUMS)

simh: $(OPEN_SIMH)

$(MACHINES): %: $(call machine_disk,%) $(call machine_home,%)

$(TAPE):
	mkdir -p $(@D)
	./fetch.sh $(TAPE_URL) $(TAPE_SHA256) $@

# + passes make's job slots to the make inside the script.
$(OPEN_SIMH):
	+./build-simh.sh $(OPEN_SIMH_COMMIT) $(OPEN_SIMH_DIR) $@

$(call stage,0): $(BASE_SOURCES)
$(call stage,1): $(call stage,0) $(BASE_SOURCES)
$(call stage,2): $(call stage,1) $(BASE_SOURCES)
$(call stage,3): $(call stage,2) $(BASE_SOURCES) $(BOOT_FILES)
$(call stage,4): $(call stage,3) $(BASE_SOURCES)
$(call stage,5): $(call stage,4) $(BASE_SOURCES)
$(call stage,6): $(call stage,5) $(BASE_SOURCES) $(CARRIED_FILES)
$(call stage,$(DEFAULT_STAGE)): $(call stage,6) $(BASE_SOURCES) $(DEFAULT_FILES)

$(call stage,%): | $(TAPE) $(SIMULATOR_DEPENDENCIES)
	mkdir -p $(@D)
	rm -f $@.tmp
	$(if $(filter %.ra92,$^),cp --sparse=always $(filter %.ra92,$^) $@.tmp)
	uv run python -m bsdbuild $(SIMULATOR) $* $(TAPE) $@.tmp
	mv $@.tmp $@

$(call stage,$(SITE_STAGE)) $(SITE_HOME) &: $(call stage,$(DEFAULT_STAGE)) \
		$(BASE_SOURCES) bsdbuild/customize.py $(SITE_FILES) $(DOT_FILES) \
		| $(TAPE) $(SIMULATOR_DEPENDENCIES)
	rm -f $(call stage,$(SITE_STAGE)).tmp $(SITE_HOME).tmp
	cp --sparse=always $(call stage,$(DEFAULT_STAGE)) $(call stage,$(SITE_STAGE)).tmp
	uv run python -m bsdbuild $(SIMULATOR) $(SITE_STAGE) $(TAPE) \
		$(call stage,$(SITE_STAGE)).tmp $(SITE_HOME).tmp
	mv $(SITE_HOME).tmp $(SITE_HOME)
	mv $(call stage,$(SITE_STAGE)).tmp $(call stage,$(SITE_STAGE))

# One machine's disks, from copies of the site step's.
define machine_rule
$(call machine_disk,$(1)) $(call machine_home,$(1)) &: \
		$(call stage,$(SITE_STAGE)) $(SITE_HOME) $(BUILD_SOURCES) \
		bsdbuild/machine.py custom/hosts | $(TAPE) $(SIMULATOR_DEPENDENCIES)
	rm -f $(call machine_disk,$(1)).tmp $(call machine_home,$(1)).tmp
	cp --sparse=always $(call stage,$(SITE_STAGE)) $(call machine_disk,$(1)).tmp
	cp --sparse=always $(SITE_HOME) $(call machine_home,$(1)).tmp
	uv run python -m bsdbuild.machine $(SIMULATOR) $(1) $(TAPE) \
		$(call machine_disk,$(1)).tmp $(call machine_home,$(1)).tmp
	mv $(call machine_home,$(1)).tmp $(call machine_home,$(1))
	mv $(call machine_disk,$(1)).tmp $(call machine_disk,$(1))
endef
$(foreach machine,$(MACHINES),$(eval $(call machine_rule,$(machine))))

$(DEFAULT_DISK): $(call stage,$(DEFAULT_STAGE))
	mkdir -p $(@D)
	cp --sparse=always $< $@

# Exports from a copy, because booting writes to the disk.
$(SYSROOT) $(SYSROOT_SUMS) &: $(DEFAULT_DISK) $(BUILD_SOURCES) \
	bsdbuild/sysroot.py test.ini | $(SIMULATOR_DEPENDENCIES)
	mkdir -p $(@D)
	cp --sparse=always $(DEFAULT_DISK) $(SYSROOT_DISK)
	uv run python -m bsdbuild.sysroot $(SIMULATOR) $(SYSROOT_DISK) \
		$(SYSROOT_TRANSFER) $(SYSROOT) $(SYSROOT_SUMS)
	rm -f $(SYSROOT_DISK) $(SYSROOT_TRANSFER)
	echo "$(SYSROOT_SHA256)  $(SYSROOT)" | sha256sum --check --quiet \
		|| { rm -f $(SYSROOT) $(SYSROOT_SUMS); exit 1; }

$(RUN_MACHINES): run-%: $(call machine_disk,%) $(call machine_home,%) \
		| $(SIMULATOR_DEPENDENCIES)
	$(SIMULATOR) site-console.ini $(call machine_disk,$*) $(call machine_home,$*)

# A machine's address is the first field of its line in custom/hosts.
$(RUN_LAN_MACHINES): run-lan-%: $(call machine_disk,%) $(call machine_home,%) \
		| $(SIMULATOR_DEPENDENCIES)
	$(SIMULATOR) site.ini $(call machine_disk,$*) $(NAT_PORT) \
		$$(awk '$$NF == "$*" { print $$1 }' custom/hosts) $(call machine_home,$*)

run-default: $(DEFAULT_DISK) | $(SIMULATOR_DEPENDENCIES)
	$(SIMULATOR) build.ini $(TAPE) $(DEFAULT_DISK)

release: $(DEFAULT_DISK) $(SYSROOT) $(SYSROOT_SUMS)
	@# Runs git describe once, so every file has the same name.
	$(eval RELEASE_DIST := $(DIST)-$(RELEASE_VERSION))
	test "$(RELEASE_DIST)" != "$(DIST)-"
	rm -rf $(RELEASE)
	mkdir -p $(RELEASE)
	xz --threads=0 -9 --stdout $(DEFAULT_DISK) \
		> $(RELEASE)/$(RELEASE_DIST)-default.ra92.xz
	cp $(SYSROOT) $(RELEASE)/$(RELEASE_DIST)-sysroot.tar.xz
	cp $(SYSROOT_SUMS) $(RELEASE)/$(RELEASE_DIST)-sysroot.sha256
	cp nat.ini test.ini build-simh.sh licenses/* $(RELEASE)/
	echo $(OPEN_SIMH_COMMIT) > $(RELEASE)/open-simh.commit
	cd $(RELEASE) && sha256sum -- * > SHA256SUMS.tmp && mv SHA256SUMS.tmp SHA256SUMS

smoke: $(DEFAULT_DISK) $(call machine_disk,$(SMOKE_MACHINE)) \
		$(call machine_home,$(SMOKE_MACHINE)) | $(SIMULATOR_DEPENDENCIES)
	cp --sparse=always $(DEFAULT_DISK) $(SMOKE_DISK)
	uv run python -m bsdbuild.smoke $(SIMULATOR) $(SMOKE_DISK) $(NAT_PORT)
	rm -f $(SMOKE_DISK)
	cp --sparse=always $(call machine_disk,$(SMOKE_MACHINE)) $(SMOKE_SITE_DISK)
	cp --sparse=always $(call machine_home,$(SMOKE_MACHINE)) $(SMOKE_SITE_HOME)
	uv run python -m bsdbuild.smoke $(SIMULATOR) $(SMOKE_SITE_DISK) \
		$(NAT_PORT) --machine $(SMOKE_MACHINE) --home $(SMOKE_SITE_HOME)
	rm -f $(SMOKE_SITE_DISK) $(SMOKE_SITE_HOME)

prlabel: $(PRLABEL)

$(PRLABEL): prlabel.cc disklabel.h
	mkdir -p $(@D)
	c++ -std=c++17 -Wall -Wpedantic -o $@ prlabel.cc

check:
	uv run ruff format --check
	uv run ruff check
	uv run mypy --strict
	uv run pytest
	shellcheck fetch.sh build-simh.sh

clean:
	rm -rf $(BUILD)

distclean: clean
	rm -rf $(DL)
