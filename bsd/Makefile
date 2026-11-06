# Builds a customized 2.11BSD disk image.  Each build step produces its own
# stage image from the previous one, so a change reruns only what it affects.

PATCHLEVEL := 457
TAPE_SHA256 := dcfb4d30228e441215d8845b2d372695f295445da8141bde308c6f425e6e19ea
DIST := 2.11BSD_patch$(PATCHLEVEL)
TAPE := $(DIST).tape0
DISK := $(DIST)-root.ra92
DEFAULT_DISK := $(DIST)-default.ra92
SMOKE_DISK := $(DIST)-smoke.ra92

# The simulator must support NAT networking, such as Open SIMH's.
SMOKE_SIMULATOR ?= pdp11
SMOKE_PORT ?= 2323

stage = $(DIST).stage$(1).ra92

BUILD_SOURCES := simh.ini bsdbuild/__main__.py bsdbuild/config.py \
	bsdbuild/console.py
BASE_SOURCES := $(BUILD_SOURCES) bsdbuild/steps.py
DEFAULT_FILES := $(addprefix defaults/,DEFAULT DEFAULT.Makefile MAKEDEV.local \
	hosts netstart)
SITE_FILES := $(addprefix custom/,MURGATROID MURGATROID.Makefile dtab rc \
	rc.local hosts networks netstart ntp.conf resolv.conf ttys)

.PHONY: all default run run-default release smoke check clean clean-images

all: $(DISK)

default: $(DEFAULT_DISK)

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

$(DISK): $(call stage,7)
	cp --sparse=always $< $@

$(DEFAULT_DISK): $(call stage,6)
	cp --sparse=always $< $@

run: $(DISK)
	pdp11 simh.ini $(TAPE) $(DISK)

run-default: $(DEFAULT_DISK)
	pdp11 simh.ini $(TAPE) $(DEFAULT_DISK)

release: $(DEFAULT_DISK)
	mkdir -p release
	xz --threads=0 -9 --stdout $(DEFAULT_DISK) > release/$(DEFAULT_DISK).xz
	cp nat.ini licenses/* release/

smoke: $(DEFAULT_DISK)
	cp --sparse=always $(DEFAULT_DISK) $(SMOKE_DISK)
	uv run python -m bsdbuild.smoke $(SMOKE_SIMULATOR) $(SMOKE_DISK) $(SMOKE_PORT)
	rm -f $(SMOKE_DISK)

prlabel: prlabel.cc disklabel.h
	c++ -std=c++17 -Wall -Wpedantic -o prlabel prlabel.cc

check:
	uv run ruff format --check
	uv run ruff check
	uv run mypy
	uv run pytest
	shellcheck fetch.sh

clean:
	rm -f prlabel

clean-images:
	rm -f $(DISK) $(DEFAULT_DISK) $(SMOKE_DISK) $(DIST).stage*.ra92 $(DIST).stage*.ra92.tmp
	rm -rf release
