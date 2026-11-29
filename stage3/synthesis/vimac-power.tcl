read_liberty $::env(PPA_LIBERTY)
read_verilog $::env(PPA_MAPPED)
link_design VimacMeasured
create_clock -name clk -period 10 [get_ports clock]
set_input_transition 0.05 [all_inputs -no_clocks]
set_load 5.0 [all_outputs]
read_saif -scope TOP/VimacMeasured $::env(PPA_SAIF)
report_activity_annotation
report_power -digits 8
