set script_dir [file dirname [file normalize [info script]]]
set_thread_count $::env(PPA_THREADS)
read_liberty $::env(PPA_PLATFORM)/lib/NangateOpenCellLibrary_typical.lib
read_db routed-connected.odb
read_sdc $script_dir/physical.sdc
set_propagated_clock [all_clocks]
read_spef routed.spef
report_parasitic_annotation
report_parasitic_annotation -report_unannotated > parasitics-drivers.log
report_worst_slack -max -digits 5
report_worst_slack -min -digits 5
report_tns -max -digits 5
report_tns -min -digits 5
check_power_grid -net VDD -error_file pdn-vdd.rpt
check_power_grid -net VSS -error_file pdn-vss.rpt
source $script_dir/physical-annotation-connectivity.tcl
puts "PPA_FINAL_AUDIT_COMPLETE"
