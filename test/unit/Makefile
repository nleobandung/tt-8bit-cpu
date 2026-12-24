# Module-level unit tests (cocotb + Icarus).
#
#   make              run every unit test
#   make alu          run one (alu, ctrl_unit, rf, pc, datapath, spi_slave)
#   make alu WAVES=1  also dump a waveform (sim_build/<unit>/<unit>.fst)
#
# The full-chip SPI test lives one directory up (test/Makefile, test/test.py).

UNITS = alu ctrl_unit rf pc datapath spi_slave

SRC_DIR = $(abspath ../../src)
export PYTHONPATH := $(abspath ..):$(PYTHONPATH)

ifndef UNIT

.PHONY: all clean $(UNITS)
all: $(UNITS)
	@echo; echo "=== unit test summary ==="; \
	fail=0; for u in $(UNITS); do \
	  if python -m cocotb_tools.check_results results_$$u.xml >/dev/null 2>&1; \
	  then echo "PASS  $$u"; else echo "FAIL  $$u"; fail=1; fi; \
	done; exit $$fail

$(UNITS):
	@$(MAKE) --no-print-directory UNIT=$@

clean:
	rm -rf sim_build results_*.xml __pycache__

else

SIM ?= icarus
TOPLEVEL_LANG = verilog
VERILOG_SOURCES = $(wildcard $(SRC_DIR)/*.sv)
COMPILE_ARGS += -g2012
TOPLEVEL = $(UNIT)
COCOTB_TEST_MODULES = test_$(UNIT)
SIM_BUILD = sim_build/$(UNIT)
COCOTB_RESULTS_FILE = results_$(UNIT).xml

include $(shell cocotb-config --makefiles)/Makefile.sim

endif
