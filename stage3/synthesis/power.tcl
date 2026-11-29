# PPA_LIBERTY and PPA_SAIF name the library and the replay's gate-level activity.
read_liberty $::env(PPA_LIBERTY)
read_verilog mapped.v
link_design VDot8
create_clock -name clk -period 10 [get_ports clock]
set data_inputs [all_inputs -no_clocks]
set_input_transition 0.05 $data_inputs
set_load 5.0 [all_outputs]
read_saif -scope TOP/VDot8 $::env(PPA_SAIF)
report_activity_annotation
report_power -digits 8
